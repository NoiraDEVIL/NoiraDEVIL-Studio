"""Endless clips: the end of the clip flows into its beginning. It adds to bridge.py without changing it. The nodes for it are by pxl-pshr."""
import ctypes
import threading
import time
import os
import re
import subprocess

import bridge
import cast
import engine
import ext

LENGTHS = ((6, 107), (8, 158), (10, 209))  # with these lengths the sound closes exactly, too: 4.25, 6.4 and 8.5 seconds
STEADY = (" Locked-off static camera, no pan and no zoom. The whole video is one unbroken shot of one steady state: every movement is even and repeats itself, nothing begins, ends, appears or disappears,"
          " light, weather and framing stay the same. The light is even and constant from the first to the last frame, nothing pulses, flickers or grows brighter. Continuous smooth motion from the first to the last frame, and the last moment flows straight back into the first. Nobody speaks and all lips stay closed.")
RULES = ("An endless clip has exactly one shot, no spoken line and no film. The action is one steady state that repeats by itself: hair and coat in an even wind, breathing, a small fire, floating, swaying, a turning object, driving at one speed. "
         "Write no single events (a jump, a hit, a look that changes, somebody who comes or goes), nothing that piles up, no 'then' and no 'finally', and no movement of the camera. The light is even: write nothing that pulses, flickers, blinks or glows brighter and softer, because it has another strength at the join. No sparks, embers, snow, smoke, mist or heavy rain close to the camera, not even if they are in the picture: they change their pattern at the join. Hair, cloth, breathing, a small flame and soft light are better. The sound is one even background without music. Take 5 seconds if the user names no length. With start_picture the pose, the direction and the framing come from the picture: look at it first with look_at and write only what moves.")


GIFS = ((960, 25), (800, 12.5), (640, 12.5), (480, 12.5), (360, 12.5))  # width and pictures per second, the best one that is small enough is kept
MOST = 9.8e6  # bytes; Discord takes files up to 10 MB without a subscription


def is_loop(clip):
    """True for a finished endless clip of this program."""
    m = re.fullmatch(r"job(\d+)", os.path.basename(os.path.dirname(clip or "")))
    return bool(m) and any(j["job"] == int(m[1]) and (j.get("args") or {}).get("loop") for j in bridge.load())


def windows(folder):
    """The open Explorer windows of this folder, the front one first."""
    u, found = ctypes.windll.user32, []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def look(h, _):
        kind, title = ctypes.create_unicode_buffer(64), ctypes.create_unicode_buffer(300)
        u.GetClassNameW(ctypes.c_void_p(h), kind, 64)
        u.GetWindowTextW(ctypes.c_void_p(h), title, 300)
        if kind.value == "CabinetWClass" and u.IsWindowVisible(ctypes.c_void_p(h)) and re.match(re.escape(folder) + r"(?!\w)", title.value):
            found.append(h)
        return True
    u.EnumWindows(look, None)
    return found


def show(path):
    """Shows the file in its folder in front of the program. Windows opens a folder of a program in the background behind everything."""
    folder = os.path.basename(os.path.dirname(path))
    w = windows(folder)
    if not w:
        subprocess.Popen('explorer /select,"' + os.path.normpath(path) + '"')
        for _ in range(40):
            time.sleep(0.2)
            w = windows(folder)
            if w:
                break
    if w:
        u, h = ctypes.windll.user32, ctypes.c_void_p(w[0])
        if u.IsIconic(h):
            u.ShowWindow(h, 9)
        for place in (-1, -2):  # above everything for a moment, then a normal window again
            u.SetWindowPos(h, ctypes.c_void_p(place), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0040)
    return bool(w)


