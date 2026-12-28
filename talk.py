"""Talking with the agent: what the user says becomes text, and answers are read aloud. Everything stays on this computer and no recording is kept."""
import ctypes, glob, hashlib, http.client, json, os, queue, re, shutil, subprocess, sys, tempfile, threading, time, urllib.error, urllib.request, zipfile

import brain, engine, ext

HERE = os.path.dirname(os.path.abspath(__file__))
NOWIN = 0x08000000
DIR, NOIRA = os.path.join(HERE, "tools", "hear"), os.path.join(HERE, "tools", "noira")
SAMPLE = os.path.join(HERE, "lib", "noira_voice.pt")
# Listening: sherpa-onnx (Apache-2.0) and the model Parakeet TDT 0.6B v3 of NVIDIA (CC BY 4.0), from their own pages. 25 languages of Europe, about 0.2 s for a sentence, on the processor.
PY = "https://files.pythonhosted.org/packages/"
HF = "https://huggingface.co/csukuangfj/sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8/resolve/1b9656b62082e659d631466eedad15e7fa75b2e0/"
GET = [(PY + "37/1f/2bff44104837261ec0683ba28a64a5ab0d8ecce65e30d467216cc9fb9662/sherpa_onnx-1.13.6-cp311-cp311-win_amd64.whl", "a.whl", 2274704, "2cfdcff8a6db07afbf929a1468d5fdeb1908c4ce20582746244ede01e9319628"),
       (PY + "81/61/d32923b9f6fa039271760e1c642ffd496b8e2b3340e084bd9b0c7b568448/sherpa_onnx_core-1.13.6-py3-none-win_amd64.whl", "b.whl", 16522526, "9e7ac522b4f108412f6a1173c0e512c65e98d4714d9d9aa0002279d588d2e699"),
       (HF + "tokens.txt", "model/tokens.txt", 93939, "d58544679ea4bc6ac563d1f545eb7d474bd6cfa467f0a6e2c1dc1c7d37e3c35d"),
       (HF + "decoder.int8.onnx", "model/decoder.int8.onnx", 11845274, "0222a86147299d4dee90edf95b6d13827edb42ad8b7c9cf0b2582f030937c0b5"),
       (HF + "joiner.int8.onnx", "model/joiner.int8.onnx", 6355277, "cbd02f3696e9944970111fb439d9c3fd365a80374565f13f2b9c7007d253fc98"),
       (HF + "encoder.int8.onnx", "model/encoder.int8.onnx", 653312901, "75746d7d8c3c386eb12e4a853f97bc821c577f2635aba078777ed3466c5dfd2f")]
# Noira's voice: OmniVoice of k2-fsa (code Apache-2.0, model CC BY-NC: not for commercial use) with the Higgs audio tokenizer of Boson AI, from their own pages.
OV = "https://huggingface.co/k2-fsa/OmniVoice/resolve/3fc979d1cd72492cd679c5ac2611e0d7ac047ba1/"
GET_NOIRA = [(PY + "63/68/862ac66ab83a28e43400c8bf608ac5f1d6d16a0b583540d8bd9d4297b663/omnivoice-0.2.1-py3-none-any.whl", "a.whl", 168460, "23f113ef51116a16308b55c4c2ac9c08efca7dfb594802f5c8adfb7523313ccc"),
             (OV + "config.json", "model/config.json", 2238, "5e359117e13b420c5e0c925d4aba650d624767131f1d1746928f8b850d5dc372"),
             (OV + "tokenizer_config.json", "model/tokenizer_config.json", 533, "49f78845596a82bf15c83673794bdf9f76f812b11f60ab6a2239d9be65b00676"),
             (OV + "chat_template.jinja", "model/chat_template.jinja", 4168, "a55ee1b1660128b7098723e0abcd92caa0788061051c62d51cbe87d9cf1974d8"),
             (OV + "tokenizer.json", "model/tokenizer.json", 11423986, "408f669b7e2b045fdf54201d815bd364e6667dbd845115da81239c40bc6dcfd1"),
             (OV + "audio_tokenizer/config.json", "model/audio_tokenizer/config.json", 2531, "eefb20806f7104e77c9a5277c9df0f9bb8826b08eb1d4e8ab2b9829b6ef9fac1"),
             (OV + "audio_tokenizer/preprocessor_config.json", "model/audio_tokenizer/preprocessor_config.json", 206, "ae61eea88558608ee2fa86d2aec9fce8d99a5ff75d09cb7651ccce21ae1d9084"),
             (OV + "audio_tokenizer/model.safetensors", "model/audio_tokenizer/model.safetensors", 805665628, "fe7c5e8785e0a05833e1bfc3e002ec7f55af21e306b2e7154a448c1f54ccfb0d"),
             (OV + "model.safetensors", "model/model.safetensors", 2450344112, "730839316de585f4c8298ec0e1712efc10fb19c6fa4e36eb741cb8d51ebcf6aa")]
