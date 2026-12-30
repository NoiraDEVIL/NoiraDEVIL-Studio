"""Everything the program needs to work by itself: finds, installs, starts and stops ComfyUI, the chat engine and the model files."""
import ctypes, glob, hashlib, http.client, json, os, re, shutil, struct, ssl, subprocess, sys, threading, time, urllib.error, urllib.request, zipfile
import check
import finder

HERE = os.path.dirname(os.path.abspath(__file__))
ENG = os.path.join(HERE, "engine")
NOWIN = 0x08000000
HF = "https://huggingface.co/"
ORG, IMG = HF + "Comfy-Org/MiniMax-H3/resolve/main/", HF + "Comfy-Org/MiniMax-H3-Image/resolve/main/"
LOCK = threading.RLock()
RUN = {"proc": None, "fails": 0}


# ---------- where things are ----------
def comfy_dir():
    """The portable folder that holds python_embeded and ComfyUI, or ''."""
    import ext
    for d in (ext.settings().get("comfy_dir") or "", os.path.join(ENG, "ComfyUI_windows_portable")):
        if d and os.path.isfile(os.path.join(d, "ComfyUI", "main.py")) and os.path.isfile(os.path.join(d, "python_embeded", "python.exe")):
            return d
    return ""


def comfy_root():
    d = comfy_dir()
    return os.path.join(d, "ComfyUI") if d else ""


def models_dir():
    return os.path.join(comfy_dir() or os.path.join(ENG, "ComfyUI_windows_portable"), "ComfyUI", "models")


def comfy_python():
    d = comfy_dir()
    if not d:
        raise RuntimeError("ComfyUI още не е инсталиран.")
    return os.path.join(d, "python_embeded", "python.exe")


def ffmpeg():
    p = os.path.join(ENG, "ffmpeg", "ffmpeg.exe")
    return p if os.path.isfile(p) else shutil.which("ffmpeg") or ""


def llama():
    atomic = os.path.join(os.environ.get("APPDATA", ""), "Atomic Chat", "data", "llamacpp-upstream", "backends", "*", "*cuda*", "build", "bin", "llama-server.exe")
    for p in [os.path.join(ENG, "llama", "llama-server.exe"), *sorted(glob.glob(atomic), reverse=True)]:
        if os.path.isfile(p):
            return p
    return ""


def model(folder, *names):
    """First of the names that is on the disk, written the way ComfyUI wants it (relative to its folder)."""
    kind = {VIDEO: "video", PICTURE: "image"}.get(names)
    if kind and chosen(kind):
        return chosen(kind)
    base = os.path.join(models_dir(), folder)
    for n in names:
        if os.path.isfile(os.path.join(base, n)):
            return n
        hit = glob.glob(os.path.join(glob.escape(base), "**", n), recursive=True)
        if hit:
            return os.path.relpath(hit[0], base)
    for n in names:
        p = finder.path(n)
        if p:
            return os.path.relpath(p, finder.base(p))
    return ""


def model_file(folder, *names):
    """The same as a full path: in our models folder, or where the user already had it."""
    n = model(folder, *names)
    if n and names in (VIDEO, PICTURE):
        for d in model_dirs():
            if os.path.isfile(os.path.join(d, n)):
                return os.path.join(d, n)
    p = os.path.join(models_dir(), folder, n)
    return p if n and os.path.isfile(p) else finder.path(os.path.basename(n)) if n else ""


_ABOUT = {}


def about(path):
    """What a MiniMax H3 file is, read from its header: kind 'video', 'image' or '', pruned, quant (partly INT8)."""
    try:
        st = os.stat(path)
        key = (path, st.st_size, st.st_mtime)
        if key not in _ABOUT:
            with open(path, "rb") as f:
                n = struct.unpack("<Q", f.read(8))[0]
                h = json.loads(f.read(n)) if n < 3e8 else {}
            keys = set(h)
            h3 = {"video_patch_proj.weight", "condition_proj.weight"} <= keys and any(k.startswith("token_refiner.") for k in keys)
            _ABOUT[key] = {"kind": ("video" if "audio_patch_proj.weight" in keys else "image") if h3 else "", "pruned": "adaln_t_table" in keys, "quant": any(v.get("dtype") == "I8" for v in h.values())}
        return _ABOUT[key]
    except (OSError, ValueError, struct.error, AttributeError):
        return {"kind": "", "pruned": False, "quant": False}


def model_dirs():
    """The folders with clip and picture models that our ComfyUI sees."""
    d = [os.path.join(models_dir(), "diffusion_models")]
    for n, p in finder.saved().items():
        if (n in VIDEO or n in PICTURE) and os.path.isfile(p) and finder.base(p) not in d:
            d.append(finder.base(p))
    return d


