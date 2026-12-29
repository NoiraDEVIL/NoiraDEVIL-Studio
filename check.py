"""Looks at the computer before the installation and tests every part after it. Each finding has a level: ok, warn or stop."""
import collections, ctypes, json, os, platform, re, shutil, socket, ssl, struct, subprocess, sys, time, urllib.error, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
NOWIN = 0x08000000
DRIVER, DRIVER_OLD = 580, 528  # what PyTorch for CUDA 13.0 and for CUDA 12.6 needs
DRIVERS = "https://www.nvidia.com/en-us/drivers/"
VCREDIST = "https://aka.ms/vs/17/release/vc_redist.x64.exe"


def item(id_, title, level, text="", link="", fix="", **v):
    return {"id": id_, "title": title, "level": level, "text": text, "v": v, "link": link, "fix": fix}


def run(cmd, timeout=20, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, stdin=subprocess.DEVNULL, creationflags=NOWIN, **kw)


# ---------- the computer ----------
def card():
    """The strongest NVIDIA card: name, memory in GB, memory in use, driver, generation."""
    exe = shutil.which("nvidia-smi") or os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "nvidia-smi.exe")
    try:
        r = run([exe, "--query-gpu=name,memory.total,memory.used,driver_version,compute_cap", "--format=csv,noheader,nounits"])
        best = None
        for line in r.stdout.strip().splitlines():
            f = [x.strip() for x in line.rsplit(",", 4)]
            if len(f) != 5 or not f[1].isdigit():
                continue
            c = {"gpu": f[0], "vram": round(int(f[1]) / 1024), "used": int(f[2]) / 1024 if f[2].isdigit() else 0, "driver": f[3], "cap": float(f[4]) if re.fullmatch(r"\d+\.\d+", f[4]) else 0}
            if not best or c["vram"] > best["vram"]:
                best = c
        return best
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def adapters():
    """Names of all graphics cards Windows knows, also when their driver is missing."""
    try:
        r = run(["powershell", "-NoProfile", "-Command", "[Console]::OutputEncoding=[Text.Encoding]::UTF8; (Get-CimInstance Win32_VideoController).Name"])
        return [x.strip() for x in r.stdout.splitlines() if x.strip()]
    except (OSError, subprocess.SubprocessError):
        return []


def memory():
    class Mem(ctypes.Structure):
        _fields_ = [("n", ctypes.c_uint32), ("load", ctypes.c_uint32)] + [(k, ctypes.c_uint64) for k in ("total", "avail", "limit", "limit_free", "c", "d", "e")]
    m = Mem(n=ctypes.sizeof(Mem))
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
        return {"ram": 0, "limit": 0}
    return {"ram": round(m.total / 2 ** 30), "limit": round(m.limit / 2 ** 30)}


def drive(path):
    """File system and kind of the drive: fixed, removable or network."""
    root = os.path.splitdrive(os.path.abspath(path))[0] + "\\"
    fs = ctypes.create_unicode_buffer(64)
    ok = ctypes.windll.kernel32.GetVolumeInformationW(root, None, 0, None, None, None, fs, 64)
    return (fs.value if ok else ""), {2: "removable", 3: "fixed", 4: "network"}.get(ctypes.windll.kernel32.GetDriveTypeW(root), "")


def spinning(path):
    """True for a hard disk with moving parts, None when Windows does not say."""
    k = ctypes.windll.kernel32
    k.CreateFileW.restype = ctypes.c_void_p
    h = k.CreateFileW("\\\\.\\" + os.path.splitdrive(os.path.abspath(path))[0], 0, 3, None, 3, 0, None)
    if h in (None, ctypes.c_void_p(-1).value):
        return None
    try:
        ask, out, n = struct.pack("<III", 7, 0, 0), ctypes.create_string_buffer(12), ctypes.c_uint32()
        if not k.DeviceIoControl(ctypes.c_void_p(h), 0x2D1400, ask, len(ask), out, 12, ctypes.byref(n), None):
            return None
        return bool(out.raw[8])
    finally:
        k.CloseHandle(ctypes.c_void_p(h))


def reach(url):
    """'' when the server answers, otherwise what is wrong: cert or net."""
    try:
        urllib.request.urlopen(urllib.request.Request(url, method="HEAD", headers={"User-Agent": "NoiraDEVIL-Studio"}), timeout=12).close()
    except urllib.error.HTTPError:
        pass
    except OSError as e:
        return "cert" if isinstance(getattr(e, "reason", e), ssl.SSLError) else "net"
    return ""


