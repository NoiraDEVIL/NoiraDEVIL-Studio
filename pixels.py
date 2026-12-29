"""The size of a clip in megapixels. It adds to bridge.py without changing it."""
import inspect
import os
import re
import subprocess

import bridge
import engine
import ext

SIZES = ext.SIZES
JOIN = "(768, 1376) if size and int(size[2]) > int(size[1]) else (1376, 768)"


def canvas(mp, tall=False):
    """Width and height as ComfyUI calculates them."""
    k = (mp * 1024 * 1024 / 144) ** 0.5
    w, h = round(16 * k / 32) * 32, round(9 * k / 32) * 32
    return (h, w) if tall else (w, h)


def of(job):
    return (job.get("args") or {}).get("mp") or 1.0


def nearest(v):
    try:
        return min(SIZES, key=lambda s: abs(s - float(v)))
    except (TypeError, ValueError):
        return 0


def film_canvas(files):
    """The film gets the size of its largest clip, upright or wide like the first one."""
    found = []
    for f in files:
        info = subprocess.run([engine.ffmpeg(), "-hide_banner", "-i", f], stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", creationflags=bridge.NOWIN).stderr
        m = re.search(r"Video:.*?\b(\d{3,5})x(\d{3,5})", info)
        if m:
            found.append((int(m[1]), int(m[2])))
    if not found:
        return 1376, 768
    tall = found[0][1] > found[0][0]
    return max((x for x in found if (x[1] > x[0]) == tall), key=lambda x: x[0] * x[1])


def install():
    tools0, make0, build0 = bridge.tools, bridge.CALLS["make_video"], bridge.build_video

    def tools():
        t = tools0()
        for x in t:
            if x["name"] == "make_video":
                x["inputSchema"]["properties"]["megapixels"] = {"type": "number", "enum": list(SIZES), "description": "Leave it out: the user has chosen it in the window. Set it only if the user asks for a size in words: "
                                                                "2 is the largest and best for small faces and several people, 1 is normal, less is quicker and only for trying an idea."}
        return t

    def make_video(a):
        a = dict(a)
        mp = nearest(a.pop("megapixels", None)) or ext.settings()["mp"]
        with bridge.LOCK:
            old = bridge.load()
            text, bad = make0(a)
            if bad:
                return text, bad
            jobs, before = bridge.load(), {j["id"] for j in old}
            for j in jobs:
                if j["id"] in before or j.get("kind") != "video":
                    continue
                # a film has one size, and a clip that goes on keeps the size of the one before
                part = [o for o in old if o.get("kind") == "video" and (j.get("film") and o.get("film") == j["film"] or o["id"] == j.get("after"))]
                mp = of(part[0]) if part else mp
                j["args"] = {**j["args"], "mp": mp}
            bridge.save(jobs)
        if mp != 1:
            text += " Its size is %g megapixels (%dx%d)%s." % (mp, *canvas(mp, bool(a.get("short"))), ", so it takes much longer" if mp > 1.25 else ", so it is quicker" if mp < 0.8 else "")
        return text, bad

    def build_video(a, *more, **named):
        g, mp = build0(a, *more, **named), a.get("mp") or 1.0
        if mp == 1.0:
            return g
        g["size"]["inputs"]["megapixels"] = mp
        if mp > 1 and a.get("start_picture") and "first" in g and str(g["first"]["inputs"].get("image", "")).startswith("studio/start_"):  # it was made for 1 megapixel
            subprocess.run([engine.ffmpeg(), "-v", "error", "-y", "-i", a["start_picture"], "-vf", "scale={0}:force_original_aspect_ratio=increase:flags=lanczos,crop={0}".format("%d:%d" % canvas(mp, bool(a.get("tall")))),
                            "-frames:v", "1", os.path.join(bridge.INPUT, g["first"]["inputs"]["image"])], stdin=subprocess.DEVNULL, creationflags=bridge.NOWIN, check=True)
        return g

    bridge.tools, bridge.build_video = tools, build_video
    bridge.CALLS["make_video"] = make_video
    src = inspect.getsource(bridge.join_files)  # joined films were always 1376x768
    if src.count(JOIN) == 1:
        bridge.film_canvas = film_canvas
        exec(compile(src.replace(JOIN, "film_canvas(files)"), bridge.__file__, "exec"), bridge.__dict__)
