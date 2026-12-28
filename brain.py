"""Runs the local chat model only while it is needed and hands the video card to ComfyUI when a job waits.
Atomic Chat talks to http://127.0.0.1:8190/v1 as to any OpenAI-compatible provider."""
import ctypes, http.client, json, os, re, subprocess, sys, threading, time, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(os.environ.get("APPDATA", ""), "Atomic Chat", "data")
NAME = "noira-agent"
PORT, INNER = int(os.environ.get("STUDIO_BRAIN_PORT", "8190")), int(os.environ.get("STUDIO_BRAIN_PORT", "8190")) + 1
COMFY = "http://127.0.0.1:" + os.environ.get("STUDIO_COMFY_PORT", "8188")
QUIET = 12  # seconds without a request before the card may be taken from the model
LOCK = threading.RLock()
state = {"proc": None, "active": 0, "last": 0.0, "rendering": False, "ready": False}


CONFIG = {"model": "", "gpu_layers": -1, "context": 16384, "thinking": 1024, "temperature": 0.7}


def _job():
    """A Windows job object: everything tied to it closes together with this program, even after a crash."""
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateJobObjectW.restype = ctypes.c_void_p
    k.SetInformationJobObject.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
    k.AssignProcessToJobObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    h, info = k.CreateJobObjectW(None, None), (ctypes.c_byte * 144)()
    ctypes.c_uint32.from_buffer(info, 16).value = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    k.SetInformationJobObject(h, 9, info, 144)
    return k, h


KERNEL, JOB = _job()


def tie(proc):
    KERNEL.AssignProcessToJobObject(JOB, int(proc._handle))


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def comfy_busy():
    try:
        with urllib.request.urlopen(COMFY + "/queue", timeout=4) as r:
            q = json.loads(r.read())
        return bool(q["queue_running"] or q["queue_pending"])
    except (OSError, ValueError):
        return False


def comfy_alive():
    try:
        urllib.request.urlopen(COMFY + "/queue", timeout=3).read()
        return True
    except OSError:
        return False


def running():
    p = state["proc"]
    return p is not None and p.poll() is None


def foreign_model():
    """Another chat model on the card: a llama-server that is neither ours nor Ollama's (that one works on the processor)."""
    mine = state["proc"].pid if running() else 0
    eyes = state.get("eyes") or 0
    ps = ("Get-CimInstance Win32_Process -Filter \"Name='llama-server.exe'\" | Where-Object { $_.ProcessId -ne %d -and $_.ProcessId -ne %d -and "
          "$_.ExecutablePath -notlike '*\\Ollama\\*' } | Measure-Object | ForEach-Object Count" % (mine, eyes))
    r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, stdin=subprocess.DEVNULL, creationflags=0x08000000)
    return r.stdout.strip() not in ("", "0")


def stop_model():
    with LOCK:
        if running():
            state["proc"].terminate()
            try:
                state["proc"].wait(15)
            except subprocess.TimeoutExpired:
                state["proc"].kill()
        state["proc"] = None
        state["ready"] = False


def take_card():
    """Called before a render. True when the card is free for ComfyUI."""
    with LOCK:
        if running():
            if state["active"] or time.time() - state["last"] < QUIET:
                return False
            stop_model()
            time.sleep(2)
        state["rendering"] = True
        if state.get("before_render"):
            state["before_render"]()
    if foreign_model():
        state["rendering"] = False
        return False
    return True


def faster(exe):
    """More of the model on the card. An older engine that does not know an option starts without it. (--spec-type ngram-map-k is left out: the engine hung in the middle of an answer right after its cleanup.)"""
    try:
        can = subprocess.run([exe, "--help"], stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20, creationflags=0x08000000).stdout
    except (OSError, subprocess.SubprocessError):
        can = ""
    n = CONFIG["gpu_layers"]
    return ((["--fit", "off", "-ngl", str(n)] if n >= 0 else ["--fit-target", str(state["room"]() if state.get("room") else 400)] if "--fit-target" in can else [])
            )


EYES = "mmproj-Muse-Glimmer-1.5-30B-Q4_K_M.gguf"


