"""Titles, effects, 3D objects, charts and credits. They are drawn by the lib/anim_ programs, small films written with Bloodshot (MIT);
this file fills in their settings and lays the result over a clip, before it or after it."""
import os
import random
import re
import shutil
import subprocess
import tempfile

import bridge
import cast
import engine
import rules

HOME = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib")
EXE = os.path.join(HOME, "anim_title.exe")
COLORS = {"red": "#D60E2C", "blue": "#1E90FF", "gold": "#E0A526", "white": "#F5F0EE", "green": "#2FBF71", "purple": "#9B5DE5"}
FPS = 24


def ready():
    return os.path.isfile(EXE) and os.path.isfile("C:/Windows/Fonts/impact.ttf")


def run(cmd, wait=120):
    return subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", creationflags=bridge.NOWIN, timeout=wait)


def size_of(path):
    info = run([engine.ffmpeg(), "-hide_banner", "-i", path]).stderr
    m, d = re.search(r"Video:.*?\b(\d{3,5})x(\d{3,5})", info), re.search(r"Duration: (\d+):(\d+):([\d.]+)", info)
    return int(m[1]), int(m[2]), int(d[1]) * 3600 + int(d[2]) * 60 + float(d[3]), " Audio: " in info


def clip_file(name):
    name = str(name or "").strip()
    if name.lower() in ("", "none"):
        return None
    if re.fullmatch(r"\d+", name):
        j = next((j for j in bridge.load() if str(j["job"]) == name and j["state"] == "done" and j.get("files")), None)
        return (os.path.join(bridge.FILMDIR, os.path.basename(j["files"][0])) if j.get("kind") == "film" else bridge.job_file(j) if j.get("kind") == "video" else "") if j else ""
    if name.lower() == "latest":
        import glob
        f = glob.glob(os.path.join(glob.escape(bridge.FILMDIR), "*.mp4")) + glob.glob(os.path.join(glob.escape(bridge.VIDDIR), "*", "*.mp4"))
        return max(f, key=os.path.getmtime) if f else ""
    return bridge.find(name, (".mp4",)) or ""