def choices(kind):
    """Every whole MiniMax H3 model of this kind on the disk: name for ComfyUI and size."""
    out = {}
    for d in model_dirs():
        for p in glob.glob(os.path.join(glob.escape(d), "**", "*.safetensors"), recursive=True):
            if about(p)["kind"] == kind and check.sound(p):
                out.setdefault(os.path.relpath(p, d), round(os.path.getsize(p) / 1e9, 1))
    return [{"name": n, "gb": g} for n, g in sorted(out.items(), key=lambda x: x[0].lower())]


def chosen(kind):
    """The model the user picked in the settings, or '' for automatic or when the file is gone."""
    n = ext_settings().get({"video": "video_model", "image": "picture_model"}[kind]) or ""
    return n if n and any(about(os.path.join(d, n))["kind"] == kind for d in model_dirs()) else ""


def ext_settings():
    import ext
    return ext.settings()


def shape_of(name):
    """pruned and quant of a clip model, by the name ComfyUI uses."""
    return next((about(os.path.join(d, name)) for d in model_dirs() if os.path.isfile(os.path.join(d, name))), {"kind": "", "pruned": "_pruned_" in name, "quant": "int8" in name.lower()})


def have(name):
    """One downloadable model file is here and whole, in any version we can use."""
    if name.endswith(".gguf"):
        return any(p and check.sound(p) for p in (os.path.join(HERE, "models", name), finder.path(name)))
    group = next((g for g in (VIDEO, TEXT, PICTURE, VVAE, AVAE, IVAE, TURBO, ULTRA) if name in g), (name,))
    folder = {VIDEO: "diffusion_models", PICTURE: "diffusion_models", TEXT: "text_encoders", TURBO: "loras", ULTRA: "loras"}.get(group, "vae")
    return whole(folder, *group)


def vision_files():
    d = os.path.join(HERE, "models")
    a, b = ((os.path.join(d, n) if os.path.isfile(os.path.join(d, n)) else finder.path(n)) for n in ("Qwen3VL-8B-Instruct-Q4_K_M.gguf", "mmproj-Qwen3VL-8B-Instruct-Q8_0.gguf"))
    return (a, b) if a and b else None


def ollama_vision():
    base = os.environ.get("OLLAMA_MODELS") or os.path.join(os.path.expanduser("~"), ".ollama", "models")
    return os.path.isfile(os.path.join(base, "manifests", "registry.ollama.ai", "library", "qwen2.5vl", "7b"))


# ---------- ComfyUI in the background ----------
def comfy_running():
    return RUN["proc"] is not None and RUN["proc"].poll() is None


def start_comfy():
    """Starts ComfyUI without a window. It closes together with this program."""
    import brain
    with LOCK:
        if brain.comfy_alive() or comfy_running():
            return
        d = comfy_dir()
        if not d:
            raise RuntimeError("ComfyUI не е инсталиран. Отвори Настройки, Инсталиране.")
        cmd = [os.path.join(d, "python_embeded", "python.exe"), "-s", os.path.join(d, "ComfyUI", "main.py"), "--windows-standalone-build", "--disable-auto-launch",
               "--listen", "127.0.0.1", "--port", brain.COMFY.rsplit(":", 1)[1], "--disable-all-custom-nodes",
               "--database-url", "sqlite:///" + os.path.join(HERE, "comfy.db").replace("\\", "/")]
        own_models = finder.write()
        if own_models:
            cmd += ["--extra-model-paths-config", own_models]
        give_nodes(d)
        ours = [n for n in ("NoiraDEVILNodes", "H3-Optimizations", "Noira_H3_LongTake", "MiniMaxH3_Loop", GUARD[0], "ComfyUI-MAGI2-Mamad") if os.path.isdir(os.path.join(d, "ComfyUI", "custom_nodes", n))]
        if ours:
            cmd += ["--whitelist-custom-nodes", *ours, "--reserve-vram", "0", "--fast-disk", "--async-offload", "2", "--disable-comfy-compiler", "--disable-cuda-graphs"]
        log = open(os.path.join(HERE, "comfy.log"), "w", encoding="utf-8")
        RUN["proc"] = subprocess.Popen(cmd, cwd=d, stdin=subprocess.DEVNULL, stdout=log, stderr=log, creationflags=NOWIN | 0x4000)  # below normal: the mouse and other programs go first
        brain.tie(RUN["proc"])