def eyes_file():
    """The part that lets the chat model see pictures. It fits only its own model family."""
    m = CONFIG["model"]
    if "muse-glimmer-1.5-30b" not in m.lower():
        return ""
    return next((p for p in (os.path.join(HERE, "models", EYES), os.path.join(os.path.dirname(m), EYES)) if os.path.isfile(p)), "")


# 576: exactly the shape of a 16:9 screen. Three times faster than the full size, and the model points as exactly; 560 already missed by a finger.
def sees():
    return bool(eyes_file()) and state.get("blind") != CONFIG["model"]


def light():
    """A lighter copy of the same model. It fits on the card together with the voice, so a spoken answer comes several times sooner. Made on this computer, it is optional."""
    m = CONFIG["model"]
    name = os.path.basename(os.path.dirname(m)) if os.path.basename(m).lower() == "model.gguf" else os.path.splitext(os.path.basename(m))[0]
    p = os.path.join(HERE, "models", re.sub(r"Q\d\w*$", "Q3_K_M", name) + ".gguf")
    return p if m and p != m and os.path.isfile(p) else ""


def start_model(eyes=False, mine=1):
    """eyes: a picture must be seen. The eyes take room on the card, so they are loaded only then, and closed again when nobody has needed them for two minutes."""
    with LOCK:
        talk = bool(light() and state.get("talking") and state["talking"]())
        eyes = eyes and sees()
        if eyes:
            state["looked"] = time.time()
        if running():
            alone = state["active"] <= mine  # nobody else is getting an answer now
            if eyes and not state.get("open") and alone:
                stop_model()
            elif alone and not eyes and (state.get("path") != (light() if talk else CONFIG["model"]) or state.get("talking") and state.get("open") and time.time() - state.get("looked", 0) > 120):
                stop_model()
            else:
                if not state["ready"]:
                    loaded()
                return
        model = light() if talk else CONFIG["model"]
        state.update(path=model, open=eyes)
        try:
            urllib.request.urlopen(urllib.request.Request(COMFY + "/free", data=b'{"unload_models": true, "free_memory": true}',
                                                          headers={"Content-Type": "application/json"}), timeout=5).read()
            time.sleep(3)
        except OSError:
            pass
        import engine
        exe = engine.llama()
        if not exe or not os.path.isfile(CONFIG["model"]):
            raise RuntimeError("Чат моделът не е инсталиран. Отвори Настройки, Инсталиране.")
        out = open(os.path.join(HERE, "model.log"), "w")
        state["proc"] = subprocess.Popen([exe, "--no-webui", "--jinja", "-m", model, "--host", "127.0.0.1", "--port", str(INNER),
                                          *faster(exe), *(["--mmproj", eyes_file(), "--image-max-tokens", "576"] if eyes else []),
                                          "-c", str(CONFIG["context"]), "-np", "1", "--reasoning-budget", str(CONFIG["thinking"])],
                                         stdin=subprocess.DEVNULL, stdout=out, stderr=out, creationflags=0x08000000)
        tie(state["proc"])
    if not loaded():
        if eyes and not running():  # perhaps another build of the model: go on without the eyes
            state["blind"] = CONFIG["model"]
            return start_model()
        raise RuntimeError("the model stopped while loading, see model.log")


def loaded():
    """Waits until the model answers. Everybody who asks while it is loading waits here too."""
    for _ in range(360):
        if not running():
            return False
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{INNER}/health", timeout=2) as r:
                if r.status == 200:
                    state["ready"] = True
                    return True
        except OSError:
            pass
        time.sleep(0.5)
    return False


def card_taken():
    return not running() and (state["rendering"] or comfy_busy())


def glance(picture, question):
    """One short look at a picture, outside of the conversation."""
    with LOCK:
        if card_taken() or not sees():
            raise RuntimeError("The model cannot see right now.")
        state["active"] += 1
    try:
        start_model(True)
        body = json.dumps({"model": NAME, "max_tokens": 40, "temperature": 0, "thinking_budget_tokens": 0, "reasoning_budget_tokens": 0, "messages": [{"role": "user", "content": [
            {"type": "image_url", "image_url": {"url": "data:image/png;base64," + picture}}, {"type": "text", "text": question}]}]}).encode()
        with urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{INNER}/v1/chat/completions", body, {"Content-Type": "application/json"}), timeout=120) as r:
            return json.loads(r.read())["choices"][0]["message"]["content"] or ""
    finally:
        with LOCK:
            state["active"] -= 1
            state["last"] = time.time()


