# magi_finish.py <ComfyUI folder> <ffmpeg> <RIFE model> <in.mp4> <out.mp4>
# A MAGI-2 clip has 12.5 frames per second, or 25 after the Refiner. This makes 24 of them, keeps every cut clean and copies the sound.
# The frames between come from RIFE with ComfyUI's own code. Where NVIDIA's VSR (nvvfx) is installed, small clips also become larger.
import os
import re
import subprocess
import sys

COMFY, FF, RIFE, SRC, OUT = sys.argv[1:6]
sys.argv = sys.argv[:1]
sys.dont_write_bytecode = True
sys.path.insert(0, COMFY)
import torch  # noqa: E402

NOWIN = 0x08000000 if os.name == "nt" else 0
FPS = 24
info = subprocess.run([FF, "-hide_banner", "-i", SRC, "-vf", "select='gt(scene,0.1)',showinfo", "-an", "-f", "null", "-"], stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", creationflags=NOWIN).stderr
w, h = map(int, re.search(r"Video:.*?\b(\d{3,5})x(\d{3,5})", info).groups())
rate = float(re.search(r"([\d.]+) fps", info)[1])
fine = 24.5 < rate < 25.5  # from the Refiner: 25 real frames, every 25th is a repeat, and one mixed frame lies on a cut
mixed = set()
if fine:
    seen = subprocess.run([FF, "-hide_banner", "-i", SRC, "-vf", "select='gt(scene,0.05)',showinfo", "-an", "-f", "null", "-"], stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", creationflags=NOWIN).stderr
    jumps = sorted({round(float(t) * rate) for t in re.findall(r"pts_time:([\d.]+)", seen)})
    mixed = {k for k in jumps if k + 1 in jumps and k - 1 not in jumps and k + 2 not in jumps}
cuts, last = set(), -9.0
for t in map(float, re.findall(r"pts_time:([\d.]+)", info)):  # a flash or a splash gives several in a row, only the first is a cut
    if t - last > 0.3:
        cuts.add(round(t * rate) - 1)
    last = t

size, vsr = (w, h), None
if max(w, h) < 1200:
    try:
        import nvvfx
        k = 2 if max(w, h) <= 640 else 1280 / max(w, h)
        size = tuple(round(x * k / 2) * 2 for x in (w, h))
        vsr = nvvfx.VideoSuperRes(nvvfx.effects.QualityLevel.ULTRA)
        vsr.__enter__()
        vsr.output_width, vsr.output_height = size
        vsr.load()
    except Exception as e:
        print("without VSR:", type(e).__name__, e)
        size, vsr = (w, h), None
W, H = size

import comfy.utils  # noqa: E402
from comfy_extras.nodes_frame_interpolation import FrameInterpolationModelLoader  # noqa: E402

torch.set_grad_enabled(False)
model = FrameInterpolationModelLoader._detect_and_load(comfy.utils.load_torch_file(RIFE, safe_load=True)).eval().half().cuda()
ALIGN = max(64, getattr(model, "pad_align", 1))
pad = (0, -W % ALIGN, 0, -H % ALIGN)
src = subprocess.Popen([FF, "-v", "error", "-i", SRC, "-vsync", "0", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, creationflags=NOWIN)
dst = subprocess.Popen([FF, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", SRC, "-map", "0:v", "-map", "1:a?", "-c:v", "libx264", "-crf", "15", "-preset", "medium",
                        "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", OUT], stdin=subprocess.PIPE, creationflags=NOWIN)


def frame():
    b = src.stdout.read(w * h * 3)
    if len(b) < w * h * 3:
        return None
    x = torch.frombuffer(bytearray(b), dtype=torch.uint8).view(h, w, 3).cuda().permute(2, 0, 1).float().div_(255).contiguous()
    if vsr:
        x = torch.from_dlpack(vsr.run(x).image).clone()
    return x[None].clamp(0, 1)


def write(x):
    dst.stdin.write(x[0, :, :H, :W].float().clamp(0, 1).mul(255).add(0.5).byte().permute(1, 2, 0).contiguous().cpu().numpy().tobytes())


def between(a, b, r):
    f = torch.nn.functional.pad
    return model(f(a, pad, mode="replicate").half(), f(b, pad, mode="replicate").half(), timestep=r)


a, b, i, n = frame(), frame(), 0, 0
while fine and a is not None:
    x = b if i in mixed and b is not None else a
    if i % 25 != 24:
        write(x)
        n += 1
    a, b, i = b, frame(), i + 1
while a is not None:
    x = n / FPS * rate
    while b is not None and x >= i + 1:
        a, b, i = b, frame(), i + 1
    if b is None and x > i + 0.99:
        break
    r = x - i
    if b is None or r < 0.02 or i in cuts and r < 0.5:
        write(a)
    elif i in cuts or r > 0.98:
        write(b)
    else:
        write(between(a, b, r))
    n += 1
dst.stdin.close()
src.stdout.close()
code = dst.wait()
print(f"{i + 1} -> {n} frames, {w}x{h} -> {W}x{H}, {len(cuts)} cuts, exit {code}")
sys.stdout.flush()
os._exit(code or (0 if n > 10 else 3))
