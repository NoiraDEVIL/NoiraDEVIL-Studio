"""Finds models that are already on this computer, so that they are not downloaded again. They are read where they lie: never copied, moved or changed."""
import collections, ctypes, json, os, string, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
YAML = os.path.join(HERE, "found_models.yaml")
LIMIT = 35  # seconds
STATE = {"on": False, "done": False, "files": []}
LOCK = threading.Lock()
KINDS = {"diffusion_models", "unet", "text_encoders", "clip", "vae", "loras"}
SKIP = {"windows", "$recycle.bin", "system volume information", "windowsapps", "node_modules", ".git", "__pycache__", "site-packages", "programdata", "temp", "packages", "winsxs", "custom_nodes", "python_embeded", "output", "input", "perflogs", "recovery", "$windows.~bt", "windows.old"}


def drives():
    k = ctypes.windll.kernel32
    bits = k.GetLogicalDrives()
    return [f"{c}:\\" for i, c in enumerate(string.ascii_uppercase) if bits >> i & 1 and k.GetDriveTypeW(f"{c}:\\") == 3]  # disks inside the computer


def scan(names, roots=None, limit=None, groups=()):
    """{name: path} for the wanted file names. Level by level, but folders for models go first. groups: versions of which one is enough."""
    want, out, end = {n.lower(): n for n in names}, {}, time.time() + (limit or LIMIT)
    todo, first, here = collections.deque(roots or drives()), collections.deque(), os.path.normcase(HERE)
    while (first or todo) and want and time.time() < end:
        hot = bool(first)
        d = first.popleft() if hot else todo.popleft()
        try:
            with os.scandir(d) as it:
                for e in it:
                    low = e.name.lower()
                    if low in want:
                        if usable(e.path):
                            out[want.pop(low)] = e.path
                            for g in groups:
                                if any(n in out for n in g):
                                    for n in g:
                                        want.pop(n.lower(), None)
                    elif low not in SKIP and e.is_dir(follow_symlinks=False) and not e.stat(follow_symlinks=False).st_file_attributes & 0x400 and os.path.normcase(e.path) != here:
                        (first if hot or low in KINDS or low == "models" or "comfyui" in low else todo).append(e.path)
        except OSError:
            pass  # a folder that may not be opened
    return out


def usable(p):
    """Whole, really on this disk and not in the root of a drive, because ComfyUI would search the whole drive."""
    import check
    try:
        if os.stat(p).st_file_attributes & 0x441000 or os.path.dirname(p) == os.path.dirname(os.path.dirname(p)):  # kept only in the cloud
            return False
        return check.sound(p) and (not p.lower().endswith(".gguf") or os.path.getsize(p) > 0.98e9 * min(wanted().get(os.path.basename(p), (0, 0))[1], 99))
    except OSError:
        return False


def wanted():
    """{file name: (kind of model, GB)} of everything the installer would download into a models folder, and the other versions we can use."""
    import engine
    out = {}
    for p in engine.parts():
        for url, place, gb in p["get"]:
            if not place.startswith(("zip:", "7z:")):
                out[os.path.basename(url)] = (os.path.basename(place), gb)
    for n in engine.VIDEO:
        out.setdefault(n, ("diffusion_models", 0))
    return out


def saved():
    import ext
    f = ext.settings().get("found")
    return f if isinstance(f, dict) else {}


def path(name):
    """Where a model that the user agreed to use lies, or ''."""
    p = saved().get(name, "")
    return p if p and os.path.isfile(p) else ""


def base(p):
    """The models folder as ComfyUI means it. A file in a subfolder keeps its subfolder in its name."""
    d = os.path.dirname(p)
    while os.path.dirname(d) != d:
        if os.path.basename(d).lower() in KINDS:
            return d
        d = os.path.dirname(d)
    return os.path.dirname(p)


def start():
    """Searches in the background for what is still missing."""
    import engine
    with LOCK:
        if STATE["on"]:
            return
        STATE.update(on=True, done=False, files=[])

    def go():
        try:
            miss = [os.path.basename(g[0]) for p in engine.parts() for g in engine.missing_files(p) if not g[1].startswith(("zip:", "7z:"))]
            if any(n in engine.VIDEO for n in miss):
                miss += [n for n in engine.VIDEO if n not in miss]
            got = scan(miss, groups=(engine.VIDEO,))
            STATE["files"] = [{"name": n, "path": p, "gb": round(os.path.getsize(p) / 1e9, 1)} for n, p in got.items()]
        finally:
            STATE.update(on=False, done=True)
    threading.Thread(target=go, daemon=True).start()


def use(yes):
    """The user's answer. Only what the search itself found can be taken."""
    import engine, ext
    if yes:
        ext.save_settings(found={**saved(), **{f["name"]: f["path"] for f in STATE["files"] if os.path.isfile(f["path"])}})
        engine.stop_comfy()  # it reads the list of folders when it starts
    STATE["files"] = []


def write():
    """The list of folders for our ComfyUI. '' when there is nothing to add."""
    w, rows = wanted(), {}
    for n, p in saved().items():
        kind = w.get(n, ("",))[0]
        if kind in KINDS and os.path.isfile(p):
            rows.setdefault((base(p), kind), None)
    if not rows:
        return ""
    with open(YAML, "w", encoding="utf-8") as f:
        for i, (d, kind) in enumerate(rows):
            f.write(f"found_{i}:\n  {kind}: {json.dumps(d.replace(chr(92), '/'), ensure_ascii=False)}\n")
    return YAML
