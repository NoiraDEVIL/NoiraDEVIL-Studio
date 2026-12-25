"""Updates the program from its GitHub releases. Models, chats, characters, pictures and settings are never touched.
The old program files are kept in old_version. If the new version does not start, they are put back."""
import hashlib, io, json, os, re, shutil, subprocess, sys, threading, time, urllib.error, urllib.request, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
OLD = os.path.join(HERE, "old_version")
NOTE = os.path.join(HERE, "update.json")
TOP = "NoiraDEVIL Studio/"
MAX = 80_000_000
API = os.environ.get("STUDIO_UPDATE_API", "https://api.github.com")  # another address only for tests
AGENT = {"User-Agent": "NoiraDEVIL-Studio", "Accept": "application/vnd.github+json"}
# Only these can be written by an update. Everything else in the folder belongs to the user.
OURS = re.compile(r"(?:[\w-]+\.py|start\.pyw|version\.json|NoiraDEVIL Studio\.(?:exe|cmd)|README\.txt|LICENSE(?:\.txt)?|(?:ui|lib|shell)/[\w. -]+)")
NEW = {"at": 0.0, "found": None, "error": ""}
LOCK = threading.Lock()


def mine():
    with open(os.path.join(HERE, "version.json"), encoding="utf-8") as f:
        return json.load(f)


def number(v):
    m = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", str(v).strip())
    return tuple(map(int, m.groups())) if m else None


def look(force=False):
    """The newer version on GitHub or None. Asks at most once in 6 hours."""
    with LOCK:
        if not force and time.time() - NEW["at"] < 21600:
            return NEW["found"]
        NEW.update(at=time.time(), found=None, error="")
        me = mine()
        try:
            with urllib.request.urlopen(urllib.request.Request(f"{API}/repos/{me['repo']}/releases/latest", headers=AGENT), timeout=15) as r:
                d = json.loads(r.read(2_000_000))
        except urllib.error.HTTPError as e:
            NEW["error"] = "" if e.code == 404 else "GitHub не отговаря."  # 404: nothing has been published yet
            return None
        except (OSError, ValueError):
            NEW["error"] = "GitHub не отговаря."
            return None
        a = next((x for x in d.get("assets") or [] if re.fullmatch(r"NoiraDEVIL-Studio-[\w.-]+\.zip", x.get("name", ""))), None)
        if a and number(d.get("tag_name")) and number(d["tag_name"]) > number(me["version"]):
            NEW["found"] = {"version": d["tag_name"].lstrip("v"), "notes": str(d.get("body") or "")[:3000], "url": a["browser_download_url"],
                            "digest": str(a.get("digest") or ""), "size": int(a.get("size") or 0)}
        return NEW["found"]


def fetch(n):
    """Downloads the package and checks everything before a single file is changed. Returns {name: bytes}."""
    if not (n["url"].startswith("https://github.com/" + mine()["repo"] + "/") or "STUDIO_UPDATE_API" in os.environ):
        raise ValueError("Адресът на новата версия не е от нашето хранилище.")
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", n["digest"]) or not 0 < n["size"] <= MAX:
        raise ValueError("Новата версия няма контролна сума, затова не я слагам.")
    with urllib.request.urlopen(urllib.request.Request(n["url"], headers={"User-Agent": "NoiraDEVIL-Studio"}), timeout=60) as r:
        data = r.read(MAX + 1)
    if len(data) != n["size"] or "sha256:" + hashlib.sha256(data).hexdigest() != n["digest"]:
        raise ValueError("Файлът не се свали правилно.")
    out = {}
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        if sum(i.file_size for i in z.infolist()) > 3 * MAX:
            raise ValueError("Пакетът на новата версия е повреден.")
        for i in z.infolist():
            if i.is_dir():
                continue
            name = i.filename[len(TOP):] if i.filename.startswith(TOP) else ""
            if not OURS.fullmatch(name) or ".." in name:
                raise ValueError("Пакетът на новата версия е повреден.")
            out[name] = z.read(i)
    if not {"app.py", "update.py", "version.json", "ui/index.html"} <= set(out) or json.loads(out["version.json"])["version"] != n["version"]:
        raise ValueError("Пакетът на новата версия е повреден.")
    for name, b in out.items():
        if name.endswith((".py", ".pyw")):
            compile(b, name, "exec")
    return out