def give_nodes(d):
    """Puts the program's own small ComfyUI nodes in place, and renews them after an update."""
    for src in glob.glob(os.path.join(glob.escape(HERE), "lib", "node_*.py")):
        out = os.path.join(d, "ComfyUI", "custom_nodes", os.path.basename(src)[5:-3], "__init__.py")
        try:
            with open(src, "rb") as f:
                new = f.read()
            if os.path.isfile(out):
                with open(out, "rb") as f:
                    if f.read() == new:
                        continue
            os.makedirs(os.path.dirname(out), exist_ok=True)
            with open(out, "wb") as f:
                f.write(new)
        except OSError as e:
            print("node:", e, flush=True)


def ensure_comfy():
    """True when ComfyUI answers. Otherwise starts it; the caller asks again a little later."""
    import brain
    if brain.comfy_alive():
        RUN["fails"] = 0
        return True
    if RUN["proc"] is not None and not comfy_running():
        RUN["proc"], RUN["fails"] = None, RUN["fails"] + 1
        shutil.copyfile(os.path.join(HERE, "comfy.log"), os.path.join(HERE, "comfy_last_error.log"))
        if RUN["fails"] >= 3:
            RUN["fails"] = 0
            with open(os.path.join(HERE, "comfy_last_error.log"), encoding="utf-8", errors="replace") as f:
                raw = f.read()[-6000:]
            plain, link = check.explain(raw)
            raise RuntimeError(plain if plain != raw.strip()[-300:] else "ComfyUI не можа да тръгне. Причината е записана в comfy_last_error.log.")
        time.sleep(5)
    start_comfy()
    return False