def writable(d):
    p = os.path.join(d, ".write_test")
    try:
        with open(p, "wb") as f:
            f.write(b"ok")
        os.remove(p)
        return True
    except OSError:
        return False


def taken(port):
    with socket.socket() as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            s.bind(("127.0.0.1", port))
            return False
        except OSError:
            return True


def computer(need_gb, online=True):
    """Everything that can spoil the installation, before anything is downloaded."""
    out = []
    build = sys.getwindowsversion().build
    if platform.machine().upper() not in ("AMD64", "X86_64"):
        out.append(item("windows", "Windows", "stop", "Процесорът е ARM. Програмата работи само на 64-битови Intel и AMD процесори."))
    elif build < 17763:
        out.append(item("windows", "Windows", "stop", "Тази версия на Windows е твърде стара. Нужен е Windows 10 от 2019 г. или по-нов."))
    else:
        out.append(item("windows", "Windows", "ok", "Windows {w}, версия {b}", w="11" if build >= 22000 else "10", b=build))

    c = card()
    if not c:
        names = adapters()
        if any("nvidia" in n.lower() for n in names):
            out.append(item("gpu", "Видеокарта", "stop", "Намерих {n}, но драйверът ѝ не отговаря. Инсталирай драйвера от NVIDIA и рестартирай компютъра.", DRIVERS, n=next(n for n in names if "nvidia" in n.lower())))
        else:
            out.append(item("gpu", "Видеокарта", "stop", "Нужна е видеокарта NVIDIA. На този компютър има: {n}.", n=", ".join(names) or "—"))
    else:
        v = {"n": c["gpu"], "g": c["vram"]}
        if c["cap"] and c["cap"] < 5:
            out.append(item("gpu", "Видеокарта", "stop", "{n} е твърде стара за моделите. Нужна е GTX 16, RTX 20 или по-нова.", **v))
        elif c["vram"] < 8:
            out.append(item("gpu", "Видеокарта", "stop", "{n} има само {g} GB памет. Нужни са 16 GB.", **v))
        elif c["cap"] and c["cap"] < 7.5:
            out.append(item("gpu", "Видеокарта", "warn", "{n} е от старо поколение. Ще сложа по-стара версия на ComfyUI, но не е сигурно, че клиповете ще тръгнат.", **v))
        elif c["vram"] < 15:
            out.append(item("gpu", "Видеокарта", "warn", "{n} има {g} GB памет. Препоръчаните са 16 GB. Клиповете може да са много бавни или да не тръгнат.", **v))
        else:
            out.append(item("gpu", "Видеокарта", "ok", "{n}, {g} GB", **v))
        major = int((re.match(r"\d+", c["driver"]) or ["0"])[0])
        need = DRIVER if not c["cap"] or c["cap"] >= 7.5 else DRIVER_OLD
        if major < need:
            out.append(item("driver", "Драйвер", "stop", "Драйверът е {d}, а е нужен {m} или по-нов. Обнови го и рестартирай компютъра.", DRIVERS, d=c["driver"], m=need))
        else:
            out.append(item("driver", "Драйвер", "ok", "Версия {d}", d=c["driver"]))
        if c["used"] > 3.5 and not _ours():
            out.append(item("busy", "Заета видеокарта", "warn", "Друга програма ползва {g} GB от видеокартата. Затвори игрите и другите AI програми.", g=round(c["used"], 1)))

    m = memory()
    if m["ram"] < 30:
        out.append(item("ram", "Памет (RAM)", "warn", "Има {r} GB. Препоръчаните са 32 GB. Ще е по-бавно и може да не стигне за клиповете.", r=m["ram"]))
    else:
        out.append(item("ram", "Памет (RAM)", "ok", "{r} GB", r=m["ram"]))
    if m["limit"] and m["limit"] - m["ram"] < 2 and m["ram"] < 60:
        out.append(item("page", "Виртуална памет", "warn", "Изключена е в Windows и големите модели може да не се заредят. Включи я: Разширени системни настройки, Производителност, Виртуална памет, Автоматично."))

    free, (fs, kind) = shutil.disk_usage(HERE).free / 1e9, drive(HERE)
    need = round(need_gb + 10) if need_gb else 5
    v = {"f": round(free), "n": need}
    if fs.upper().startswith("FAT"):
        out.append(item("disk", "Диск", "stop", "Дискът е {s} и не приема файлове над 4 GB. Премести папката на диск с NTFS.", s=fs))
    elif free < need:
        out.append(item("disk", "Диск", "stop", "Свободни са {f} GB, а са нужни {n} GB. Освободи място или премести папката на друг диск.", **v))
    elif kind in ("removable", "network"):
        out.append(item("disk", "Диск", "warn", "Папката е на външен или мрежов диск. Моделите ще се зареждат бавно. По-добре я премести на вътрешен SSD."))
    elif spinning(HERE):
        out.append(item("disk", "Диск", "warn", "Това е обикновен твърд диск. Ще работи, но зареждането ще е много бавно. По-добре е SSD."))
    else:
        out.append(item("disk", "Диск", "ok", "Свободни {f} GB, нужни {n} GB", **v))

    low = HERE.lower()
    if not writable(HERE):
        out.append(item("folder", "Папка", "stop", "Нямам право да пиша в тази папка. Премести я например на D:\\NoiraDEVIL Studio, а не в Program Files."))
    elif ".zip" in low:
        out.append(item("folder", "Папка", "stop", "Програмата е отворена направо от ZIP файла. Първо го разархивирай в обикновена папка."))
    elif "onedrive" in low or "dropbox" in low or "google drive" in low:
        out.append(item("folder", "Папка", "stop", "Папката се качва в облака и 100 GB ще се качват заедно с нея. Премести я извън OneDrive, Dropbox и Google Drive."))
    elif len(HERE) > 110:
        out.append(item("folder", "Папка", "stop", "Пътят до папката е твърде дълъг за Windows. Премести я по-близо до началото на диска, например D:\\NoiraDEVIL Studio."))
    else:
        out.append(item("folder", "Папка", "ok", "Мога да пиша в нея"))

    sysdir = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32")
    if all(os.path.isfile(os.path.join(sysdir, n)) for n in ("msvcp140.dll", "vcruntime140.dll", "vcruntime140_1.dll")):
        out.append(item("vc", "Visual C++ пакет", "ok", "Инсталиран е"))
    else:
        out.append(item("vc", "Visual C++ пакет", "stop", "Липсва пакетът Visual C++ от Microsoft. Свали го, инсталирай го и провери пак.", VCREDIST))

    if online and need_gb:
        bad = [reach(u) for u in ("https://huggingface.co/", "https://github.com/")]
        if "cert" in bad:
            out.append(item("net", "Интернет", "stop", "Защитената връзка не минава. Провери датата и часа на компютъра, отвори huggingface.co веднъж в Edge и пробвай пак.", "https://huggingface.co/"))
        elif "net" in bad:
            out.append(item("net", "Интернет", "stop", "Не стигам до Hugging Face или GitHub. Провери интернета, VPN и защитната стена."))
        else:
            out.append(item("net", "Интернет", "ok", "Сървърите отговарят"))
    return out


