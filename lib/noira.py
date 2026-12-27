"""Runs in ComfyUI's Python: speaks with the voice of Noira (OmniVoice). noira.py folder_of_the_package folder_of_the_model noira_voice.pt. One line of JSON {"text", "lang", "out"} in, one line out. Exit code 5: the video card has no room."""
import json, os, sys, tempfile, warnings
warnings.filterwarnings("ignore")
os.environ["HF_HUB_OFFLINE"] = "1"
if sys.argv[1]:
    sys.path.insert(0, sys.argv[1])
import torch
if not torch.cuda.is_available() or torch.cuda.mem_get_info()[0] < 2.1e9:
    sys.exit(5)
import importlib.machinery, types, wave
import numpy as np


def without(name, **have):
    """The package asks for these only to read sound files and to cut silence, which is not needed here. A plain ComfyUI does not have them."""
    x = types.ModuleType(name)
    x.__dict__.update(have, __spec__=importlib.machinery.ModuleSpec(name, None))
    sys.modules[name] = x


none = lambda *a, **k: None
try:
    import torchaudio
except Exception:
    without("torchaudio", __version__="2.4.0")  # transformers only asks whether it is there
import transformers  # looks around for packages, so it comes before the other empty ones
without("soundfile", read=none, write=none)
without("pydub", AudioSegment=type("AudioSegment", (), {}), __path__=[])
without("pydub.silence", detect_leading_silence=none, detect_nonsilent=none, split_on_silence=none)
from omnivoice import OmniVoice
from omnivoice.models.omnivoice import VoiceClonePrompt
from omnivoice.models import omnivoice as inside
tokenizer = inside.HiggsAudioV2TokenizerModel.from_pretrained
inside.HiggsAudioV2TokenizerModel.from_pretrained = lambda where, **k: tokenizer(where)  # a device_map would need accelerate; it is moved to the card below
m = OmniVoice.from_pretrained(sys.argv[2], dtype=torch.float16)
t = m.audio_tokenizer
for n in ("acoustic_encoder", "encoder_semantic", "semantic_model"):  # only needed to copy a new voice; hers is stored
    if hasattr(t, n):
        delattr(t, n)
m.audio_tokenizer = None
m.to("cuda")
m.audio_tokenizer = t.to("cuda")
p = VoiceClonePrompt.load(sys.argv[3])


def speak(text, lang, out, steps=24, speed=1.0):
    a = m.generate(text=text, voice_clone_prompt=p, language=lang, num_step=steps, speed=speed, postprocess_output=False)[0]
    a = a.squeeze().float().cpu().numpy() if hasattr(a, "cpu") else a.squeeze()
    loud = np.flatnonzero(np.abs(a) > 0.01)
    if len(loud):
        a = a[max(0, loud[0] - m.sampling_rate // 12):loud[-1] + m.sampling_rate // 5]
    a = a * min(3.0, 0.8 / max(1e-3, float(np.abs(a).max())))
    with wave.open(out, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(m.sampling_rate)
        f.writeframes((a * 32767).astype("<i2").tobytes())


with tempfile.TemporaryDirectory() as d:  # the first sentence after loading takes much longer than the others, so it is one that nobody waits for
    for x, l in (("Добре, започвам веднага.", "bg"), ("Мога да ти направя снимка, клип или филм, или да напиша песен за теб.", "bg")):
        speak(x, l, os.path.join(d, "a.wav"))
print(json.dumps({"ready": "noira"}), flush=True)
for line in sys.stdin:
    try:
        a = json.loads(line)
        speak(a["text"], a["lang"], a["out"], int(a.get("steps") or 24), float(a.get("speed") or 1))
        r = {"ok": True}
    except Exception as e:
        r = {"error": str(e)[:200]}
        torch.cuda.empty_cache()
    print(json.dumps(r), flush=True)