def lay(tmp, count, src, how, position, out, w, h, long, sound, shadow, soft=False):
    """Joins the drawn pictures with the clip. Returns an error or an empty text."""
    cmd = [engine.ffmpeg(), "-v", "error", "-y", "-framerate", str(FPS), "-start_number", "0", "-i", os.path.join(tmp, "f%d.png")]
    full = 2 * round(w * 9 / 32)
    sh = min(full, h)
    fit = f"scale={w}:{full}:flags=lanczos,crop={w}:{sh}"
    if soft:
        fit += f",fade=t=in:d=0.25,fade=t=out:st={max(0.3, count / FPS - 0.6):.2f}:d=0.55"
    if not src:
        g = f"[0:v]{fit},pad={w}:{h}:0:{(h - sh) // 2}:black,setsar=1[v];anullsrc=r=48000:cl=stereo,atrim=0:{count / FPS}[a]"
    else:
        cmd += ["-i", src]
        quiet = "[1:a]aresample=48000,aformat=channel_layouts=stereo[s];" if sound else f"anullsrc=r=48000:cl=stereo,atrim=0:{long}[s];"
        if how in ("before", "after"):
            g = (f"[0:v]{fit},pad={w}:{h}:0:{(h - sh) // 2}:black,setsar=1,format=yuv420p[t];[1:v]fps={FPS},setsar=1,format=yuv420p[c];anullsrc=r=48000:cl=stereo,atrim=0:{count / FPS}[q];"
                 + quiet + ("[t][q][c][s]" if how == "before" else "[c][s][t][q]") + "concat=n=2:v=1:a=1[v][a]")
        else:  # black in the drawing is see-through; a soft shadow keeps letters readable on a bright picture
            top = {"top": 0, "middle": (h - sh) // 2}.get(position, h - sh)
            dark = (f"[m]format=gray,gblur=sigma=14,lutyuv=y='min(255,val*2.2)*0.62'[k];color=black:s={w}x{h}:r={FPS},format=rgba[b];[b][k]alphamerge[d];"
                    f"[1:v]fps={FPS},setsar=1[c];[c][d]overlay=shortest=1,format=gbrp[u];") if shadow else f"[m]nullsink;[1:v]fps={FPS},setsar=1,format=gbrp[u];"
            g = (f"[0:v]{fit},pad={w}:{h}:0:{top}:black,setsar=1,format=gbrp,tpad=stop_mode=add:stop_duration={long + 1:.2f}:color=black,split[t][m];" + dark
                 + "[u][t]blend=all_mode=screen:shortest=1,format=yuv420p[v];" + quiet + "[s]anull[a]")
    r = run([*cmd, "-filter_complex", g, "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-crf", "15", "-preset", "fast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "256k", "-shortest", "-movflags", "+faststart", out], 300)
    return "It could not be joined with the clip: " + r.stderr[:300] if r.returncode else ""


def make_title(a):
    if not ready():
        return "The title program is missing. Reinstall NoiraDEVIL Studio.", True
    title, sub = cast.line(a.get("title"), 200), cast.line(a.get("subtitle"), 200)
    if len(title) > 34 or len(sub) > 60:
        return "Too long: at most 34 characters for the title and 60 for the second line.", True
    if not title:
        return "Give the words of the title.", True
    if bridge.BLOCKED.search(title + " " + sub):
        return "These words cannot be used.", True
    if bad := rules.forbidden(title, sub):
        return bad, True
    how = a.get("how") if a.get("how") in ("over", "before") else "over"
    src = clip_file(a.get("clip"))
    if src == "" or (src and not os.path.isfile(src)):
        return "This clip was not found. Give the number of a finished clip or film, or 'latest'.", True
    try:
        stay = max(0.5, min(8.0, float(a.get("seconds") or 3) - 1.75))
    except (TypeError, ValueError):
        stay = 1.25
    w, h, long, sound = size_of(src) if src else (1376, 768, 0, False)
    y = {"top": 120, "middle": 262, "bottom": 400}.get(a.get("position"), 262 if how == "before" or not src else 400)
    values = {"title": title, "sub": sub, "cut": COLORS.get(a.get("color"), COLORS["red"]), "y": y, "size": 104 if how == "before" or not src else 84, "hold": f"{round(stay * 1000)}ms"}
    sets = [x for k, v in values.items() for x in ("--set", f"{k}={v}")]
    check = run([EXE, "--fps", str(FPS), "--lint", *sets], 40)
    outside = re.search(r"\bclip=(\d+)", check.stdout + check.stderr)  # its own guess of letter widths is wrong for Cyrillic, the exe already fits the words by their real width
    if check.returncode and (not outside or outside[1] != "0"):
        return "The title does not fit the frame. Make the words shorter. " + (check.stdout + check.stderr)[-160:], True
    count = int((1.75 + stay) * FPS)
    if src and how == "over" and count / FPS > long:
        return f"The clip is only {long:.1f} seconds long. Give fewer 'seconds'.", True
    tmp = tempfile.mkdtemp(prefix="nd_title_")
    try:
        r = run([EXE, "--fps", str(FPS), "--no-verify", "--stills", tmp, "--at", ",".join(f"f{i}" for i in range(count)), *sets], 180)
        if r.returncode or len(os.listdir(tmp)) < count:
            return "The title could not be drawn: " + (r.stdout + r.stderr)[-200:], True
        out = bridge.film_path(title)
        if error := lay(tmp, count, src, how, a.get("position"), out, w, h, long, sound, True):
            return error, True
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return f"The title is finished and shown to the user. The original clip is kept. the film is here: {out}", False


KINDS = {  # seconds: usual and longest; how: where it can go
    "fire": ("effect", 4, 6, ("over", "alone")), "lightning": ("effect", 4, 8, ("over", "alone")), "embers": ("effect", 5, 10, ("over", "alone")),
    "ring": ("effect", 5, 8, ("alone", "before", "after")), "ball": ("effect", 5, 8, ("alone", "before", "after")), "crystal": ("effect", 5, 8, ("alone", "before", "after")),
    "chart": ("card", 5, 12, ("alone", "before", "after")), "credits": ("card", 9, 20, ("after", "alone")), "lines": ("card", 5, 12, ("over", "alone", "before", "after"))}
TINTS = {"fire": "#FF5214", "lightning": "#FF1F40", "embers": "#FF5914", "ring": "#F29E33", "ball": "#B3050D", "crystal": "#B3D9FF"}


def make_animation(a):
    kind = str(a.get("kind") or "")
    if kind not in KINDS:
        return "Unknown kind. Choose one of: " + ", ".join(KINDS), True
    exe, usual, most, ways = KINDS[kind]
    exe = os.path.join(HOME, f"anim_{exe}.exe")
    if not ready() or not os.path.isfile(exe):
        return "The animation program is missing. Reinstall NoiraDEVIL Studio.", True
    title, rows = cast.line(a.get("title"), 200), [r for r in a.get("rows") or [] if isinstance(r, dict)][:8]
    words = [cast.line(r.get("text"), 200) for r in rows]
    if len(title) > 60 or any(len(w) > 60 for w in words):
        return "Too long: at most 60 characters in the heading and in each row.", True
    if exe.endswith("card.exe") and not any(words):
        return "Give the rows.", True
    if bridge.BLOCKED.search(" ".join([title, *words])):
        return "These words cannot be used.", True
    if bad := rules.forbidden(title, *words):
        return bad, True
    src = clip_file(a.get("clip"))
    if src == "" or (src and not os.path.isfile(src)):
        return "This clip was not found. Give the number of a finished clip or film, or 'latest'.", True
    how = "alone" if not src else a.get("how") if a.get("how") in ways else ways[0]
    if how == "alone":
        src = None
    w, h, long, sound = size_of(src) if src else (1376, 768, 0, False)
    try:
        stay = max(2.0, min(most, float(a.get("seconds") or usual)))
    except (TypeError, ValueError):
        stay = usual
    if how == "over":
        stay = min(stay, long)
        if stay < 1:
            return "The clip is too short.", True
    tint = COLORS.get(a.get("color")) or TINTS.get(kind, COLORS["red"])
    values = {"kind": {"crystal": "glass"}.get(kind, kind), "len": f"{round(max(stay, 2) * 1000)}ms", **{k: round(int(tint[i:i + 2], 16) / 255, 3) for k, i in (("r", 1), ("g", 3), ("b", 5))}}
    if exe.endswith("card.exe"):
        values["title"] = title
        for i, (word, r) in enumerate([x for x in zip(words, rows) if x[0]], 1):
            values[f"line{i}"] = word
            try:
                values[f"value{i}"] = max(0.0, min(1e9, float(r.get("value") or 0)))
            except (TypeError, ValueError):
                return "'value' must be a number.", True
    else:
        values["seed"] = random.randrange(9999)
        if how == "over":
            values["x"] = {"left": -1.15, "right": 1.15}.get(a.get("place"), 0) if kind != "embers" else 0
    count = int(stay * FPS)
    tmp = tempfile.mkdtemp(prefix="nd_anim_")
    try:
        cmd = [exe, "--fps", str(FPS), "--no-verify", "--stills", tmp, "--at", ",".join(f"f{i}" for i in range(count)), *(x for k, v in values.items() for x in ("--set", f"{k}={v}"))]
        r = run(cmd + ([] if exe.endswith("card.exe") else ["--size", "960x540", "--scale", "1"]), 900)
        if r.returncode or len(os.listdir(tmp)) < count:
            return "The animation could not be drawn: " + (r.stdout + r.stderr)[-200:], True
        out = bridge.film_path(title or kind)
        error = lay(tmp, count, src, how, "bottom" if kind != "lines" else "middle", out, w, h, long, sound, kind == "lines", exe.endswith("effect.exe") and how == "over")
    except subprocess.TimeoutExpired:
        return "The animation took too long. Give fewer seconds.", True
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return (error, True) if error else (f"The animation is finished and shown to the user. The original clip is kept. the film is here: {out}", False)


def tools():
    if not ready():
        return []
    return [{"name": "make_animation", "description": "Draw a real computed animation: fire, lightning or glowing embers to lie over a finished clip; a turning metal ring, glossy ball or crystal in a dark studio; an animated bar chart; rolling end credits; or lines of text that come in one after another. From some seconds to about 3 minutes. For one big title use make_title.",
             "inputSchema": {"type": "object", "properties": {
                 "kind": {"type": "string", "enum": list(KINDS)},
                 "clip": {"type": "string", "description": "Number of a finished clip or film job, a file name, or 'latest'. 'none' makes the animation alone."},
                 "how": {"type": "string", "enum": ["over", "before", "after", "alone"], "description": "over: on the picture (fire, lightning, embers, lines). before or after the clip, or alone. Credits go after."},
                 "title": {"type": "string", "description": "Heading of a chart or of the credits. May be empty."},
                 "rows": {"type": "array", "description": "Only for chart, credits and lines, at most 8.", "items": {"type": "object", "properties": {"text": {"type": "string"}, "value": {"type": "number", "description": "Only for a chart: the height of this bar. Never invent numbers, ask the user."}}, "required": ["text"]}},
                 "place": {"type": "string", "enum": ["left", "middle", "right"], "description": "Where fire or lightning stands in the picture. Choose the side without a face."},
                 "color": {"type": "string", "enum": list(COLORS), "description": "Leave out for the natural colour."},
                 "seconds": {"type": "number"}}, "required": ["kind", "clip"]}},
            {"name": "make_title", "description": "Put an animated title with a coloured line and a second line over the start of a finished clip or film, or on black in front of it. Takes a few seconds. For titles, names, chapter cards and end cards. A film must be finished first.",
             "inputSchema": {"type": "object", "properties": {
                 "title": {"type": "string", "description": "The big words, in the language the user wants, at most 34 characters. Short is stronger."},
                 "subtitle": {"type": "string", "description": "The small second line, for example the name of the maker. May be empty."},
                 "clip": {"type": "string", "description": "Number of a finished clip or film job, a file name, or 'latest'. 'none' makes only the title on black."},
                 "how": {"type": "string", "enum": ["over", "before"], "description": "over: on the picture. before: on black, then the clip starts."},
                 "position": {"type": "string", "enum": ["top", "middle", "bottom"], "description": "For 'over'. Choose the place without faces; usually bottom."},
                 "color": {"type": "string", "enum": list(COLORS), "description": "Colour of the line. red is the look of NoiraDEVIL."},
                 "seconds": {"type": "number", "description": "How long the title is seen, 2.5 to 9. Usually 3."}}, "required": ["title", "clip"]}}]


CALLS = {"make_title": make_title, "make_animation": make_animation}