def _ours():
    import brain, engine
    return engine.comfy_running() or brain.running() or brain.comfy_alive()


# ---------- the installed parts ----------
_SEEN = {}


def sound(path):
    """False for a model file that is cut short or broken. Reads only its beginning, so it is quick."""
    try:
        st = os.stat(path)
        key = (st.st_size, st.st_mtime)
        if _SEEN.get(path, (None,))[0] == key:
            return _SEEN[path][1]
        with open(path, "rb") as f:
            head = f.read(8)
            if path.endswith(".gguf"):
                ok = head[:4] == b"GGUF"
            elif path.endswith(".safetensors"):
                n = struct.unpack("<Q", head)[0] if len(head) == 8 else 0
                ok = 1 < n < 3e8 and n + 8 <= st.st_size
                if ok:
                    h = json.loads(f.read(n))
                    ok = max((t["data_offsets"][1] for k, t in h.items() if k != "__metadata__"), default=0) == st.st_size - 8 - n
            else:
                ok = st.st_size > 0
    except (OSError, ValueError, KeyError, TypeError):
        return False
    _SEEN[path] = (key, ok)
    return ok


TORCH = """
import json,sys
out={"packages":[]}
try:
    from importlib import metadata
    try:
        from packaging.requirements import Requirement
    except ImportError:
        from pip._vendor.packaging.requirements import Requirement
    for line in open(sys.argv[1],encoding="utf-8"):
        line=line.split("#")[0].strip()
        if not line or line.startswith("-"): continue
        r=Requirement(line)
        if r.marker and not r.marker.evaluate(): continue
        try:
            v=metadata.version(r.name)
            if not r.specifier.contains(v,prereleases=True): out["packages"].append(line+" ("+v+")")
        except metadata.PackageNotFoundError: out["packages"].append(line)
except Exception as e: out["packages_error"]=repr(e)[:300]
try:
    import torch
    out["torch"]=torch.__version__
    out["cuda"]=torch.cuda.is_available()
    if out["cuda"]:
        a=torch.ones((512,512),device="cuda",dtype=torch.float16)
        out["sum"]=float((a@a).float().sum().cpu())
except Exception as e: out["error"]=str(e)[:600]
print("RESULT"+json.dumps(out))
"""