NOW = {"on": "", "done": 0, "all": 0, "error": "", "of": ""}  # on: what is being downloaded, "ear" or "noira"
LOCK, SAY, VOICES, LAST = threading.RLock(), threading.RLock(), {"list": None}, {"talk": 0}
# where VoiceStudio and the Hugging Face tools keep models, so that nothing is downloaded twice
CACHES = (os.path.join(os.environ.get("LOCALAPPDATA", ""), "OmniVoice", "hf_cache"), os.path.join(os.path.expanduser("~"), ".cache", "huggingface", "hub"))


def cached(repo, need):
    for c in CACHES:
        for d in glob.glob(os.path.join(glob.escape(c), "models--" + repo.replace("/", "--"), "snapshots", "*")):
            if all(os.path.isfile(os.path.join(d, n)) for n in need):
                return d
    return ""


def ear():
    """Engine and model of the fast listening, or nothing."""
    need, lib = ("encoder.int8.onnx", "decoder.int8.onnx", "joiner.int8.onnx", "tokens.txt"), os.path.join(DIR, "lib")
    m = os.path.join(DIR, "model")
    m = m if all(os.path.isfile(os.path.join(m, n)) for n in need) else cached("csukuangfj/sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8", need)
    return (lib, m) if m and os.path.isdir(os.path.join(lib, "sherpa_onnx")) and sys.version_info[:2] == (3, 11) else ()


def own():
    """Whisper of ComfyUI's Python, when a good model is already here. Slower, only for computers without the fast listening."""
    try:
        p = engine.comfy_python()
    except RuntimeError:
        return ""
    d = os.path.join(os.getenv("XDG_CACHE_HOME", os.path.join(os.path.expanduser("~"), ".cache")), "whisper")
    ok = os.path.isdir(os.path.join(os.path.dirname(p), "Lib", "site-packages", "whisper")) and any(os.path.isfile(os.path.join(d, n + ".pt")) for n in ("medium", "large-v3"))
    return p if ok else ""


NEED = ("model.safetensors", "config.json", "tokenizer.json", os.path.join("audio_tokenizer", "model.safetensors"))


def noira_model():
    m = os.path.join(NOIRA, "model")
    return m if all(os.path.isfile(os.path.join(m, n)) for n in NEED) else cached("k2-fsa/OmniVoice", NEED)


def noira_home():
    """ComfyUI's Python, which runs the voice, and why it cannot, if it cannot."""
    try:
        p = engine.comfy_python()
    except RuntimeError:
        return "", "Първо инсталирай ComfyUI: Настройки, Инсталиране."
    v = [re.findall(r"\d+", os.path.basename(d))[:2] for d in glob.glob(os.path.join(glob.escape(os.path.dirname(p)), "Lib", "site-packages", "transformers-*.dist-info"))]
    if not any(len(x) == 2 and (int(x[0]), int(x[1])) >= (5, 3) for x in v):
        return "", "Твоят ComfyUI е стар за този глас. Обнови го и опитай пак."
    return p, ""


