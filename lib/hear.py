"""Runs in ComfyUI's Python: writes down what the user says. Stays open and answers one line of JSON for every line of JSON {"file": raw 16 kHz mono float32, "lang": "" or a code, "home": language of the program}."""
import json, os, sys, warnings
warnings.filterwarnings("ignore")
import numpy as np
try:
    import torch, whisper
except ImportError:
    sys.exit(3)
d = os.path.join(os.getenv("XDG_CACHE_HOME", os.path.join(os.path.expanduser("~"), ".cache")), "whisper")
have = [n for n in ("medium", "large-v3") if os.path.isfile(os.path.join(d, n + ".pt"))]
if not have:  # nothing is downloaded behind the user's back
    sys.exit(3)
name, device = have[0], "cpu"  # the video card belongs to the chat model and the clips
torch.set_num_threads(max(4, (os.cpu_count() or 8) // 2))
m = whisper.load_model(name, device=device)
print(json.dumps({"ready": name, "device": device}), flush=True)
NEAR = {"bg": ("mk", "sr", "uk", "ru", "sl", "hr", "bs", "be")}  # a short Bulgarian sentence is easily taken for one of these
for line in sys.stdin:
    try:
        a = json.loads(line)
        y = np.fromfile(a["file"], dtype=np.float32)
        lang = a.get("lang") or None
        if not lang:
            mel = whisper.log_mel_spectrogram(whisper.pad_or_trim(y), m.dims.n_mels).to(m.device)
            p = m.detect_language(mel)[1]
            lang = max(p, key=p.get)
            home = a.get("home")
            if lang in NEAR.get(home, ()) and p[home] > 0.08:
                lang = home
        r = m.transcribe(y, language=lang, fp16=False, condition_on_previous_text=False)
        out = {"text": " ".join(s["text"].strip() for s in r["segments"] if s.get("no_speech_prob", 0) < 0.7), "lang": lang}
    except Exception as e:
        out = {"error": str(e)[:200]}
    print(json.dumps(out), flush=True)