def torch_test(root):
    r = run([os.path.join(root, "python_embeded", "python.exe"), "-s", "-c", TORCH, os.path.join(root, "ComfyUI", "requirements.txt")], timeout=240, cwd=root)
    m = re.search(r"RESULT(\{.*\})", r.stdout)
    return json.loads(m.group(1)) if m else {"packages": [], "error": (r.stderr or r.stdout)[-600:]}


def nodes_needed():
    import cast
    m = collections.defaultdict(str, image="x", text="x", ivae="x", video="a_pruned_b", turbo="x", vvae="x", avae="x")
    graphs = [cast.image_graph("x", [], "1:1 (Square)", "x", m), cast.video_graph("x", [], "", 5, "x", m, {}), cast.video_graph("x", [], "f.png", 5, "x", m, {})]
    return sorted({n["class_type"] for g in graphs for n in g.values()})


def program(cmd, want):
    try:
        r = run(cmd, timeout=40, cwd=os.path.dirname(cmd[0]))
        return "" if want in (r.stdout + r.stderr) else explain((r.stdout + r.stderr)[-400:] or f"exit code {r.returncode}")
    except (OSError, subprocess.SubprocessError) as e:
        return explain(str(e))


def test(say=lambda title: None):
    """Really uses every installed part once."""
    import brain, engine
    out = []

    def add(id_, title, bad, fix="", good="Работи"):
        text, link = bad if isinstance(bad, tuple) else (bad, "")
        out.append(item(id_, title, "stop" if bad else "ok", text or good, link, fix if bad else ""))
    for p in engine.parts():
        say(p["name"])
        if not p["ok"] and p.get("soft"):
            out.append(item(p["id"], p["name"], "warn", "Липсва. Всичко работи и без него, само че на екрана агентът вижда бутони и текст, а не картината." if p["id"] == "sight" else "Липсва. Всичко работи и без него, само че бутонът „Свръхбързо“ прави клиповете с 4 стъпки." if p["id"] == "ultra" else "Липсва. Всичко работи и без него, само дългите клипове са по-слаби.", fix=p["id"]))
        elif not p["ok"]:
            out.append(item(p["id"], p["name"], "stop", "Липсва или е повреден. Ще го сваля отново." if p["get"] else "Липсва.", fix=p["id"]))
        elif p["id"] == "ffmpeg":
            add("ffmpeg", p["name"], program([engine.ffmpeg(), "-version"], "ffmpeg version"), "ffmpeg")
        elif p["id"] == "llama":
            add("llama", p["name"], program([engine.llama(), "--version"], "version"), "llama")
        elif p["id"] != "comfy":
            out.append(item(p["id"], p["name"], "ok", "Файловете са цели"))
    root = engine.comfy_dir()
    if not root:
        return out
    say("Python пакети")
    try:
        t = torch_test(root)
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        t = {"packages": [], "error": str(e)}
    if "torch" not in t and not t["packages"] and t.get("error") and "cuda" not in t:
        pass  # Python itself did not run, the next finding says why
    elif t["packages"]:
        out.append(item("packages", "Python пакети", "stop", "Липсват или са с грешна версия: {n}", fix="packages", n=", ".join(t["packages"][:6])))
    else:
        out.append(item("packages", "Python пакети", "ok", "Всички са налице"))
    if t.get("sum") == 512 ** 3:
        out.append(item("torch", "Сметки на видеокартата", "ok", "PyTorch {v} смята вярно", v=t["torch"]))
    else:
        text, link = explain(t.get("error") or ("Torch not compiled with CUDA enabled" if not t.get("cuda") else "wrong result"))
        out.append(item("torch", "Сметки на видеокартата", "stop", text, link, fix="" if link else "comfy"))
        return out
    say("Пускане на ComfyUI")
    if brain.card_taken():
        out.append(item("comfy", "ComfyUI", "ok", "Работи"))
        return out
    try:
        end = time.time() + 240
        while not engine.ensure_comfy():
            if time.time() > end:
                raise RuntimeError("ComfyUI не можа да тръгне. Причината е записана в comfy_last_error.log.")
            time.sleep(1)
        have = json.loads(urllib.request.urlopen(brain.COMFY + "/object_info", timeout=60).read())
        lost = [n for n in nodes_needed() if n not in have]
        if lost:
            out.append(item("comfy", "ComfyUI", "stop", "Версията е стара и няма: {n}", fix="comfy", n=", ".join(lost[:5])))
        else:
            out.append(item("comfy", "ComfyUI", "ok", "Тръгва и има всичко нужно"))
    except (OSError, ValueError, RuntimeError) as e:
        text, link = explain(str(e))
        out.append(item("comfy", "ComfyUI", "stop", text, link, fix="" if link else "comfy"))
    return out