def noira():
    """Everything that Noira's voice needs, or nothing."""
    lib, m = os.path.join(NOIRA, "lib"), noira_model()
    if not m or not os.path.isdir(os.path.join(lib, "omnivoice")) or not os.path.isfile(SAMPLE):
        return ()
    p = noira_home()[0]
    return (p, lib, m) if p else ()


def noira_get():
    """What is still missing for her voice."""
    return [g for g in GET_NOIRA if g[1].endswith(".whl")] if noira_model() else GET_NOIRA


class Helper:
    """A process that stays open and answers one line for one line."""
    def __init__(self, cmd):
        self.p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8", creationflags=NOWIN)
        brain.tie(self.p)
        self.q = queue.Queue()
        threading.Thread(target=self.read, daemon=True).start()
        if not self.answer(120):
            self.close()
            raise RuntimeError("Не успях да пусна гласа.")

    def read(self):
        for line in self.p.stdout:
            if line.startswith("{"):
                self.q.put(json.loads(line))
        self.q.put(None)

    def answer(self, timeout):
        try:
            return self.q.get(timeout=timeout)
        except queue.Empty:
            return None

    def ask(self, a, timeout=120):
        try:
            self.p.stdin.write(json.dumps(a) + "\n")
            self.p.stdin.flush()
        except OSError:
            return None
        r = self.answer(timeout)
        if r is None:
            self.close()  # a late answer must not be taken for the next one
        return r

    def alive(self):
        return self.p.poll() is None

    def close(self):
        if self.alive():
            self.p.kill()
            self.p.wait(10)


RUN = {}


def voices():
    if VOICES["list"] is None:
        try:
            r = subprocess.run(PS + ["-List"], capture_output=True, text=True, encoding="utf-8", stdin=subprocess.DEVNULL, creationflags=NOWIN, timeout=30)
            VOICES["list"] = sorted({x.strip()[:2] for x in r.stdout.split() if re.match(r"[a-z]{2}-", x.strip())})
        except (OSError, subprocess.TimeoutExpired):
            VOICES["list"] = []
    return VOICES["list"]


def view():
    return {**NOW, "small": bool(ear()), "ready": bool(ear() or own()), "mb": round(sum(g[2] for g in GET) / 1e6), "voices": voices(),
            "light": bool(brain.light()), "noira": bool(noira()), "noira_mb": max(1, round(sum(g[2] for g in noira_get()) / 1e6)), "noira_why": noira_home()[1]}


def bring(url, to, size, sha, base):
    """One file, checked. A broken download goes on where it stopped."""
    part = to + ".part"
    os.makedirs(os.path.dirname(to), exist_ok=True)
    for n in range(6):
        have = os.path.getsize(part) if os.path.isfile(part) else 0
        if have > size:
            os.remove(part)
            have = 0
        try:
            if have < size:
                h = {"User-Agent": "NoiraDEVIL-Studio", **({"Range": f"bytes={have}-"} if have else {})}
                with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=60) as r, open(part, "ab" if have and r.status == 206 else "wb") as f:
                    while (b := r.read(1 << 20)) and f.tell() <= size:
                        f.write(b)
                        NOW["done"] = base + f.tell()
            if os.path.getsize(part) >= size:
                break
        except (urllib.error.URLError, http.client.HTTPException, ConnectionError, TimeoutError):
            pass
        time.sleep(1 + 2 * n)
    else:
        raise RuntimeError("Интернетът прекъсна. Натисни пак и ще продължи оттам, докъдето е стигнало.")
    h = hashlib.sha256()
    with open(part, "rb") as f:
        while b := f.read(1 << 22):
            h.update(b)
    if h.hexdigest() != sha:
        os.remove(part)
        raise RuntimeError("Файлът не се свали правилно. Натисни пак.")
    os.replace(part, to)