def progress():
    """The step ComfyUI is at, read from its own log: (step, of). (0, 0) while it loads, None when nothing runs."""
    try:
        with open(os.path.join(HERE, "comfy.log"), "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 12000))
            text = f.read().decode("utf-8", "replace")
    except OSError:
        return None
    if not comfy_running():
        return None
    text = text[text.rfind("Prompt executed") + 1:]
    m = re.findall(r"\|\s*(\d+)/(\d+) \[", text)
    if g := re.findall(r"Step (\d+) of (\d+), ", text):  # MAGI-2 writes its steps in words, each one when it is done
        return [int(g[-1][0]), int(g[-1][1])]
    if g := re.findall(r"About \d+ s for the (\d+) steps", text):
        return [0, int(g[-1])]
    return [int(m[-1][0]), int(m[-1][1])] if m else [0, 0]


def lora_ignored():
    """True when ComfyUI wrote during the last job that it does not know most names inside a LoRA."""
    try:
        with open(os.path.join(HERE, "comfy.log"), encoding="utf-8", errors="replace") as f:
            text = f.read()[-400000:]
    except OSError:
        return False
    return text[text.rfind("got prompt"):].count("lora key not loaded") > 100


# ---------- what is needed ----------
def hardware():
    """The card, its generation and the memory. Asked once a minute, because it takes a moment."""
    if time.time() - HW["time"] > 60:
        c = check.card() or {}
        HW.update(time=time.time(), gpu=c.get("gpu", ""), vram=c.get("vram", 0), cap=c.get("cap", 0), ram=check.memory()["ram"])
    return {"gpu": HW["gpu"], "vram": HW["vram"], "cap": HW["cap"], "ram": HW["ram"], "free": round(shutil.disk_usage(HERE).free / 1e9)}


HW = {"time": 0}


VIDEO = ("minimax_h3_fl2va_bf16.safetensors", "minimax_h3_fl2va_pruned_int8_convrot.safetensors", "minimax_h3_fl2va_int8_convrot.safetensors")
TEXT = ("qwen3vl_32b_minimax_h3_int8_convrot.safetensors",)
PICTURE = ("minimax_h3_image_pruned_int8_convrot.safetensors",)
VVAE, AVAE, IVAE = ("minimax_h3_video_vae_fp16.safetensors",), ("minimax_h3_audio_vae_fp32.safetensors",), ("minimax_h3_image_vae_fp16.safetensors",)
TURBO = ("minimax_pi_h3_1_5_4step_fl2va_pruned_rank_64_fp16.safetensors",)
ULTRA = ("minimax_pi_h3_1_5_2step_fl2va_pruned_rank_64_fp16.safetensors",)


def whole(folder, *names):
    """The model is on the disk and its file is not cut short."""
    p = model_file(folder, *names)
    return bool(p) and check.sound(p)


# Protection for long clips by Roycho (GPL-3.0). It is taken from its own page, in exactly the version that was tested.
GUARD = ("geiru_context_suite", "1dab20732515d545746be38e52ae02625c1ed39b", "9cf82f29f4f239c87831e9488461655cfc0373320e7efb2984225970f3b9bfd7")


def guard_here():
    d = comfy_dir()
    return bool(d) and os.path.isfile(os.path.join(d, "ComfyUI", "custom_nodes", GUARD[0], "__init__.py"))


def parts():
    """Every part: is it here and whole, and if not, what has to be downloaded (address, place, GB)."""
    import brain, ext
    m, own = models_dir(), os.path.join(HERE, "models")
    gh = "https://github.com/"
    chat = ("Muse-Glimmer-1.5-30B-UD-Q4_K_XL.gguf", HF + "unsloth/Muse-Glimmer-1.5-30B-GGUF/resolve/main/Muse-Glimmer-1.5-30B-UD-Q4_K_XL.gguf", 15.69)
    eye = HF + "Qwen/Qwen3-VL-8B-Instruct-GGUF/resolve/main/"
    hw = hardware()
    weak = hw["ram"] < 30 or hw["vram"] < 12
    comfy = ("ComfyUI_windows_portable_nvidia_cu126.7z", 1.86) if 0 < hw["cap"] < 7.5 else ("ComfyUI_windows_portable_nvidia.7z", 1.97)
    return [
        {"id": "ffmpeg", "name": "Видео инструменти (ffmpeg)", "ok": bool(ffmpeg()), "get": [("https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip", "zip:ffmpeg", 0.12)]},
        {"id": "llama", "name": "Двигател за чат модела", "ok": bool(llama()), "get": [
            (gh + "ggml-org/llama.cpp/releases/download/b13597/llama-b13597-bin-win-cuda-12.4-x64.zip", "zip:llama", 0.41),
            (gh + "ggml-org/llama.cpp/releases/download/b13597/cudart-llama-bin-win-cuda-12.4-x64.zip", "zip:llama", 0.39)]},
        {"id": "eyes", "name": "Модел, който вижда снимките", "ok": bool(vision_files() or ollama_vision()), "get": [
            (eye + "Qwen3VL-8B-Instruct-Q4_K_M.gguf", own, 5.03), (eye + "mmproj-Qwen3VL-8B-Instruct-Q8_0.gguf", own, 0.75)]},
        {"id": "chat", "name": "Чат модел", "ok": os.path.isfile(ext.settings()["model"]) or bool(ext.models()) and (not weak or bool(vision_files())),
         "get": [] if weak else [(chat[1], own, chat[2])]},
        {"id": "comfy", "name": "ComfyUI", "ok": bool(comfy_dir()), "get": [(gh + "Comfy-Org/ComfyUI/releases/download/v0.50.0/" + comfy[0], "7z:.", comfy[1])]},
        {"id": "text", "name": "Разбиране на описанията", "ok": whole("text_encoders", *TEXT), "get": [(ORG + "text_encoders/" + TEXT[0], os.path.join(m, "text_encoders"), 27.14)]},
        {"id": "image", "name": "Модел за снимки", "ok": whole("diffusion_models", *PICTURE) and whole("vae", *IVAE), "get": [
            (IMG + "diffusion_models/" + PICTURE[0], os.path.join(m, "diffusion_models"), 20.98), (IMG + "vae/" + IVAE[0], os.path.join(m, "vae"), 1.17)]},
        {"id": "video", "name": "Модел за клипове с говор", "ok": whole("diffusion_models", *VIDEO) and whole("vae", *VVAE) and whole("vae", *AVAE) and whole("loras", *TURBO), "get": [
            (ORG + "diffusion_models/" + VIDEO[1], os.path.join(m, "diffusion_models"), 20.97), (ORG + "vae/" + VVAE[0], os.path.join(m, "vae"), 5.21),
            (ORG + "vae/" + AVAE[0], os.path.join(m, "vae"), 0.61), (HF + "Kijai/MiniMax-H3_comfy/resolve/main/loras/pi-H3/" + TURBO[0], os.path.join(m, "loras"), 0.58)]},
        {"id": "guard", "name": "Защита за дълги клипове (Geiru Context Suite от Roycho)", "ok": guard_here(), "soft": True, "get": [
            (gh + "roycho87/geiru_context_suite/archive/" + GUARD[1] + ".zip", "node:" + GUARD[0], 0.024)]},
        {"id": "ultra", "name": "Свръхбързи клипове (pi-H3 1.5 с 2 стъпки)", "ok": whole("loras", *ULTRA), "soft": True, "get": [
            (HF + "Kijai/MiniMax-H3_comfy/resolve/main/loras/pi-H3/" + ULTRA[0], os.path.join(m, "loras"), 0.58)]},
        {"id": "sight", "name": "Очи за екрана (чат моделът вижда картината)", "ok": bool(brain.eyes_file()) or "muse-glimmer-1.5-30b" not in str(brain.CONFIG["model"]).lower(), "soft": True, "get": [
            (HF + "unsloth/Muse-Glimmer-1.5-30B-GGUF/resolve/3fd47b689ebdc2e160b537717cae869a85e1811a/" + brain.EYES, own, 1.66)]},
    ]


def complete():
    """Everything that is needed is here. A soft part only makes something better."""
    return all(p["ok"] or p.get("soft") for p in parts())


def missing_files(p):
    if p["ok"]:
        return []
    return [g for g in p["get"] if g[1].startswith(("zip:", "7z:", "node:")) or not have(os.path.basename(g[0]))]


def overview():
    out = [{"id": p["id"], "name": p["name"], "ok": p["ok"], "gb": round(sum(g[2] for g in missing_files(p)), 2)} for p in parts()]
    return {"parts": out, "hardware": hardware(), "ready": complete(), "job": status(), "check": LAST["check"], "test": LAST["test"], "begun": begun(), "search": finder.STATE}


def begun():
    """Bytes of downloads that were interrupted and will go on."""
    n = 0
    for d in (os.path.join(ENG, "downloads"), os.path.join(HERE, "models"), *(os.path.join(models_dir(), x) for x in ("text_encoders", "diffusion_models", "vae", "loras"))):
        n += sum(os.path.getsize(f) for f in glob.glob(os.path.join(glob.escape(d), "*.part")))
    return n


# ---------- installing ----------
JOB = {"on": False, "part": "", "file": "", "done": 0, "total": 0, "error": "", "link": "", "step": "", "stop": False, "before": 0.0, "size": 0.0, "all": 0.0, "speed": [], "top": 0, "tests": 0}
LAST = {"check": [], "test": []}
HASH = {  # published by GitHub for these releases
    "ComfyUI_windows_portable_nvidia.7z": "ee186ed7678eba4ce4afde6c1d4c0ff8eff708043fa7bf926c2bdb28e7b59f1d",
    "ComfyUI_windows_portable_nvidia_cu126.7z": "13708eed38230bd4da56f689d46dea0e9308dcf487381baff997553f46b5d309",
    "llama-b13597-bin-win-cuda-12.4-x64.zip": "b915c6c05050852fc3167bb781ff173102e4a4942c547b80a5bd080060f55a0c",
    "cudart-llama-bin-win-cuda-12.4-x64.zip": "8c79a9b226de4b3cacfd1f83d24f962d0773be79f1e7b75c6af4ded7e32ae1d6",
    "7zr.exe": "e80db2dad715a6c5adabe292d31ed54e11f4e9b99ca349827b50573b175891bc"}
UNPACKER = "https://github.com/ip7z/7zip/releases/download/26.06/7zr.exe"


def note(*a):
    """Writes to install.log what happened, so that a failure can be explained later."""
    try:
        with open(os.path.join(HERE, "install.log"), "a", encoding="utf-8") as f:
            print(time.strftime("%H:%M:%S"), *a, file=f)
    except OSError:
        pass


def status():
    """How far the whole installation is: percent, GB, speed and the time that is left."""
    out = {k: JOB[k] for k in ("on", "part", "file", "error", "link", "step")}
    here = 0.0
    if JOB["total"] and JOB["step"] in ("download", "retry"):
        here = JOB["size"] * min(1, JOB["done"] / JOB["total"])
    elif JOB["step"] in ("check", "unpack"):
        here = JOB["size"]
    got = min(JOB["all"], JOB["before"] + here)
    out.update(got=round(got, 2), all=round(JOB["all"], 2), percent=0, speed=0, left=0)
    if JOB["step"] == "test":
        out["percent"] = 99 if JOB["all"] else min(99, JOB["tests"] * 10)
    elif JOB["all"]:
        JOB["top"] = out["percent"] = max(JOB["top"], min(98, int(98 * got / JOB["all"])))
    now, seen = time.time(), JOB["speed"]
    if JOB["on"] and JOB["step"] == "download":
        if not seen or now - seen[-1][0] >= 1:
            seen.append((now, got))
            del seen[:-30]
        if len(seen) > 3 and seen[-1][1] > seen[0][1]:
            gbs = (seen[-1][1] - seen[0][1]) / (seen[-1][0] - seen[0][0])
            out.update(speed=round(gbs * 1000, 1), left=round((JOB["all"] - got) / gbs))
    return out


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a):
        return None


