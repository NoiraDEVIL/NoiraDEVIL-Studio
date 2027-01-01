# magi_sound.py <ffmpeg> <clip with the first sound> <pieces.json> <new clip>: joins the pieces of sound that H3 has made and puts them under the untouched picture
import json, subprocess, sys
import numpy as np

FF, clip, plan, out = sys.argv[1:5]
RATE, SOFT = 48000, 0.2


def sound(f):
    r = subprocess.run([FF, "-v", "error", "-i", f, "-vn", "-ac", "2", "-ar", str(RATE), "-f", "f32le", "-"], stdin=subprocess.DEVNULL, capture_output=True)
    return np.frombuffer(r.stdout, np.float32).reshape(-1, 2).astype(np.float64)


def level(x):
    return 20 * np.log10(np.sqrt((x ** 2).mean()) + 1e-9) if len(x) else -180.0


with open(plan, encoding="utf-8") as h:
    pieces = json.load(h)
old = sound(clip)
n = len(old)
new, weight, t = np.zeros((n, 2)), np.zeros(n), np.arange(n) / RATE
for k, p in enumerate(pieces):
    x = sound(p["file"])
    i = int(p["from"] * RATE)
    m = min(len(x), n - i)
    was = old[i:i + m]
    x = x[:m]
    if m < RATE or not np.isfinite(x).all() or level(was) > -60 and level(x) < level(was) - 25:
        sys.exit(f"piece {k}: no usable sound")
    gain = 10 ** (np.clip(level(was) - level(x), -6, 6) / 20)
    at, z = t[i:i + m], np.ones(m)
    if k:
        z = np.minimum(z, np.clip((at - p["start"] + SOFT) / (2 * SOFT), 0, 1))
    if k < len(pieces) - 1:
        z = np.minimum(z, np.clip((p["end"] + SOFT - at) / (2 * SOFT), 0, 1))
    new[i:i + m] += x * (z * gain)[:, None]
    weight[i:i + m] += z
gap = weight < 0.5  # the last moments, if H3 gave a little less: the first sound stays there
new = np.where(gap[:, None], old, new / np.maximum(weight, 1e-3)[:, None])
if gap.mean() > 0.05:
    sys.exit("too much is missing")
new *= min(1.0, 0.97 / max(1e-6, abs(new).max()))
r = subprocess.run([FF, "-v", "error", "-y", "-i", clip, "-f", "f32le", "-ar", str(RATE), "-ac", "2", "-i", "-", "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "256k", out], input=new.astype(np.float32).tobytes(), capture_output=True)
print(f"{len(pieces)} pieces, {n / RATE:.2f} s, level {level(old):.1f} -> {level(new):.1f} dB", r.stderr.decode(errors="replace")[-300:])
sys.exit(r.returncode)