def put(path, data):
    """Writes a file whole. A running .exe or .dll cannot be overwritten, but it can be renamed."""
    if os.path.isfile(path):
        with open(path, "rb") as f:
            if f.read() == data:
                return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".new", "wb") as f:
        f.write(data)
    try:
        os.replace(path + ".new", path)
    except PermissionError:
        aside = f"{path}.{int(time.time())}.old"
        os.rename(path, aside)
        os.replace(path + ".new", path)


def swap(files):
    """Keeps the old files, then writes the new ones. Any mistake puts the old ones back."""
    tidy()
    shutil.rmtree(OLD, ignore_errors=True)
    os.makedirs(OLD)
    had = []
    for name in files:
        p = os.path.join(HERE, *name.split("/"))
        if os.path.isfile(p):
            os.makedirs(os.path.dirname(os.path.join(OLD, name)), exist_ok=True)
            shutil.copy2(p, os.path.join(OLD, name))
            had.append(name)
    with open(os.path.join(OLD, "files.json"), "w", encoding="utf-8") as f:
        json.dump({"had": had, "added": [n for n in files if n not in had]}, f)
    try:
        for name, b in files.items():
            put(os.path.join(HERE, *name.split("/")), b)
    except OSError:
        back()
        raise


def back():
    with open(os.path.join(OLD, "files.json"), encoding="utf-8") as f:
        d = json.load(f)
    for name in d["had"]:
        try:
            with open(os.path.join(OLD, name), "rb") as f:
                put(os.path.join(HERE, *name.split("/")), f.read())
        except OSError as e:  # one locked file must not stop the others
            print("update, back:", name, e)
    for name in d["added"]:
        p = os.path.join(HERE, *name.split("/"))
        if os.path.isfile(p):
            os.remove(p)


def tidy():
    """Removes the renamed .exe and .dll files once nothing uses them."""
    for d in (HERE, os.path.join(HERE, "lib")):
        for f in os.listdir(d) if os.path.isdir(d) else []:
            if re.fullmatch(r".+\.(?:exe|dll)\.\d+\.old", f):
                try:
                    os.remove(os.path.join(d, f))
                except OSError:
                    pass


def note(**kw):
    with open(NOTE, "w", encoding="utf-8") as f:
        json.dump(kw, f, ensure_ascii=False)


def last():
    try:
        with open(NOTE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def run(*a):
    return subprocess.Popen([sys.executable, "-I", "-X", "utf8", *a], cwd=HERE, creationflags=0x08000000, close_fds=True)


def guard(port, old_boot):
    """Runs from old_version beside the new program: if that closes or does not answer in time, the old version returns."""
    p = run(os.path.join(HERE, "app.py"), "--wait")
    end = time.time() + 75
    while time.time() < end and p.poll() is None:  # it closed by itself: no need to wait longer
        time.sleep(0.5)
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/state", timeout=2) as r:
                if json.loads(r.read())["boot"] != old_boot:
                    return note(ok=True, version=mine()["version"])
        except (OSError, ValueError, KeyError):
            pass
    p.kill()
    p.wait()
    failed = mine()["version"]
    back()
    note(ok=False, version=failed)
    run(os.path.join(HERE, "app.py"), "--wait")


if __name__ == "__main__" and len(sys.argv) == 4 and sys.argv[1] == "--guard":
    HERE = os.path.dirname(HERE)  # this copy lies in old_version
    OLD, NOTE = os.path.join(HERE, "old_version"), os.path.join(HERE, "update.json")
    guard(int(sys.argv[2]), sys.argv[3])