def get(what="ear"):
    want, home, keep_only = (noira_get(), NOIRA, ("omnivoice/",)) if what == "noira" else (GET, DIR, ("sherpa_onnx/", "sherpa_onnx_core/"))
    with LOCK:
        if NOW["on"]:
            return
        NOW.update(on=what, of=what, done=0, all=sum(g[2] for g in want), error="")

    def run():
        try:
            if what == "noira" and noira_home()[1]:
                raise RuntimeError(noira_home()[1])
            os.makedirs(home, exist_ok=True)
            if shutil.disk_usage(home).free < 3e9 + sum(g[2] for g in want):
                raise RuntimeError("Няма достатъчно място на диска.")
            base = 0
            for url, name, size, sha in want:
                to = os.path.join(home, *name.split("/"))
                if name.endswith(".whl") or not os.path.isfile(to):
                    bring(url, to, size, sha, base)
                base += size
                NOW["done"] = base
                if name.endswith(".whl"):
                    with zipfile.ZipFile(to) as z:
                        for n in z.namelist():
                            if n.startswith(keep_only) and ".." not in n and ":" not in n and not n.endswith("/"):
                                z.extract(n, os.path.join(home, "lib"))
                    os.remove(to)
        except Exception as e:
            NOW["error"] = str(e)[:200]
        NOW["on"] = ""
    threading.Thread(target=run, daemon=True).start()


def listener():
    with LOCK:
        h = RUN.get("ear")
        if not h or not h.alive():
            e = ear()
            if not e and not own():
                raise ValueError("Първо добави разпознаването на глас: Настройки, Глас.")
            h = RUN["ear"] = Helper([sys.executable.replace("pythonw.exe", "python.exe"), "-I", "-X", "utf8", os.path.join(HERE, "lib", "ear.py"), *e] if e else [own(), "-X", "utf8", os.path.join(HERE, "lib", "hear.py")])
            h.fast = bool(e)
        return h


def with_noira():
    return ext.settings()["voice_who"] == "noira" and bool(noira())


def room():
    """Megabytes of the video card that the chat model leaves free for Noira's voice. She needs some more while she speaks: without it both stop for seconds when they work at the same time."""
    if not with_noira() or not (ext.settings()["voice_icon"] or time.time() - LAST["talk"] < 900):
        return 400
    here = RUN.get("noira") and RUN["noira"].alive()
    if brain.state.get("path") == brain.light() and not brain.state.get("open"):  # the lighter copy leaves just enough for her
        return 350 if here else 2200
    return 1400 if here else 3400


def speaker():
    """Noira's voice, when there is room on the video card."""
    with SAY:
        h = RUN.get("noira")
        if h and h.alive():
            return h
        if not with_noira() or brain.state["rendering"] or time.time() < RUN.get("later", 0):
            return None
        p, lib, m = noira()
        try:
            h = RUN["noira"] = Helper([p, "-X", "utf8", os.path.join(HERE, "lib", "noira.py"), lib, m, SAMPLE])
        except RuntimeError:
            RUN["later"] = time.time() + 60
            return None
        return h


def leave_card():
    """Before a render: the video card is for the clip."""
    h = RUN.pop("noira", None)
    if h:
        h.close()


brain.state["before_render"] = leave_card
brain.state["room"] = room
brain.state["talking"] = lambda: ext.settings()["voice_fast"] and with_noira() and (ext.settings()["voice_icon"] or time.time() - LAST["talk"] < 900)


def keep():
    if RUN.get("keeping"):
        return
    RUN["keeping"] = True

    def run():
        try:
            load_all()
        except Exception as e:
            print("voice:", e, file=sys.stderr, flush=True)
        RUN["keeping"] = False
    threading.Thread(target=run, daemon=True).start()


def load_all():
    """While the sign is on the screen or somebody is talking, the chat model and the voice stay loaded, so that an answer comes at once."""
    if not (ext.settings()["voice_icon"] or time.time() - LAST["talk"] < 900) or brain.card_taken() or brain.state["rendering"]:
        return
    brain.start_model(mine=0)  # also changes to the lighter copy when a conversation begins
    if brain.state["ready"]:
        reads = threading.Thread(target=brain.state["prewarm"], daemon=True) if brain.state.get("prewarm") else None
        if reads:
            reads.start()  # the model reads its instructions while her voice is loading
        speaker()
        if reads:
            reads.join()
    if ear():
        listener()