def expected_hash(url):
    """Hugging Face tells the SHA-256 of large files before the download."""
    if not url.startswith(HF):
        return ""
    try:
        urllib.request.build_opener(NoRedirect).open(urllib.request.Request(url, method="HEAD", headers={"User-Agent": "NoiraDEVIL-Studio"}), timeout=30)
    except urllib.error.HTTPError as e:
        tag = (e.headers.get("X-Linked-Etag") or "").strip('"')
        return tag if re.fullmatch(r"[0-9a-f]{64}", tag) else ""
    except OSError:
        pass
    return ""


def disk_error(e):
    """A plain message when writing failed because of the disk or an antivirus, '' for network trouble."""
    if isinstance(e, (PermissionError, FileNotFoundError, IsADirectoryError)) or getattr(e, "errno", 0) == 28 or getattr(e, "winerror", 0) in (5, 32, 112, 225, 1392):
        return check.explain(f"WinError {getattr(e, 'winerror', 0)}: {e}")
    if isinstance(getattr(e, "reason", e), ssl.SSLCertVerificationError):
        return check.explain("CERTIFICATE_VERIFY_FAILED")
    return None


class Trouble(RuntimeError):
    def __init__(self, text, link=""):
        super().__init__(text)
        self.link = link


def pause(seconds):
    """Waits before the next attempt. The screen says so, and Stop works."""
    JOB.update(step="retry")
    for _ in range(min(30, seconds)):
        if JOB["stop"]:
            raise Trouble("Свалянето е спряно.")
        time.sleep(1)