def gif(clip):
    """Makes a GIF that runs for ever next to the clip, and shows it in its folder."""
    if not is_loop(clip):
        raise ValueError("Файлът го няма.")
    out = os.path.splitext(clip)[0] + ".gif"
    if not os.path.isfile(out) or os.path.getmtime(out) < os.path.getmtime(clip):
        tmp = out + ".part.gif"
        for width, fps in GIFS:
            # every picture is kept or every second one, so the join stays exact; a GIF counts in 1/100 s, so 24 pictures become 25
            every = "" if fps == 25 else "select='not(mod(n,2))',"
            graph = (f"{every}setpts=N/{fps}/TB,scale='min({width},iw)':-2:flags=lanczos,split[a][b];[a]palettegen=max_colors=256:stats_mode=full[p];"
                     f"[b][p]paletteuse=dither={'sierra2_4a' if fps == 25 else 'bayer:bayer_scale=4'}:diff_mode=rectangle")
            r = subprocess.run([engine.ffmpeg(), "-v", "error", "-y", "-threads", "4", "-i", clip, "-filter_complex", graph, "-r", str(fps), "-fs", str(int(MOST) + 200000), "-loop", "0", tmp],
                               stdin=subprocess.DEVNULL, capture_output=True, text=True, creationflags=bridge.NOWIN, timeout=300)
            if r.returncode:
                raise ValueError("GIF файлът не стана: " + r.stderr[-150:])
            if os.path.getsize(tmp) <= MOST:
                break
        else:
            os.remove(tmp)
            raise ValueError("Клипът е твърде голям за GIF.")
        os.replace(tmp, out)
    threading.Thread(target=show, args=(out,), daemon=True).start()
    return {"ok": True, "name": os.path.basename(os.path.dirname(out)) + "/" + os.path.basename(out), "mb": round(os.path.getsize(out) / 1e6, 1)}


def frames(sec):
    return next((n for top, n in LENGTHS if sec <= top), LENGTHS[-1][1])


def moving(text):
    """The action without words about a direction: the model writes them from its imagination, the picture knows better."""
    return re.sub(r",? ?\b(?:facing|looking|turned|gazing|with (?:her|his|their|its) back) (?:away|toward|towards|to|at|out|over|into)\b[^,.;]*", "", text)


def steady(text):
    """Takes out what breaks a loop: the general rule that the camera follows somebody who stands up, and light that pulses."""
    text = re.sub(r" ?If somebody stands up, the camera moves[^.]*\.", "", text)
    text = re.sub(r"\b(?:(?:softly|gently|slowly|evenly|steadily) )*(?:puls(?:es|e|ates|ate)|throbs?|brightens? and dims?)\b[^,.;\n]*", "stays even", text)
    return re.sub(r"\b(?:pulsing|pulsating|throbbing)\b", "even", text)


def whole_picture(a):
    """The words for a loop from a finished picture. It is a reference: a fixed first frame would make a jump."""
    photo = a["style"] == "photo"
    return ("subject_definitions:\n<Subject 1> is the complete scene in <Picture 1>, with its people, their faces, hair and clothes, its place, light and framing.\n\nsummary:\n[reference generation] "
            + a["place"] + " It is the living version of <Picture 1>." + "\n\nretention_analysis:\n<Subject 1> (appears in [Shot 1]): fully_preserved - every person, the clothes, the place, the light and the framing are kept.\n\ndetailed_description:\n"
            + ("The target video is a photorealistic live-action film, natural matte skin with fine pores, real fabric. " if photo else "The target video is a 2D-animated Japanese cel animation in the drawing style of <Picture 1>. ")
            + a["place"] + "\n[Shot 1] The framing, every pose and the direction in which everybody stands and looks are exactly the same as in <Picture 1>, only these things move: " + moving(a["shots"][0]["action"])
            + f"\n\noverall_soundscape:\n{a['sound'] or 'One even quiet background sound of the place.'}\n\nnon_diegetic_music:\nN/A")


def close(g, length, smooth=True):
    """Changes the finished ComfyUI graph of a clip into one of a loop."""
    for k in [k for k, v in g.items() if "HyperDrive" in v["class_type"]]:  # it remembers the step before, but a loop looks at every step twice
        src = g.pop(k)["inputs"]["model"]
        for v in g.values():
            for name, x in v["inputs"].items():
                if x == [k, 0]:
                    v["inputs"][name] = src
    for k, v in g.items():  # before every acceleration, so that those see the longer clip
        if k != "sig" and v["inputs"].get("model") == ["shift", 0]:
            v["inputs"]["model"] = ["loop", 0]
    g["loop"] = {"class_type": "MiniMaxH3Loop", "inputs": {"model": ["shift", 0], "pad_clips": 1, "views": 2, "rotate": True}}
    g["cond"]["inputs"]["length"] = length
    g["round"] = {"class_type": "MiniMaxH3LoopDecode", "inputs": {"samples": ["run", 0], "vae": ["vvae", 0], "audio_vae": ["avae", 0], "pad_clips": 1}}
    g["vid"]["inputs"].update(images=["round", 0], audio=["round", 1])
    if "flow" in g and smooth:  # what is left of a jump at the join is spread over the frames around it
        g["ease"] = {"class_type": "NoiraH3LoopEase", "inputs": {"images": ["round", 0], "optical_flow": ["flow", 0], "frames": 10}}
        g["vid"]["inputs"]["images"] = ["ease", 0]
    else:
        g.pop("flow", None)
    for k in ("sep", "pics", "snd", "calm"):  # the deflicker does not know that the end touches the beginning
        g.pop(k, None)
    return g


