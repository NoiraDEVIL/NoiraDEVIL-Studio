"""Runs in ComfyUI's Python: takes the singing voice out of a song. voice.py in.f32 out.f32 (44100 Hz, stereo). Exit code 3: the parts for it are not on this computer."""
import os, sys, warnings
warnings.filterwarnings("ignore")
import numpy as np
try:
    import torch
    from demucs.apply import apply_model
    from demucs.pretrained import get_model
except ImportError:
    sys.exit(3)
have = " ".join(os.listdir(d)) if os.path.isdir(d := os.path.join(torch.hub.get_dir(), "checkpoints")) else ""
name = "htdemucs_ft" if all(x in have for x in ("f7e0c4bc", "d12395a8", "92cfc3b6", "04573f0d")) else "htdemucs" if "955717e8" in have else ""
if not name:  # nothing is downloaded behind the user's back
    sys.exit(3)
device = "cuda" if torch.cuda.is_available() and torch.cuda.mem_get_info()[0] > 3.5e9 else "cpu"
if device == "cpu":
    torch.set_num_threads(max(4, torch.get_num_threads() // 2))
    name = "htdemucs" if "955717e8" in have else name
y = torch.from_numpy(np.fromfile(sys.argv[1], dtype=np.float32).reshape(-1, 2).T.copy())
m, mean, std = get_model(name), y.mean(), y.std() + 1e-8
with torch.no_grad():
    out = apply_model(m, ((y - mean) / std)[None], device=device, split=True, overlap=0.25)[0]
(out[m.sources.index("vocals")] * std).cpu().numpy().T.astype(np.float32).tofile(sys.argv[2])
print(name, device)