QUIET, WATCH, SLOW, TRIES = 30, 45, 50_000, 40  # seconds without a byte, seconds to measure, bytes a second that are too few, attempts


class Asleep(ConnectionError):
    """The connection is open but almost nothing comes through."""


def fetch(url, to, again=True):
    """Downloads one file. Goes on from where it stopped, and checks size and SHA-256."""
    os.makedirs(os.path.dirname(to), exist_ok=True)
    part, tries, slow = to + ".part", 0, 0
    JOB.update(file=os.path.basename(to), done=0, total=0, step="download")
    note("download", os.path.basename(to))
    while True:
        have = os.path.getsize(part) if os.path.exists(part) else 0
        h = {"User-Agent": "NoiraDEVIL-Studio", **({"Range": f"bytes={have}-"} if have else {})}
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=QUIET) as r:
                if have and r.status != 206:
                    have = 0
                total = have + int(r.headers.get("Content-Length") or 0)
                JOB.update(done=have, total=total, step="download")
                if total - have + 3e9 > shutil.disk_usage(os.path.dirname(to)).free:
                    raise Trouble("Няма достатъчно място на диска.")
                since, mark = time.time(), have
                with open(part, "ab" if have else "wb") as f:
                    while b := r.read1(1 << 17):  # what has come, without waiting for a full block
                        if JOB["stop"]:
                            raise Trouble("Свалянето е спряно.")
                        f.write(b)
                        JOB["done"] += len(b)
                        if time.time() - since >= WATCH:
                            if JOB["done"] - mark < SLOW * WATCH and slow < 4:  # a really slow line is accepted after four attempts
                                slow += 1
                                raise Asleep(f"only {JOB['done'] - mark} bytes in {WATCH} s")
                            since, mark, tries = time.time(), JOB["done"], 0
            if JOB["done"] < total:
                raise ConnectionError("cut")
            break
        except urllib.error.HTTPError as e:
            if e.code == 416 and have:
                break
            note("refused", os.path.basename(to), e.code)
            if e.code in (408, 429, 500, 502, 503, 504) and tries < TRIES:
                tries += 1
                pause(5 * tries)
                continue
            raise Trouble("Сървърът отказа един от файловете. Натисни пак след малко.")
        except (OSError, http.client.HTTPException) as e:
            bad = disk_error(e)
            note("trouble", type(e).__name__, e, f"at {JOB['done'] / 1e9:.2f} GB")
            if bad:
                raise Trouble(*bad)
            tries += 1
            if tries > TRIES:
                raise Trouble("Интернет връзката прекъсна. Натисни пак и ще продължа от същото място.")
            pause(3 * tries)
    want = HASH.get(os.path.basename(url)) or expected_hash(url)
    if want:
        JOB.update(step="check")
        s = hashlib.sha256()
        with open(part, "rb") as f:
            while b := f.read(1 << 22):
                s.update(b)
        if s.hexdigest() != want:
            os.remove(part)
            note("wrong checksum", os.path.basename(to))
            if again:
                return fetch(url, to, False)
            raise Trouble("Файлът не се свали правилно. Натисни пак.")
    try:
        os.replace(part, to)
    except OSError as e:
        raise Trouble(*(disk_error(e) or check.explain(str(e))))