def install():
    tools0, make0, build0, guide0 = bridge.tools, bridge.CALLS["make_video"], bridge.build_video, bridge.CALLS["video_guide"]

    def tools():
        t = tools0()
        for x in t:
            if x["name"] == "make_video":
                x["inputSchema"]["properties"]["loop"] = {"type": "boolean", "description": "true for an endless clip: its end flows into its beginning. Set it when the user asks for a loop, an endless or repeating clip or a live wallpaper. " + RULES}
                if ext.settings()["loop"]:
                    x["description"] += " THE USER HAS SWITCHED ON ENDLESS CLIPS: every clip that belongs to no film is a loop now. " + RULES
        return t

    def make_video(a):
        a = dict(a)
        said = a.pop("loop", None)
        single = not any(str(a.get(k) or "").strip() for k in ("film", "short", "continue_job"))
        if said is True and not single:
            return "A loop is one clip of its own, without film, short or continue_job.", True
        if not (single and (said if isinstance(said, bool) else ext.settings()["loop"])):
            return make0(a)
        shots = a.get("shots") or []
        shots = [shots] if isinstance(shots, dict) else shots
        if not isinstance(shots, list) or len(shots) != 1 or not isinstance(shots[0], dict):
            return "An endless clip needs exactly one shot. " + RULES, True
        if str(shots[0].get("line") or "").strip():
            return "Nobody can speak in an endless clip, because the words would break off at the join. Leave 'line' empty, or set loop to false if the user wants speech. " + RULES, True
        a.update(shots=[{**shots[0], "move": "still", "speaker": "none", "line": ""}], music="", seconds=a.get("seconds") or 5)
        with bridge.LOCK:
            before = {j["id"] for j in bridge.load()}
            text, bad = make0(a)
            if not bad:
                jobs = bridge.load()
                for j in jobs:
                    if j["id"] not in before:
                        j["args"] = {**j["args"], "loop": True, "one_take": False}
                bridge.save(jobs)
                text += f" It is an endless clip of {(frames(a['seconds'] if isinstance(a['seconds'], int) else 5) - 5) / 24:.1f} seconds and takes about twice as long as a normal one of this length."
        return text, bad

    def build_video(a, prefix, *more, **named):
        if not a.get("loop"):
            return build0(a, prefix, *more, **named)
        if a["start_picture"]:
            name = "studio/loop_" + re.sub(r"\W+", "_", os.path.splitext(os.path.basename(a["start_picture"]))[0]) + ".png"
            os.makedirs(os.path.join(bridge.INPUT, "studio"), exist_ok=True)
            bridge.shutil.copyfile(a["start_picture"], os.path.join(bridge.INPUT, name))
            g = cast.video_graph(bridge.triggered(whole_picture(a), bridge.lora_of(a, "video")), [name], "", a["seconds"], prefix, bridge.files(), bridge.http("/object_info"),
                                 a.get("quality") == "best", "", bridge.SHAPES["tall" if a.get("tall") else "wide"], bridge.lora_of(a, "video"))
        else:
            g = build0(a, prefix)
        c = g["cond"]["inputs"]
        head, mark, tail = c["prompt"].partition("\n\noverall_soundscape:")
        c["prompt"] = steady(head) + STEADY + mark + tail
        return close(g, frames(a["seconds"]), "NoiraH3LoopEase" in bridge.http("/object_info"))

    def video_guide(a):
        text, bad = guide0(a)
        return text + "\nEndless clips (loop): " + RULES, bad

    bridge.tools, bridge.build_video = tools, build_video
    bridge.CALLS.update(make_video=make_video, video_guide=video_guide)