def warm():
    """Called when the microphone opens: everything loads while the user is still speaking."""
    LAST["talk"] = time.time()

    def run():
        try:
            listener()
            keep()
        except Exception as e:
            print("voice:", e, file=sys.stderr, flush=True)
    threading.Thread(target=run, daemon=True).start()


def tidy(t):
    t = re.sub(r"<\|[^|>]*\|>|\[[^\]]*\]|\([^)]*(?:music|музика|applause|аплодисменти)[^)]*\)", " ", t, flags=re.I)
    return re.sub(r"\s+", " ", t).strip()


def home(menu):
    """The language somebody here most likely speaks: the menu may be in English while the user speaks Bulgarian."""
    if menu in ("bg", "ru"):
        return menu
    if LAST.get("lang"):
        return LAST["lang"]
    b = ctypes.create_unicode_buffer(85)
    ctypes.windll.kernel32.GetUserDefaultLocaleName(b, 85)
    return next((x for x in ("bg", "ru") if b.value[:2] == x or x in voices()), menu)


def hear(raw):
    """raw: 16 kHz, mono, float32."""
    if not 16000 * 4 * 0.3 < len(raw) <= 16000 * 4 * 120:
        raise ValueError("Не чух нищо. Опитай пак.")
    s = ext.settings()
    LAST["talk"] = time.time()
    with LOCK, tempfile.TemporaryDirectory() as d:
        with open(os.path.join(d, "a.f32"), "wb") as h:
            h.write(raw)
        r = listener().ask({"file": os.path.join(d, "a.f32"), "lang": s["voice_lang"], "home": home(s["lang"])})
        if not r or r.get("error"):
            raise RuntimeError("Не успях да разпозная гласа.")
    text = re.sub(r"\b(отвори|открой|пусни|включи),? (?:U\b|Юту\w*)", r"\1 YouTube", tidy(r["text"]), flags=re.I)  # the name is often heard only in part
    text = re.sub(r"\b(?:П[оу]с[ъе]?ни|Тъси|Пуси|Пусти)\s?ми\b", "Пусни ми", text, flags=re.I)
    text = re.sub(r"^\W*(?:то\s+)?(?:от\s)?твори\s?м[ие]\b", "Отвори ми", text, flags=re.I)
    if not re.search(r"\w", text):
        raise ValueError("Не чух нищо. Опитай пак.")
    lang = r["lang"] or language(text)
    if lang in ("bg", "ru"):
        LAST["lang"] = lang
    return {"text": text, "lang": lang}


PS = [os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "System32", "WindowsPowerShell", "v1.0", "powershell.exe"), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", os.path.join(HERE, "lib", "say.ps1")]


def plain(t):
    """An answer without the signs that nobody reads aloud."""
    t = re.sub(r"```.*?(?:```|$)", " ", t, flags=re.S)
    t = re.sub(r"https?://\S+|[\w-]+\.(?:mp4|png|jpg|wav|json)\b", " ", t)
    t = re.sub(r"^\s*(?:[-*•]|#+|\d+[.)])\s*", "", t, flags=re.M)
    t = re.sub(r"[*`_#|>]|[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200D]", "", t)
    t = re.sub(r"\s*\n\s*", "\n", t.strip())
    t = re.sub(r"(?<![.!?:;,…])\n", ". ", t)
    t = re.sub(r"\s+", " ", t).strip()
    if len(t) > 900:
        t = t[:900].rsplit(". ", 1)[0] + "."
    return t


WORDS = {"bg": "какво какъв каква кой коя кое къде кога защо да се ще съм си ли ми ме те го ти аз искам направи отвори кажи може можеш няма има това този тази и на от със за как една един добре здравей ехо снимка клип",
         "ru": "что какой какая кто где когда почему это этот мне меня тебя я ты вы мы хочу сделай открой скажи можешь нет есть и на от с для как одна один хорошо привет здравствуй картинку клип не",
         "uk": "що який яка хто де коли чому це цей мені мене тебе я ти ви ми хочу зроби відкрий скажи можеш немає є і на від для як одна один добре привіт"}