def unpack(kind, archive, where):
    JOB.update(step="unpack")
    note("unpack", os.path.basename(archive))
    if kind == "7z":
        tmp = os.path.join(ENG, "_new")
        shutil.rmtree(tmp, ignore_errors=True)
        os.makedirs(tmp)
        tar = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "tar.exe")
        try:
            r = subprocess.run([tar, "-xf", archive, "-C", tmp], capture_output=True, text=True, errors="replace", stdin=subprocess.DEVNULL, creationflags=NOWIN)
            bad = r.stderr[-400:] if r.returncode else ""
        except OSError as e:
            bad = str(e)
        if bad:  # the tar of older Windows 10 cannot read this kind of archive
            note("tar failed", bad)
            shutil.rmtree(tmp, ignore_errors=True)
            os.makedirs(tmp)
            tool = os.path.join(ENG, "downloads", "7zr.exe")
            if not os.path.isfile(tool):
                fetch(UNPACKER, tool)
                JOB.update(step="unpack")
            r = subprocess.run([tool, "x", "-y", "-o" + tmp, archive], capture_output=True, text=True, errors="replace", stdin=subprocess.DEVNULL, creationflags=NOWIN)
            if r.returncode:
                note("7zr failed", (r.stdout + r.stderr)[-400:])
                raise Trouble("Не успях да разархивирам ComfyUI. Натисни пак.")
        for n in os.listdir(tmp):
            src, dst = os.path.join(tmp, n), os.path.join(ENG, n)
            shutil.copytree(src, dst, dirs_exist_ok=True) if os.path.isdir(src) else shutil.copyfile(src, dst)
        shutil.rmtree(tmp, ignore_errors=True)
        return
    if kind == "node":
        return add_node(archive)
    os.makedirs(where, exist_ok=True)
    with zipfile.ZipFile(archive) as z:  # only the programs, without folders
        for i in z.infolist():
            n = os.path.basename(i.filename)
            if n.lower().endswith((".exe", ".dll")):
                with z.open(i) as a, open(os.path.join(where, n), "wb") as b:
                    shutil.copyfileobj(a, b, 1 << 20)


def add_node(archive):
    """Puts the protection for long clips into ComfyUI, only if its code is exactly the tested one."""
    top, s = os.path.join(comfy_dir(), "ComfyUI", "custom_nodes"), hashlib.sha256()
    with zipfile.ZipFile(archive) as z:
        names = [n for n in z.namelist() if not n.endswith("/") and ".." not in n and ":" not in n and "/" in n]
        for n in sorted(n for n in names if n.endswith(".py")):
            s.update(n.split("/", 1)[1].encode() + b"\0" + z.read(n).replace(b"\r\n", b"\n"))
        if s.hexdigest() != GUARD[2]:
            note("wrong code", os.path.basename(archive))
            raise Trouble("Файлът не се свали правилно. Натисни пак.")
        tmp, out = os.path.join(top, GUARD[0] + ".new"), os.path.join(top, GUARD[0])
        shutil.rmtree(tmp, ignore_errors=True)
        for n in names:
            rest = n.split("/", 1)[1]
            if rest.startswith(("media/", "example_workflows/", ".")):
                continue
            to = os.path.join(tmp, *rest.split("/"))
            os.makedirs(os.path.dirname(to), exist_ok=True)
            with open(to, "wb") as f:
                f.write(z.read(n))
    if not os.path.exists(out):
        os.replace(tmp, out)


def own(id_):
    """Only parts inside this folder are replaced, never a ComfyUI or a tool the user had before."""
    p = {"comfy": comfy_dir(), "ffmpeg": ffmpeg(), "llama": llama()}.get(id_, "")
    return not p or os.path.abspath(p).lower().startswith(os.path.abspath(ENG).lower() + os.sep)


def packages():
    """Installs the Python packages that ComfyUI itself asks for."""
    d = comfy_dir()
    JOB.update(part="Python пакети", file="", step="packages")
    note("packages")
    r = subprocess.run([os.path.join(d, "python_embeded", "python.exe"), "-s", "-m", "pip", "install", "--no-input", "--disable-pip-version-check", "-r", os.path.join(d, "ComfyUI", "requirements.txt")],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=d, stdin=subprocess.DEVNULL, creationflags=NOWIN)
    note((r.stdout + r.stderr)[-1500:])
    if r.returncode:
        raise Trouble("Не успях да поправя Python пакетите. Провери интернета и пробвай пак.")


def awake(on):
    """Keeps Windows from falling asleep during the download."""
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000001 if on else 0x80000000)


def begin():
    with LOCK:
        if JOB["on"]:
            raise ValueError("Вече се инсталира.")
        JOB.update(on=True, error="", link="", stop=False, part="", file="", done=0, total=0, step="", before=0.0, size=0.0, all=0.0, speed=[], top=0, tests=0)


