"""Runs in ComfyUI's Python: writes the sung words of a song with their times. listen.py in.f32 model out.json [language]"""
import json, sys, warnings
warnings.filterwarnings("ignore")
import numpy as np
try:
    import torch, whisper
except ImportError:
    sys.exit(3)
torch.set_num_threads(max(4, torch.get_num_threads() // 2))
y = np.fromfile(sys.argv[1], dtype=np.float32)
r = whisper.load_model(sys.argv[2], device="cpu").transcribe(y, language=sys.argv[4] if len(sys.argv) > 4 else None, word_timestamps=True, fp16=False, condition_on_previous_text=False)
words = [[round(w["start"], 2), round(w["end"], 2), w["word"].strip()] for s in r["segments"] if s.get("no_speech_prob", 0) < 0.85 for w in s.get("words", [])]
with open(sys.argv[3], "w", encoding="utf-8") as f:
    json.dump({"language": r["language"], "words": words}, f, ensure_ascii=False)