LATIN = {k: set(v.split()) for k, v in {
    "en": "the a an and or but not is are am was be do does did can could will would you i me my we us it this that what who where when why how in on at to of for with from no yes hello hi",
    "de": "der die das und oder aber nicht ist sind bin war ein eine ich du mir mich mein wir uns es dies was wer wo wann warum wie im auf zu von für mit aus nein ja hallo kannst bitte sehr auch noch heute",
    "fr": "le la les et ou mais pas est sont suis un une je tu me moi mon nous il elle ce cette que qui où quand pourquoi comment dans sur de des du pour avec non oui bonjour salut très aussi peux",
    "es": "el los las y o pero no es son soy un una yo tú me mi nosotros esto esta que quién dónde cuándo por qué cómo en de del para con sí hola muy también puedes hoy",
    "it": "il lo gli e o ma non è sono un una io tu mi mio noi questo questa che chi dove quando perché come in di del per con sì ciao molto anche puoi oggi sei",
    "pt": "o os as e ou mas não é são sou um uma eu você me meu nós isto esta que quem onde quando porque como em de do da para com sim olá muito também pode hoje",
    "pl": "i lub ale nie jest są jestem ja ty mi mnie mój my to ten ta co kto gdzie kiedy dlaczego jak w na do z dla tak cześć bardzo też możesz dzisiaj się",
    "ro": "și sau dar nu este sunt un o eu tu mă mi meu noi asta acest ce cine unde când de cum în pe la cu pentru da bună salut foarte poți azi",
    "cs": "a nebo ale ne je jsou jsem já ty mi mě můj my to ten ta co kdo kde kdy proč jak v na do z pro ano ahoj velmi také můžeš dnes se",
    "nl": "de het en of maar niet is zijn ben een ik jij je me mijn wij ons dit dat wat wie waar wanneer waarom hoe in op te van voor met nee ja hallo heel ook kun vandaag",
    "hr": "i ili ali ne je su sam ja ti mi me moj mi to taj ta što tko gdje kada zašto kako u na do iz za da bok vrlo također možeš danas se",
    "sv": "och eller men inte är jag du mig min vi det den vad vem var när varför hur i på till av för med nej ja hej mycket också kan idag",
    "tr": "ve veya ama değil bir ben sen bana benim biz bu şu ne kim nerede zaman neden nasıl için ile hayır evet merhaba çok da misin bugün var yok"}.items()}
SIGNS = {"de": "äß", "fr": "çêèœù", "es": "ñ¿¡", "pt": "ãõ", "pl": "łąęśżź", "ro": "ășț", "cs": "řěů", "tr": "ğış", "sv": "å", "hr": "đ"}


def language(t, hint=""):
    if len(re.findall(r"[α-ωά-ώ]", t, re.I)) * 2 > len(re.findall(r"\w", t)):
        return "el"
    if len(re.findall(r"[а-яёіїєґ]", t, re.I)) * 3 <= len(re.findall(r"[^\W\d_]", t)):
        w = re.findall(r"[^\W\d_]+", t.lower())
        n = {k: sum(x in v for x in w) for k, v in LATIN.items()}
        for k, v in SIGNS.items():
            n[k] += 2 * len(re.findall(f"[{v}]", t.lower()))
        if hint in n:
            n[hint] += 1.5  # the language of the conversation so far
        best = max(n, key=n.get)
        return best if n[best] else hint if hint and hint not in ("bg", "ru", "uk", "el") else "en"
    w = re.findall(r"[а-яёіїєґ]+", t.lower())
    n = {k: sum(x in set(v.split()) for x in w) for k, v in WORDS.items()}
    n["uk"] += 3 * len(re.findall(r"[іїєґ]", t, re.I))
    n["ru"] += 2 * len(re.findall(r"[ыэё]", t, re.I))
    n["bg"] += 2 * len(re.findall(r"ъ", t, re.I)) + (ext.settings()["lang"] == "bg")
    n[hint if hint in n else "bg"] += 1
    return max(n, key=n.get)