def bring(force=()):
    """Downloads and unpacks everything that is missing or broken. force: parts that are taken again although they are here."""
    todo = []
    for p in parts():
        files = p["get"] if p["id"] in force and p["get"][0][1].startswith(("zip:", "7z:", "node:")) else missing_files(p)
        todo += [(p["name"], *g) for g in files]
    left = sum(g[3] for g in todo)
    JOB.update(all=left, before=0.0)
    if not force and left:  # an interrupted installation goes on from the percent where it stopped
        whole_ = max(left, plan())
        plan(whole_)
        JOB.update(all=whole_, before=whole_ - left)
    for name, url, place, gb in todo:
        JOB.update(part=name, size=gb)
        base = os.path.basename(url)
        if place.startswith("node:"):  # everything works without it, so it never stops the installation
            arc = os.path.join(ENG, "downloads", base)
            try:
                fetch(url, arc)
                unpack("node", arc, "")
            except (Trouble, OSError, zipfile.BadZipFile) as e:
                if JOB["stop"]:
                    raise
                note("without the protection for long clips:", e)
            if os.path.isfile(arc):
                os.remove(arc)
            JOB["before"] += gb
            JOB["size"] = 0.0
            continue
        if place.startswith(("zip:", "7z:", "node:")):
            kind, sub = place.split(":", 1)
            arc = os.path.join(ENG, "downloads", base)
            if not os.path.isfile(arc):
                fetch(url, arc)
            try:
                unpack(kind, arc, os.path.join(ENG, sub))
            except zipfile.BadZipFile:
                os.remove(arc)
                fetch(url, arc)
                unpack(kind, arc, os.path.join(ENG, sub))
            os.remove(arc)
        else:
            fetch(url, os.path.join(place, base))
        JOB["before"] += gb
        JOB["size"] = 0.0


def plan(gb=None):
    """Remembers how big the whole installation was when it began."""
    p = os.path.join(HERE, "install_plan.json")
    try:
        if gb is None:
            with open(p, encoding="utf-8") as f:
                return float(json.load(f)["gb"])
        with open(p, "w", encoding="utf-8") as f:
            json.dump({"gb": gb}, f)
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return gb or 0.0


def testing(title):
    JOB.update(part=title, file="", step="test", tests=JOB["tests"] + 1)


def work(job):
    def go():
        awake(True)
        try:
            job()
        except zipfile.BadZipFile:
            JOB["error"] = "Файлът не се свали правилно. Натисни пак."
        except Exception as e:
            JOB["error"], JOB["link"] = (str(e), e.link) if isinstance(e, Trouble) else check.explain(str(e))
            note("stopped:", type(e).__name__, e)
        finally:
            awake(False)
            JOB.update(on=False, part="", file="", step="")
    begin()
    threading.Thread(target=go, daemon=True).start()


def look():
    """The check before the installation."""
    need = sum(g[2] for p in parts() for g in missing_files(p))
    LAST["check"] = check.computer(max(0, need - begun() / 1e9))
    return LAST["check"]


def install(anyway=False):
    """Checks the computer, brings everything and tests it."""
    def job():
        JOB.update(step="look")
        if any(i["level"] == "stop" for i in look()) and not anyway:
            raise Trouble("Първо оправи отбелязаното в червено и натисни пак.")
        bring()
        import bridge
        bridge.place()
        LAST["test"] = check.test(testing)
        if any(i["level"] == "stop" for i in LAST["test"]):
            raise Trouble("Инсталирането свърши, но една част не работи. Натисни Поправи.")
        note("ready")
        if os.path.isfile(os.path.join(HERE, "install_plan.json")):
            os.remove(os.path.join(HERE, "install_plan.json"))
    work(job)


def examine():
    """The big check: the computer and every part."""
    def job():
        JOB.update(step="look")
        look()
        LAST["test"] = check.test(testing)
    work(job)


def repair():
    """Fixes what the last check found, then checks again."""
    def job():
        if not LAST["test"]:
            LAST["test"] = check.test(testing)
        wrong = {i["fix"] for i in LAST["test"] if i["level"] == "stop" and i["fix"]}
        import brain
        if wrong & {"comfy", "packages"}:
            stop_comfy()
        if "llama" in wrong:
            brain.stop_model()
        foreign = [i for i in wrong & {"comfy", "ffmpeg", "llama"} if not own(i)]
        if "comfy" in foreign:
            raise Trouble("Повредена част е в твоя собствен ComfyUI. Не го пипам. Изтрий адреса му по-долу и ще сложа отделен.")
        bring(wrong)
        if "packages" in wrong:
            packages()
        LAST["test"] = check.test(testing)
        if any(i["level"] == "stop" for i in LAST["test"]):
            raise Trouble("Още има неизправна част. Копирай отчета и го прати на този, от когото имаш програмата.")
    work(job)


def stop_comfy():
    if comfy_running():
        RUN["proc"].terminate()
        try:
            RUN["proc"].wait(20)
        except subprocess.TimeoutExpired:
            RUN["proc"].kill()
        RUN["proc"] = None
