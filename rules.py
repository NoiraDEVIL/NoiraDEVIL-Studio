"""The rules for pictures, clips and shorts that the user can switch, change and add in the window, and the words the user has forbidden. Read again at every message, so a change works at once."""
import json, os, re, threading, uuid

HERE = os.path.dirname(os.path.abspath(__file__))
FILE = os.path.join(HERE, "rules.json")
LOCK = threading.RLock()
SCOPES = ("all", "image", "video", "short")
WHERE = {"all": "everything", "image": "pictures", "video": "clips and films", "short": "shorts"}


def saved():
    d = {"off": [], "text": {}, "own": [], "words": []}
    try:
        with open(FILE, encoding="utf-8") as f:
            d.update(json.load(f))
    except (OSError, ValueError):
        pass
    return d


def store(d):
    with open(FILE + ".tmp", "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(FILE + ".tmp", FILE)


def guides():
    import bridge
    return {"image": bridge.GUIDE, "video": bridge.VGUIDE, "short": bridge.SGUIDE}


def built_in():
    """The numbered lines of the guides: id, scope and text."""
    out = []
    for scope, text in guides().items():
        out += [(f"{scope}{m.group(1)}", scope, m.group(2)) for m in re.finditer(r"^(\d+)\. (.+)$", text, re.M)]
    return out


def view():
    d = saved()
    return {"base": [{"id": i, "for": s, "text": d["text"].get(i, t), "on": i not in d["off"], "changed": i in d["text"]} for i, s, t in built_in()], "own": d["own"], "words": d["words"]}


def guide(scope):
    """A guide as the user wants it: without the rules that are off, with the changed and the own ones."""
    d, n, out = saved(), 0, []
    own = [r["text"] for r in d["own"] if r["on"] and r["for"] in ("all", scope)]
    for line in guides()[scope].split("\n"):
        m = re.match(r"(\d+)\. (.+)$", line)
        if m:
            i = scope + m.group(1)
            if i in d["off"]:
                continue
            n += 1
            line = f"{n}. {d['text'].get(i, m.group(2))}"
        elif own and line.startswith(("Rules:", "Example:")):
            out += [f"{n + k}. {t}" for k, t in enumerate(own, 1)]
            n, own = n + len(own), []
        out.append(line)
    return "\n".join(out)


def system():
    """What the model is told with every message, also in a conversation where it has read a guide before."""
    d, base = saved(), {i: (s, t) for i, s, t in built_in()}
    out = ""
    own = [r for r in d["own"] if r["on"]]
    if own:
        out += "\nThe user's own rules, always follow them:\n" + "\n".join(f"- For {WHERE[r['for']]}: {r['text']}" for r in own)
    off = [base[i] for i in d["off"] if i in base]
    if off:
        out += "\nThe user has switched these guide rules off, do not follow them:\n" + "\n".join(f"- For {WHERE[s]}: {t[:90]}" for s, t in off)
    new = [(base[i][0], t) for i, t in d["text"].items() if i in base and i not in d["off"]]
    if new:
        out += "\nThe user has changed these guide rules:\n" + "\n".join(f"- For {WHERE[s]}: {t}" for s, t in new)
    words = [w["word"] for w in d["words"] if w["on"]]
    if words:
        out += "\nNever use these words in tool texts: " + ", ".join(words) + "."
    return out


def forbidden(*what):
    """'' or a message for the model with the forbidden words it has used."""
    text = json.dumps(what, ensure_ascii=False)
    bad = [w["word"] for w in saved()["words"] if w["on"] and re.search(r"(?<!\w)" + re.escape(w["word"]) + r"(?!\w)", text, re.I)]
    return f"The user has forbidden these words: {', '.join(bad)}. Write it again without them and without anything that means the same, then call the tool again." if bad else ""


def line(t, n):
    return re.sub(r"\s+", " ", str(t or "")).strip()[:n]


def change(a):
    what, i = a.get("do"), str(a.get("id") or "")
    with LOCK:
        d = saved()
        base = {k: t for k, _, t in built_in()}
        if what == "add":
            t = line(a.get("text"), 400)
            if len(t) < 3:
                raise ValueError("Напиши правилото.")
            if len(d["own"]) >= 40:
                raise ValueError("Правилата станаха твърде много. Изтрий някои.")
            d["own"].append({"id": uuid.uuid4().hex[:8], "for": a.get("for") if a.get("for") in SCOPES else "all", "text": t, "on": True})
        elif what == "word":
            for w in re.split(r"[,;\n]", str(a.get("text") or "")):
                w = line(w, 40)
                if w and w.lower() not in [x["word"].lower() for x in d["words"]] and len(d["words"]) < 100:
                    d["words"].append({"word": w, "on": True})
        elif what == "word_on":
            for x in d["words"]:
                if x["word"] == a.get("word"):
                    x["on"] = bool(a.get("on"))
        elif what == "word_delete":
            d["words"] = [x for x in d["words"] if x["word"] != a.get("word")]
        elif what == "delete":
            d["own"] = [r for r in d["own"] if r["id"] != i]
        elif i in base:
            if what == "on":
                d["off"] = [x for x in d["off"] if x != i] + ([] if a.get("on") else [i])
            elif what == "text":
                t = line(a.get("text"), 600)
                d["text"].pop(i, None)
                if t and t != base[i]:
                    d["text"][i] = t
        else:
            r = next((r for r in d["own"] if r["id"] == i), None)
            if not r:
                raise ValueError("Това правило го няма.")
            if what == "on":
                r["on"] = bool(a.get("on"))
            elif what == "text" and len(line(a.get("text"), 400)) >= 3:
                r["text"] = line(a["text"], 400)
                r["for"] = a["for"] if a.get("for") in SCOPES else r["for"]
        store(d)
    return view()
