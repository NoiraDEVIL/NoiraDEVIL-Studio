"""The user's LoRA files. The trigger words are written once and then put into every prompt by the program, not by the chat model."""
import glob, json, os, re, shutil, struct, threading

HERE = os.path.dirname(os.path.abspath(__file__))
FILE = os.path.join(HERE, "loras.json")
LOCK = threading.RLock()
SPEED = re.compile(r"\d ?step|dmd|dwd|distill|turbo|lightning|singularity|(^|[\\/])dials[\\/]", re.I)  # accelerators, not styles
_HEAD = {}


def folder():
    import engine
    return os.path.join(engine.models_dir(), "loras")


def saved():
    try:
        with open(FILE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def store(d):
    with open(FILE + ".tmp", "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(FILE + ".tmp", FILE)


def head(path):
    """What the file says about itself: is it for MiniMax H3, and trigger words if the author wrote them in."""
    st = os.stat(path)
    key = (st.st_size, st.st_mtime)
    if _HEAD.get(path, (0,))[0] == key:
        return _HEAD[path][1]
    out = {"h3": False, "trigger": ""}
    try:
        with open(path, "rb") as f:
            n = struct.unpack("<Q", f.read(8))[0]
            h = json.loads(f.read(n)) if n < 5e7 else {}
        m = h.pop("__metadata__", None) or {}
        sizes = {x for t in h.values() if isinstance(t, dict) for x in t.get("shape", [])}
        out["h3"] = "minimax" in json.dumps(m).lower() or bool({7168, 5376} & sizes)
        t = next((m[k] for k in ("trigger_word", "trigger_words", "trigger", "modelspec.trigger_phrase", "ss_trigger_words", "activation_text") if m.get(k)), "")
        if not t and m.get("ss_tag_frequency"):  # the most used tag is the trigger when every picture had it
            tags = {}
            for group in json.loads(m["ss_tag_frequency"]).values():
                for k, v in group.items():
                    tags[k.strip()] = tags.get(k.strip(), 0) + v
            t = max(tags, key=tags.get) if tags else ""
        out["trigger"] = clean(t)
    except (OSError, ValueError, struct.error, AttributeError, TypeError):
        pass
    if not out["trigger"]:  # notes that download pages put next to the file
        base = os.path.splitext(path)[0]
        for p in (base + ".txt", base + ".civitai.info", base + ".metadata.json", base + ".json"):
            try:
                with open(p, encoding="utf-8") as f:
                    text = f.read(200000)
                if p.endswith(".txt"):
                    out["trigger"] = clean(text) if len(text) < 300 else ""
                else:
                    j = json.loads(text)
                    out["trigger"] = clean(", ".join(j.get("trainedWords") or (j.get("civitai") or {}).get("trainedWords") or []) or j.get("activation text") or "")
                if out["trigger"]:
                    break
            except (OSError, ValueError, AttributeError, TypeError):
                pass
    _HEAD[path] = (key, out)
    return out


def clean(t):
    return re.sub(r"[<>\[\]\s]+", " ", str(t or "")).strip(" ,.")[:300]


def kind(text):
    """anime, photo, or '' when the words do not say."""
    if re.search(r"anime|manga|cartoon|cel[ -]shad|2d|toon", text, re.I):
        return "anime"
    return "photo" if re.search(r"realis|photo|live[ -]action|film grain", text, re.I) else ""


def title(name):
    t = re.sub(r"\.safetensors$", "", os.path.basename(name))
    t = re.sub(r"[-_](step|epoch|e)[-_]?\d+([-_]s\d+)?|[-_]s\d{3,}|minimax|(^|[-_ ])H3(IMG)?(?=[-_ ]|$)|[-_](REF|V\d+\w?)(?=[-_ ]|$)", " ", t, flags=re.I)
    t = re.sub(r"[-_ ]+", " ", t).strip()
    return t.title() if t.isupper() and len(t) > 4 else t or os.path.basename(name)


def all_():
    """Every LoRA that fits, with what the user has written for it."""
    base, mine, out = folder(), saved(), []
    for p in glob.glob(os.path.join(glob.escape(base), "**", "*.safetensors"), recursive=True):
        rel = os.path.relpath(p, base)
        if SPEED.search(rel) or not head(p)["h3"]:
            continue
        s = mine.get(rel, {})
        trigger = s.get("trigger", head(p)["trigger"])
        out.append({"file": rel, "name": title(rel), "trigger": trigger, "strength": s.get("strength", 1.0), "style": s.get("style", kind(trigger + " " + rel)),
                    "use": s.get("use", "image" if re.search(r"img|image", rel, re.I) else "video"), "set": rel in mine, "bad": s.get("bad", False)})
    names = [x["name"] for x in out]
    for x in out:  # two versions of the same LoRA get their file name
        if names.count(x["name"]) > 1:
            x["name"] = os.path.splitext(x["file"])[0][-46:]
    return sorted(out, key=lambda x: x["name"].lower())


def get(file):
    return next((x for x in all_() if x["file"] == file), None) if file else None


def by_name(name):
    n = str(name or "").strip().lower()
    return next((x for x in all_() if n and n in (x["name"].lower(), x["file"].lower())), None)


def change(a):
    """Keeps the trigger words, the strength and the use of one LoRA."""
    x = get(str(a.get("file")))
    if not x:
        raise ValueError("Този LoRA файл го няма.")
    import bridge
    new = {k: x[k] for k in ("trigger", "strength", "style", "use")}
    if "trigger" in a:
        new["trigger"] = clean(a["trigger"])
        if bridge.BLOCKED.search(new["trigger"]):
            raise ValueError("Програмата не прави такива снимки и клипове.")
        if not x["style"]:
            new["style"] = kind(new["trigger"])
    if "strength" in a:
        new["strength"] = round(max(0.0, min(2.0, float(a["strength"]))), 2)
    if a.get("style") in ("", "anime", "photo"):
        new["style"] = a["style"]
    if a.get("use") in ("video", "image", "both"):
        new["use"] = a["use"]
    with LOCK:
        d = saved()
        d[x["file"]] = new
        store(d)
    return get(x["file"])


def not_understood(file):
    """ComfyUI did not know the names inside the file, so it changed nothing."""
    with LOCK:
        d = saved()
        x = get(file)
        if x:
            d[file] = {**{k: x[k] for k in ("trigger", "strength", "style", "use")}, "bad": True}
            store(d)


def add(name, stream, size):
    """Takes a file from the window and puts it with the other LoRA files."""
    name = re.sub(r"[^\w .()+-]+", "_", os.path.basename(name)).strip()
    if not name.lower().endswith(".safetensors"):
        raise ValueError("LoRA файлът трябва да е .safetensors.")
    d = folder()
    os.makedirs(d, exist_ok=True)
    if size + 2e9 > shutil.disk_usage(d).free:
        raise ValueError("Няма достатъчно място на диска.")
    to = os.path.join(d, name)
    if os.path.exists(to):
        if os.path.getsize(to) == size:
            while size > 0 and (b := stream.read(min(1 << 20, size))):
                size -= len(b)
            return name
        raise ValueError("Вече има друг файл с това име. Преименувай новия.")
    part = to + ".part"
    try:
        with open(part, "wb") as f:
            while size > 0:
                b = stream.read(min(1 << 20, size))
                if not b:
                    raise ValueError("Файлът не дойде цял. Пробвай пак.")
                f.write(b)
                size -= len(b)
        if not head(part)["h3"]:
            raise ValueError("Този файл не е LoRA за MiniMax H3 и няма да работи тук.")
        os.replace(part, to)
    finally:
        if os.path.exists(part):
            os.remove(part)
    return name