class Speech:
    """What the agent says in one turn, cut into sentences while it is still writing, so that the voice starts with the first one and leaves nothing out."""
    def __init__(self):
        self.parts, self.buf, self.over, self.new = [], "", False, threading.Condition()
        self.ends, self.all = [], 0  # after how many written signs each sentence ends: the window shows the words together with the voice

    def add(self, text):
        with self.new:
            self.all += len(text)
            self.buf = re.sub(r"([.!?…])(?=[А-ЯA-Z][а-яa-z])", r"\1 ", re.sub(r"```.*?```", "\n", self.buf + text, flags=re.S))
            while self.buf.count("```") % 2 == 0:
                m = re.compile(r"[.!?…:;][\"»”')*]*\s|\n").search(self.buf, 12 if self.parts else 4)  # "Здрасти!" is said at once, the rest while it is heard
                m = m or (re.compile(r",\s").search(self.buf, 220 if self.parts else 45) if len(self.buf) > 50 else None)
                if not m:
                    break
                t, self.buf = self.buf[:m.end()], self.buf[m.end():]
                self.put(t)

    def put(self, t):
        if re.search(r"\w", plain(t)) and not (len(t.strip()) > 12 and t.strip() in [x.strip() for x in self.parts]):  # the same sentence twice is a slip of the model
            self.parts.append(t)
            self.ends.append(self.all - len(self.buf))
            self.new.notify_all()

    def flush(self):
        """One message is finished: the rest of it is a sentence too."""
        with self.new:
            t, self.buf = self.buf, ""
            self.put(t)

    def end(self):
        self.flush()
        with self.new:
            self.over = True
            self.new.notify_all()

    def get(self, n, wait=20):
        """Sentence number n, "" when it is not there yet, None when nothing more comes."""
        with self.new:
            self.new.wait_for(lambda: self.over or len(self.parts) > n, wait)
            return self.parts[n] if len(self.parts) > n else None if self.over else ""


STEPS, SPEED = 24, 1.0  # with 8 steps she is 0.4 s quicker, but swallows sounds


def say(text, hint="", steps=0, speed=0):
    text = plain(text)
    if not re.search(r"\w", text):
        raise ValueError("Няма какво да прочета.")
    lang = language(text, hint)
    LAST["talk"] = time.time()
    if with_noira() and not brain.state["rendering"]:
        end = time.time() + 60  # she needs a while after a start or a clip. One voice a little later is better than two different voices in one talk
        while not (RUN.get("noira") and RUN["noira"].alive()) and time.time() < end and time.time() >= RUN.get("later", 0) and not brain.state["rendering"]:
            keep()
            time.sleep(0.3)
    with SAY if RUN.get("noira") else threading.Lock():
        h = RUN.get("noira")
        if h and h.alive():
            with tempfile.TemporaryDirectory() as d:
                o = os.path.join(d, "a.wav")
                r = h.ask({"text": text, "lang": lang, "out": o, "steps": steps or STEPS, "speed": speed or SPEED}, 60)
                if r and r.get("ok"):
                    with open(o, "rb") as f:
                        return f.read()
    if lang not in voices():
        VOICES["list"] = None  # perhaps added in Windows a moment ago
        if lang not in voices():
            raise ValueError("Windows няма глас за този език. Добави го от Настройки на Windows, Време и език, Говор.")
    with tempfile.TemporaryDirectory() as d:
        i, o = os.path.join(d, "a.txt"), os.path.join(d, "a.wav")
        with open(i, "w", encoding="utf-8") as f:
            f.write(text)
        subprocess.run(PS + ["-Text", i, "-Out", o, "-Lang", lang], capture_output=True, stdin=subprocess.DEVNULL, creationflags=NOWIN, timeout=60)
        if not os.path.isfile(o):
            raise RuntimeError("Гласът на Windows не отговори.")
        with open(o, "rb") as f:
            return f.read()