def read_ahead(messages, tools):
    """Lets the model read the long instructions before the first question, so that the first answer is not late."""
    with LOCK:
        if not running() or not state["ready"] or state["active"] or state["rendering"]:
            return False
        state["active"] += 1
    try:
        body = json.dumps({"model": NAME, "messages": messages, "tools": tools, "max_tokens": 1}).encode()
        urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{INNER}/v1/chat/completions", body, {"Content-Type": "application/json"}), timeout=120).read()
        return True
    finally:
        with LOCK:
            state["active"] -= 1


POLL = (10, 5)  # after so many quiet seconds the engine is looked at, and then every so many
STUCK = (150, 45)  # seconds without any progress of the engine: before the first word (it reads), and after it


class Stuck(RuntimeError):
    pass


def progress():
    """What the engine has done so far. It changes with every word, also while a long tool call is written and nothing is streamed."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{INNER}/slots", timeout=4) as r:
            return r.read()
    except (OSError, http.client.HTTPException):
        return None


def guard(w, proc, sock, cancelled):
    """Runs beside one answer. Ends the reading when the user says stop, and ends the engine when it hangs."""
    last, moved = None, time.time()
    while not w["over"]:
        time.sleep(0.5)
        if w["heard"] > moved:
            moved = w["heard"]
        quiet = time.time() - moved
        stop = cancelled()
        if stop:
            try:
                sock.shutdown(2)
            except OSError:
                pass
        if quiet > POLL[0] and time.time() - w["asked"] > POLL[1]:
            w["asked"], now = time.time(), progress()
            if now is not None and now != last:
                last, moved = now, time.time()
            elif quiet > (POLL[0] + 2 * POLL[1] if stop else STUCK[w["words"]]):
                w["stuck"] = True
                print("the model hung and is started again", flush=True)
                proc.kill()
                return


def generate(messages, tools, on_delta, cancelled, waiting, quick=False):
    """One answer of the model. When the engine hangs, it is started again and asked once more."""
    try:
        return answer(messages, tools, on_delta, cancelled, waiting, quick)
    except Stuck:
        on_delta("again", "")
    return answer(messages, tools, on_delta, cancelled, waiting, quick)


def answer(messages, tools, on_delta, cancelled, waiting, quick):
    """Streams through on_delta(kind, text) and returns the finished message."""
    while True:
        with LOCK:
            if not card_taken():
                state["active"] += 1
                break
        if cancelled():
            return None
        waiting()
        time.sleep(1.5)
    c, w = None, {"over": False, "stuck": False, "words": False, "heard": time.time(), "asked": 0}
    try:
        start_model(any(isinstance(m.get("content"), list) for m in messages))
        body = json.dumps({"model": NAME, "messages": messages, "tools": tools, "stream": True, "max_tokens": 3000, "temperature": 0.2 if any(str(m.get("tool_calls") or "").find("computer__") >= 0 for m in messages[-4:]) else CONFIG["temperature"],  # a click is no place for fantasy
                          
                           **({"thinking_budget_tokens": 0, "reasoning_budget_tokens": 0} if quick else {})}).encode()  # quick: somebody waits for a spoken answer
        c = http.client.HTTPConnection("127.0.0.1", INNER, timeout=600)
        c.request("POST", "/v1/chat/completions", body, {"Content-Type": "application/json"})
        w["heard"] = time.time()
        threading.Thread(target=guard, args=(w, state["proc"], c.sock, cancelled), daemon=True).start()
        r = c.getresponse()
        if r.status != 200:
            raise RuntimeError(r.read().decode(errors="replace")[:300])
        text, calls = "", {}
        for line in r:
            if cancelled():
                break
            line = line.decode("utf-8", "replace").strip()
            if not line.startswith("data: {"):
                continue
            d = (json.loads(line[6:]).get("choices") or [{}])[0].get("delta") or {}
            w["heard"], w["words"] = time.time(), w["words"] or any(d.get(k) for k in ("content", "reasoning_content", "tool_calls"))
            if d.get("reasoning_content"):
                on_delta("think", d["reasoning_content"])
            if d.get("content"):
                text += d["content"]
                on_delta("text", d["content"])
            for t in d.get("tool_calls") or []:
                x = calls.setdefault(t.get("index", 0), {"id": "", "type": "function", "function": {"name": "", "arguments": ""}})
                x["id"] = t.get("id") or x["id"]
                f = t.get("function") or {}
                x["function"]["name"] += f.get("name") or ""
                x["function"]["arguments"] += f.get("arguments") or ""
                on_delta("tool", x["function"]["name"])
        if w["stuck"] and not cancelled():
            raise Stuck("Моделът спря да отговаря два пъти. Опитай пак.")
        text = re.sub(r"^(.{20,}?)\s*\1\s*$", r"\1", text, flags=re.S)  # rarely the whole answer is written twice
        m = {"role": "assistant", "content": text}
        if calls and not cancelled():
            m["tool_calls"] = [calls[k] for k in sorted(calls)]
            for i, x in enumerate(m["tool_calls"]):
                x["id"] = x["id"] or f"call_{int(time.time())}_{i}"
        return m
    except (OSError, http.client.HTTPException, ValueError) as e:
        if w["stuck"] and not cancelled():
            raise Stuck("Моделът спря да отговаря два пъти. Опитай пак.") from e
        if cancelled():
            return None
        raise
    finally:
        w["over"] = True
        if c:
            c.close()
        with LOCK:
            state["active"] -= 1
            state["last"] = time.time()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def allowed(self):
        # only programs on this computer, never a web page open in a browser
        host = (self.headers.get("Host") or "").split(":")[0]
        origin = self.headers.get("Origin") or ""
        return host in ("127.0.0.1", "localhost") and (not origin or "://localhost" in origin or "://127.0.0.1" in origin or origin.startswith("tauri://") or "://tauri.localhost" in origin)

    def reply(self, obj, code=200):
        data = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if not self.allowed():
            return self.reply({"error": "not allowed"}, 403)
        if self.path.rstrip("/").endswith("/models"):
            return self.reply({"object": "list", "data": [{"id": NAME, "object": "model", "created": 0, "owned_by": "local"}]})
        self.reply({"status": "ok"})

    def say(self, text, stream):
        base = {"id": "noira", "created": int(time.time()), "model": NAME}
        if not stream:
            return self.reply({**base, "object": "chat.completion", "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": text}}]})
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Connection", "close")
        self.end_headers()
        for delta, end in (({"role": "assistant", "content": text}, None), ({}, "stop")):
            self.wfile.write(("data: " + json.dumps({**base, "object": "chat.completion.chunk", "choices": [{"index": 0, "delta": delta, "finish_reason": end}]}, ensure_ascii=False) + "\n\n").encode())
        self.wfile.write(b"data: [DONE]\n\n")
        self.close_connection = True

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        if not self.allowed():
            return self.reply({"error": "not allowed"}, 403)
        try:
            req = json.loads(body)
        except ValueError:
            return self.reply({"error": "bad json"}, 400)
        if not self.path.endswith("/chat/completions"):
            return self.reply({"error": "not supported"}, 404)
        stream = bool(req.get("stream"))
        if not running() and (state["rendering"] or comfy_busy()):
            return self.say("🎬 В момента ComfyUI прави задачите и видеокартата е заета. Пиши ми пак след малко и ще продължа.", stream)
        with LOCK:
            state["active"] += 1
        try:
            start_model()
            c = http.client.HTTPConnection("127.0.0.1", INNER, timeout=900)
            c.request("POST", "/v1/chat/completions", body, {"Content-Type": "application/json"})
            r = c.getresponse()
            self.send_response(r.status)
            self.send_header("Content-Type", r.getheader("Content-Type") or "application/json")
            self.send_header("Connection", "close")
            self.end_headers()
            while chunk := r.read1(65536):
                self.wfile.write(chunk)
                self.wfile.flush()
            self.close_connection = True
        except (ConnectionError, TimeoutError) as e:
            log("client or model closed:", e)
            self.close_connection = True
        except RuntimeError as e:
            self.say(f"Моделът не можа да се зареди: {e}", stream)
        finally:
            with LOCK:
                state["active"] -= 1
                state["last"] = time.time()


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False


def serve():
    """True when this copy of the program owns the port, so only one copy ever runs jobs."""
    try:
        s = Server(("127.0.0.1", PORT), Handler)
    except OSError:
        return False
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return True