# ---------- errors in plain words ----------
KNOWN = [
    (r"driver.{0,40}too old|NVIDIA driver on your system", "Драйверът на видеокартата е стар. Обнови го и рестартирай компютъра.", DRIVERS),
    (r"no kernel image|not compatible with the current PyTorch|not supported by this version of PyTorch", "Видеокартата е твърде стара за тази версия.", ""),
    (r"CUDA is not available|No CUDA GPUs|Torch not compiled with CUDA|Found no NVIDIA driver", "Видеокартата не отговаря. Обнови драйвера и рестартирай компютъра.", DRIVERS),
    (r"WinError 216|WinError 193|not a valid Win32|not compatible with the version of Windows", "Файл на програмата е повреден. Натисни Поправи.", ""),
    (r"WinError 1455|paging file", "Виртуалната памет на Windows не стига. Включи я на Автоматично и рестартирай.", ""),
    (r"out of memory|Allocation on device|OutOfMemory", "Видеопаметта не стигна. Затвори игрите и другите AI програми и пробвай пак с по-кратък клип.", ""),
    (r"WinError 126|WinError 127|DLL load failed|0xc000007b|3221225781|VCRUNTIME|MSVCP", "Липсва пакетът Visual C++ от Microsoft. Свали го, инсталирай го и провери пак.", VCREDIST),
    (r"WinError 225|virus|potentially unwanted", "Антивирусът спря файл на програмата. Добави папката като изключение и натисни Поправи.", ""),
    (r"WinError 5\b|Permission denied|Access is denied|Errno 13", "Windows не ми даде достъп до файл. Провери дали антивирусът не го е спрял и дали папката не е в Program Files.", ""),
    (r"No space left|WinError 112|Errno 28|not enough space on the disk", "Няма достатъчно място на диска.", ""),
    (r"HeaderTooLarge|InvalidHeader|incomplete metadata|MetadataIncompleteBuffer|header too large", "Файл на модел е повреден. Отвори Настройки, Инсталиране и натисни Провери всичко.", ""),
    (r"ModuleNotFoundError|No module named|ImportError", "Липсва Python пакет. Отвори Настройки, Инсталиране и натисни Провери всичко.", ""),
    (r"address already in use|WinError 10048|only one usage of each socket", "Друга програма вече ползва мястото на ComfyUI. Затвори другия ComfyUI и пробвай пак.", ""),
    (r"CERTIFICATE_VERIFY_FAILED", "Защитената връзка не минава. Провери датата и часа на компютъра, отвори huggingface.co веднъж в Edge и пробвай пак.", "https://huggingface.co/"),
]


def explain(text):
    """What a technical error means for the user, and where to go. Unknown errors stay as they are."""
    for pattern, plain, link in KNOWN:
        if re.search(pattern, text or "", re.I):
            return plain, link
    return (text or "").strip()[-300:], ""


def report(found, error=""):
    """A text a user can send when something fails. Without the user name and without chats."""
    import engine
    home = os.path.expanduser("~")
    name = os.path.basename(home)
    lines = ["NoiraDEVIL Studio " + time.strftime("%Y-%m-%d %H:%M"), ""]
    for i in found:
        text = re.sub(r"\{(\w)\}", lambda m: str(i["v"].get(m.group(1), "")), i["text"])
        lines.append(f"[{i['level']}] {i['title']}: {text}")
    if error:
        lines += ["", "Error: " + error]
    for f in ("comfy_last_error.log", "install.log", "model.log"):
        try:
            with open(os.path.join(HERE, f), encoding="utf-8", errors="replace") as h:
                lines += ["", "--- " + f, *h.read().splitlines()[-25:]]
        except OSError:
            pass
    text = "\n".join(lines)
    for a in (home, home.replace("\\", "/"), home.replace("\\", "\\\\")):
        text = re.sub(re.escape(a), "~", text, flags=re.I)
    return re.sub(rf"(?<=[\\/]){re.escape(name)}(?=[\\/])", "~", text, flags=re.I) if len(name) > 2 else text
