"""Clips of 5 to 30 seconds with MAGI-2, beside H3. It adds to bridge.py without changing it.

MAGI-2 is by Sand.ai. The model files for home computers and the ComfyUI nodes that run them are by mamad8:
https://huggingface.co/Mamad8/MAGI-2-experts-1-2-4-bit and https://github.com/mamad8c/ComfyUI-MAGI2-Mamad
Nothing of them is part of this program. They are downloaded from the pages of their authors, only when the user asks for it
and has seen the licence: MAGI Model Community License, non-commercial use only.
"""
import hashlib
import json
import math
import os
import random
import re
import shutil
import subprocess
import threading
import time
import urllib.error
import zipfile

import brain
import bridge
import cast
import engine
import ext

HF, GB = "https://huggingface.co/", 1e9
PACK = "ComfyUI-MAGI2-Mamad"
COMMIT = "d3b75edd408893324b493b3cc1a34297b6ef76d9"  # version 2.4.1, the one that was tested
CODE = "001836548b052fbbb4615d2f806f7c03fd5eed62ccb5f8b3942114c109c98666"  # SHA-256 over its Python files
MODEL = HF + "Mamad8/MAGI-2-experts-1-2-4-bit/resolve/0a5f83eb31ea4a8ac06aff92d7aec9d7d384ea66/"
HELP = HF + "Alissonerdx/MAGI-2-ComfyUI/resolve/0600584bbf791d5372c2e45b8014d14acc8c8541/"
EXPERTS, TRUNK, TEXT = "magi2_experts_1bit.safetensors", "magi2_trunk_int8.safetensors", "qwen3.5_27b_w4a8_int.safetensors"
LORA, SMOOTH = "magi2_dmd2_v3_4-6step_WIP_g0042.safetensors", "rife_v4.26.safetensors"
VAES = ("wan2.2_vae.safetensors", "Wan2.2_VAE.pth")
LICENCE = "https://github.com/mamad8c/ComfyUI-MAGI2-Mamad/blob/main/LICENSE"
# address, folder under models, GB, size in bytes
FILES = [
    (MODEL + TRUNK, "diffusion_models/magi2_1-2-4bit", 19.27, 19266903136),
    (MODEL + EXPERTS, "diffusion_models/magi2_1-2-4bit", 60.70, 60699994880),
    (MODEL + "magi2_experts_2bit.safetensors", "diffusion_models/magi2_1-2-4bit", 118.68, 118682053376),
    (HELP + TEXT, "text_encoders", 18.25, 18253926187),
    (HF + "Comfy-Org/Wan-2.2/resolve/main/split_files/vae/wan2.2_vae.safetensors", "vae", 1.41, 0),
    (HF + "earlab/EAR_VAE/resolve/5950873f1bca6d105fb873af8b68f43b05380093/pretrained_weight/ear_vae_44k.pyt", "magi2", 0.59, 591453838),
    (HELP + "loras/" + LORA, "loras", 0.11, 113280072),
    (HF + "Comfy-Org/Frame-Interpolation/resolve/aa7009be4d1471ea0bac91d6fe4d7e4b637cbbfc/frame_interpolation/" + SMOOTH, "frame_interpolation", 0.02, 22674688),
]
MORE = (MODEL + "magi2_experts_2bit_to_4bit.safetensors", "diffusion_models/magi2_1-2-4bit", 119.36, 119361551104)  # only for "best"; everything works without it
SAVED_AS = {"ear_vae_44k.pyt": "ear_vae.pyt"}  # the name the nodes look for

# seconds up to, width, height, minutes measured on an RTX 4070 Ti SUPER with 16 GB and 32 GB of memory
SIZES = ((5, 1280, 720, 7), (10, 896, 512, 7), (20, 640, 352, 9), (30, 640, 352, 11))
FPS, SHOTS, WPS = 12.5, 10, 2.4
BLOCKED = re.compile(r"\b(nude|naked|nsfw|topless|porn\w*|sex(ual|y)?|erotic\w*|genital\w*|nipple\w*|lingerie|child(ren)?|kids?|teen\w*|underage|loli|minor)\b", re.I)
TALK = re.compile(r"диало[гз]|реплик|разговар|разговор|говор[ия]|отговар|отвеча|казва|каже|кажат|думи|скаж|dialog|\blines?\b|\btalk|\bsays?\b|\bspeak|\bspoken|\bconversation", re.I)
MUTE = re.compile(r"без\s+(\w+\s+)?(диало[гз]\w*|реплик|думи|говор|разговор|слов)|не\s+(говор|казва)|мълч|молч|\b(no|without)\s+(any\s+)?(dialog|lines?|speech|talk|words)|silent", re.I)
ASKS = re.compile(r"clip|video|film|movie|scene|trailer|fight|battle|duel|клип|видео|филм|сцен|трейлър|бой|битк|бит(ка|ки)|дуел|екшън|екшен|фильм|ролик|трейлер|бит[вк]|драк|magi|маги", re.I)

# What is changed in the nodes, so that they run on Windows with 32 GB of memory. (file, old, new)
CHANGES = [
    ("engine/plan.py", "    if need + S.RAM_RESERVE > pc.ram_free_gb:\n", "    if need + S.RAM_RESERVE > pc.ram_free_gb or need > pc.lock_gb:\n"),
    ("engine/session.py", "S.host_gb(ram_gb, index, away_gb) + S.RAM_RESERVE > S.free_ram_gb() + held:", "S.host_gb(ram_gb, index, away_gb) + S.RAM_RESERVE > S.free_ram_gb() + held or S.host_gb(ram_gb, index, away_gb) > S.lockable_gb():"),
    ("engine/settings.py", "        free, total = torch.cuda.mem_get_info(self.device)\n        limit =", """        free, total = torch.cuda.mem_get_info(self.device)
        try:  # Windows: inside ComfyUI the driver's own number can be several GB too low
            import pynvml
            pynvml.nvmlInit()
            free = max(free, pynvml.nvmlDeviceGetMemoryInfo(pynvml.nvmlDeviceGetHandleByIndex(self.device.index or 0)).free)
        except Exception:
            pass
        limit ="""),
]
SAID = "CHANGED BY NOIRADEVIL STUDIO.txt"


# ---------- what is here ----------
def pack_dir():
    d = engine.comfy_dir()
    return os.path.join(d, "ComfyUI", "custom_nodes", PACK) if d else ""


def pack_here():
    return bool(pack_dir()) and os.path.isfile(os.path.join(pack_dir(), "nodes.py"))


def target(url, folder):
    name = url.rsplit("/", 1)[1]
    return os.path.join(engine.models_dir(), *folder.split("/"), SAVED_AS.get(name, name))


def here(url, folder, size):
    """The file is on the disk and complete. The model may also lie in another folder of the ComfyUI models."""
    name = os.path.basename(target(url, folder))
    places = [target(url, folder)]
    if folder == "vae":
        places += [os.path.join(engine.models_dir(), "vae", n) for n in VAES]
    if folder.startswith("diffusion_models/"):
        places.append(os.path.join(engine.models_dir(), "diffusion_models", name))
    return any(os.path.isfile(p) and (not size or p.endswith(".pth") or os.path.getsize(p) == size) for p in places)


def finest():
    return here(MORE[0], MORE[1], MORE[3])


def missing(best=False):
    return [f for f in FILES + ([MORE] if best else []) if not here(f[0], f[1], f[3])]


def ready():
    try:
        return pack_here() and not missing()
    except (OSError, TypeError):
        return False


def view():
    """For the settings page."""
    try:
        need = missing()
        return {"ready": ready(), "gb": round(sum(f[2] for f in need) + (0 if pack_here() else 0.001), 1), "all": round(sum(f[2] for f in FILES)),
                "best": finest(), "more": round(MORE[2]), "free": round(shutil.disk_usage(engine.models_dir() if os.path.isdir(engine.models_dir()) else bridge.HERE).free / GB), "comfy": bool(engine.comfy_dir()), "licence": LICENCE}
    except (OSError, TypeError):
        return {"ready": False, "gb": round(sum(f[2] for f in FILES), 1), "all": round(sum(f[2] for f in FILES)), "best": False, "more": round(MORE[2]), "free": 0, "comfy": False, "licence": LICENCE}


# ---------- installing ----------
def change(folder):
    """Makes our three small changes in the nodes and writes down which, as their licence asks."""
    for name, old, new in CHANGES:
        p = os.path.join(folder, *name.split("/"))
        with open(p, encoding="utf-8", newline="") as f:
            text = f.read().replace("\r\n", "\n")
        if new in text:
            continue
        if text.count(old) != 1:
            raise engine.Trouble("Файлът не се свали правилно. Натисни пак.")
        text = text.replace(old, new)
        compile(text, p, "exec")
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    with open(os.path.join(folder, SAID), "w", encoding="utf-8") as f:
        f.write("ComfyUI-MAGI2-Mamad 2.4.1 is by mamad8: https://github.com/mamad8c/ComfyUI-MAGI2-Mamad\nIt is a modification based on the MAGI model by Sand.ai. See LICENSE and NOTICE in this folder: non-commercial use only.\n\n"
                "NoiraDEVIL Studio changed these files on this computer, so that the nodes run on Windows with 32 GB of memory:\n"
                "- engine/plan.py and engine/session.py: a plan that locks more memory than Windows allows is not used\n"
                "- engine/settings.py: the free memory of the card is also asked from NVML, because the driver's number can be too low\n"
                "These changes are not by mamad8. If something does not work, tell NoiraDEVIL first.\n")


def add_pack(archive):
    s, top = hashlib.sha256(), os.path.dirname(pack_dir())
    with zipfile.ZipFile(archive) as z:
        names = [n for n in z.namelist() if not n.endswith("/") and ".." not in n and ":" not in n and "/" in n]
        for n in sorted(n for n in names if n.endswith(".py")):
            s.update(n.split("/", 1)[1].encode() + b"\0" + z.read(n).replace(b"\r\n", b"\n"))
        if s.hexdigest() != CODE:
            engine.note("wrong code", os.path.basename(archive))
            raise engine.Trouble("Файлът не се свали правилно. Натисни пак.")
        tmp = os.path.join(top, PACK + ".new")
        shutil.rmtree(tmp, ignore_errors=True)
        for n in names:
            rest = n.split("/", 1)[1]
            if rest.startswith((".", "tests/", "samples/")):
                continue
            to = os.path.join(tmp, *rest.split("/"))
            os.makedirs(os.path.dirname(to), exist_ok=True)
            with open(to, "wb") as f:
                f.write(z.read(n))
    change(tmp)
    if os.path.isdir(pack_dir()) and not os.listdir(pack_dir()):
        os.rmdir(pack_dir())
    if not os.path.exists(pack_dir()):  # a copy that the user put there stays as it is
        os.replace(tmp, pack_dir())
    shutil.rmtree(tmp, ignore_errors=True)


def bring(best=False):
    need = missing(best)
    gb = sum(f[2] for f in need)
    engine.JOB.update(all=max(gb, 0.01), before=0.0)
    os.makedirs(engine.models_dir(), exist_ok=True)
    begun = sum(os.path.getsize(target(f[0], f[1]) + ".part") for f in need if os.path.isfile(target(f[0], f[1]) + ".part")) / GB
    if gb - begun + 10 > shutil.disk_usage(engine.models_dir()).free / GB:
        raise engine.Trouble("Няма достатъчно място на диска.")
    if not pack_here():
        engine.JOB.update(part="MAGI-2", size=0.001)
        arc = os.path.join(engine.ENG, "downloads", PACK + ".zip")
        engine.fetch(f"https://github.com/mamad8c/{PACK}/archive/{COMMIT}.zip", arc)
        add_pack(arc)
        os.remove(arc)
    for url, folder, size, _ in need:
        engine.JOB.update(part="MAGI-2", size=size)
        engine.fetch(url, target(url, folder))
        engine.JOB["before"] += size
        engine.JOB["size"] = 0.0
    engine.stop_comfy()  # it reads new nodes only when it starts


def install_model(agreed, best=False):
    if agreed is not True:
        raise ValueError("Първо приеми лиценза на MAGI-2.")
    if not engine.comfy_dir():
        raise ValueError("Първо инсталирай основните части.")
    if engine.JOB.get("on"):
        raise ValueError("Инсталирането вече върви.")
    engine.work(lambda: bring(best is True))


# ---------- the prompt ----------
def size_for(seconds, tall=False):
    w, h, m = next((x[1:] for x in SIZES if seconds <= x[0]), SIZES[-1][1:])
    return (h, w, m) if tall else (w, h, m)


def voice_file(cid):
    """The user's own sample of a voice: characters/<id>_voice.wav or .mp3."""
    return next((p for p in (os.path.join(cast.DIR, f"{cid}_voice.{e}") for e in ("wav", "mp3", "flac")) if os.path.isfile(p)), "")


def times(shots, seconds):
    """When every shot begins and ends. A shot with a line is long enough for its words."""
    weight = [max(1.6, 1.0 + len(s["line"].split()) / WPS) if s["line"] else 1.6 for s in shots]
    for i, s in enumerate(shots):
        if s.get("seconds"):
            weight[i] = max(s["seconds"], 0.6 + len(s["line"].split()) / 3 if s["line"] else 1.0)
    k, t, out = seconds / sum(weight), 0.0, []
    for w in weight:
        out.append((round(t * 2) / 2, round((t + w * k) * 2) / 2))
        t += w * k
    return out


def bare(name):
    return re.sub(r"^(the|a|an) ", "", str(name or "").strip(), flags=re.I)


def called(a, who):
    """The name of a speaker: a saved character or one of the others."""
    people = cast.people()
    return people[who]["name"] if who in a["characters"] else "The " + who


def wish():
    """The user's newest message, from the conversation that was saved last. (text, how often he has written there)"""
    try:
        d = os.path.join(bridge.HERE, "chats")
        f = max((os.path.join(d, x) for x in os.listdir(d) if x.endswith(".json")), key=os.path.getmtime)
        with open(f, encoding="utf-8") as h:
            said = [str(m.get("content") or "") for m in json.load(h)["messages"] if m.get("role") == "user"]
        return said[-1], f"{f}{len(said)}"
    except (OSError, ValueError, KeyError, IndexError):
        return "", ""


def dot(t):
    t = re.sub(r"\s+", " ", str(t or "")).strip()
    return t if not t or t[-1] in ".!?\"" else t + "."


def lens(s, first):
    kind = {"close-up": "close-up", "medium": "medium shot", "wide": "wide shot that shows everybody completely"}[s["camera"]]
    view = {"low": ", from low near the ground looking up", "high": ", from above looking down"}.get(s.get("angle"), "")
    return f"A {kind}{view}. " if first else f"Hard cut to a {kind}{view}. "


def prompt(a, refs):
    """The order of the official guide: references, overview, who is there, space, timeline, sound, look, continuity. refs is filled with (kind, file)."""
    people, chars, shots, T = cast.people(), a["characters"], a["shots"], a["seconds"]
    notes, voices, n = [], [], 0
    if not a["start_picture"]:
        for cid in chars:
            c, n = people[cid], n + 1
            refs.append(("image", cast.ref(c, a["style"], bridge.INPUT)))
            sheet = (c.get("sheet") or {}).get(a["style"])
            notes.append(f"@Image{n}: {c['name']}. {dot(cast.look(c, a['style'], True))} Keep {cast.keep(c)}. " + ("The picture shows the same single character from several sides. Leave out its layout, its poses and its background." if sheet else "If the picture shows several views, they are all the same one person. Leave out the layout, the pose and the background."))
        if a["prop"] != "none":
            c, n = cast.things()[a["prop"]], n + 1
            refs.append(("image", cast.ref(c, a["style"], bridge.INPUT)))
            notes.append(f"@Image{n}: {c['name']}. {dot(cast.look(c, a['style'], True))} Keep its shape, size and material. " + ("Draw it in the same style as the people, with the same lines and shading, not as a photograph. " if a["style"] == "anime" and not c.get("anime") else "") + "Leave out the background.")
    speak = [c for c in chars if any(s["line"] and s["speaker"] == c for s in shots)]
    for c in speak:
        f = voice_file(c) if len(voices) < 2 else ""
        if f:
            voices.append(c)
            refs.append(("audio", f))
            notes.append(f"@Audio{len(voices)}: the voice of {people[c]['name']}. Use only the sound of this voice, its pitch, tone and accent, for all lines of {people[c]['name']}. Do not repeat the words of the recording.")
    if a["start_picture"]:
        notes.append("The first frame is given. Keep its people, faces, clothes, place, light and framing, and go on from there.")
    photo, tall = a["style"] == "photo", a.get("tall")
    who = [f"{people[c]['name']} speaks with {people[c].get('voice') or 'a natural voice'}." for c in speak]
    who += [f"The {o['name']}: {dot(o['look'])}" + (f" Speaks with {o.get('voice') or 'a voice that fits this body'}, clearly different from every other voice." if any(s["line"] and s["speaker"] == o["name"] for s in shots) else "") for o in a["others"]]
    out = [("Reference notes\n" + "\n".join(notes)) if notes else "",
           f"Overview\nGenerate a {T}-second " + ("realistic live-action film" if photo else "2D-animated Japanese anime film of the highest quality, drawn by hand, with clean dark outlines of changing thickness, layered cel shading with a warm light side and a cool shadow side, a thin rim light and richly painted backgrounds") + f" in {'portrait 9:16' if tall else 'landscape 16:9'} with {len(shots)} shot{'s' if len(shots) > 1 else ''}. "
           + dot(a["story"]) + " The first frame is already in motion.",
           ("Subjects\n" + "\n".join(who)) if who else "", "Space\n" + dot(a["place"])]
    line, heard = [], []
    for i, (s, (b, e)) in enumerate(zip(shots, times(shots, T)), 1):
        text = f"{b:.1f}-{e:.1f} seconds, shot {i}\n" + lens(s, i == 1) + dot(s["action"])
        if s["line"]:
            text += f" {called(a, s['speaker'])} says" + (f", {s['emotion'].rstrip('.')}" if s["emotion"] else "") + f": \"{s['line']}\""
            heard.append(f"{called(a, s['speaker'])}'s line at about {b + (0.6 if e - b > 2 else 0.2):.1f} seconds, close and clear.")
            if len(chars) + len(a["others"]) > 1:
                text += " Nobody else speaks and their lips stay closed."
        text += " " + bridge.MOVES[s.get("move") or ("push in" if s["camera"] == "close-up" else "still")]
        if s["ends"]:
            text += " At the end: " + dot(s["ends"])
        if s["sound"]:
            heard.append(f"At about {(b + e) / 2:.1f} seconds: {dot(s['sound'])}")
        line.append(text)
    out.append("Shot-by-shot timeline\n" + "\n\n".join(line))
    out.append("Sound\n" + dot(a["sound"] or "Quiet natural sound of the place") + (" " + " ".join(heard) if heard else "") + (" Music: " + dot(a["music"]) if a["music"] else " No music."))
    out.append("Visual requirements\n" + ("Real skin with fine pores, natural matte skin, real fabric, metal and stone, one clear main light. Motion blur only on fast movements. " if photo else "The same line work, shading and colours in every shot. Detailed eyes with a clear iris and highlight, single strands and folds are drawn, hair and clothes move with their own weight. The background has depth: near, middle and far. ") + "Faces, hands and feet stay clear and complete.")
    count = [f"exactly one {people[c]['name']}" for c in chars] + [f"exactly one {o['name']}" for o in a["others"] if o["one"]]
    cuts = [f"{x[0]:g}" for x in times(shots, T)[1:]]
    out.append(f"Continuity\nThe whole duration is {T} seconds" + (f" with cuts at {', '.join(cuts)} seconds" if cuts else " in one shot without a cut") + "." + (f" There is {', '.join(count)} in the whole video." if count else "")
               + " The same faces, hair, clothes and things in every shot, and everybody stays on the same side of the picture. Nobody looks into the camera. No subtitles, no on-screen text.")
    return "\n\n".join(x for x in out if x)


# ---------- the ComfyUI graph ----------
def named(info, node, field, *starts):
    """The exact name in the node's own list."""
    got, stack = [], [info.get(node, {}).get("input", {}).get("required", {}).get(field) or info.get(node, {}).get("input", {}).get("optional", {}).get(field)]
    while stack:
        x = stack.pop(0)
        if isinstance(x, str):
            got.append(x)
        elif isinstance(x, (list, tuple)):
            stack += list(x)
        elif isinstance(x, dict):
            stack += list(x.values())
    for s in starts:
        for g in got:
            if os.path.basename(g.replace("\\", "/")).lower() == s.lower():
                return g
    raise KeyError(starts[0])


def graph(a, prefix, info):
    refs = []
    text = prompt(a, refs)
    w, h, _ = size_for(a["seconds"], a.get("tall"))
    steps = 6 if a.get("quality") == "ultra" else 8
    vae = ["vae", 0]
    g = {"load": {"class_type": "MAGI2HomeLoadModel", "inputs": {"experts": named(info, "MAGI2HomeLoadModel", "experts", EXPERTS, "magi2_1-2-4bit.safetensors"), "trunk": "auto", "ram_gb": 0, "trunk_layers": -1, "card_gb": -1.0, "ssd_gb_s": 0.0,
                  "read_ahead": "auto", "retries": 3, "unload_models": True, "self_test": True, "keep_timings": True, "keep_free_gb": 1.0, "min_bits": "auto", "piece_tokens": 0, "waiting_tokens": -1, "trunk_from_ssd": "auto"}},
         "text": {"class_type": "MAGI2HomeTextEncode", "inputs": {"text_encoder": named(info, "MAGI2HomeTextEncode", "text_encoder", TEXT), "prompt": text}},
         "size": {"class_type": "MAGI2HomeEmptyLatent", "inputs": {"width": w, "height": h, "seconds": float(a["seconds"]), "fps": FPS, "frame_fit": "crop", "batch_size": 1}},
         "vae": {"class_type": "VAELoader", "inputs": {"vae_name": named(info, "VAELoader", "vae_name", *VAES)}},
         "lora": {"class_type": "MAGI2HomeLoadLoRA", "inputs": {"model": ["load", 0], "lora_name": named(info, "MAGI2HomeLoadLoRA", "lora_name", LORA), "strength_model": 0.8, "skip_layers": "0,1"}},
         "run": {"class_type": "MAGI2HomeKSamplerAdvanced", "inputs": {"model": ["lora", 0], "add_noise": "enable", "noise_seed": random.randint(1, 2 ** 40), "steps": steps, "cfg": 1.0, "sampler_name": "euler", "scheduler": "simple", "positive": ["text", 0],
                 "latent_image": ["size", 0], "start_at_step": 0, "end_at_step": 10000, "return_with_leftover_noise": "disable", "quality": "balanced", "bits": f"2.25*{steps}" if a.get("quality") == "best" and finest() else "auto", "video_shift": 7.0, "audio_shift": 3.0}},
         "out": {"class_type": "MAGI2HomeDecode", "inputs": {"samples": ["run", 0], "vae": vae, "video": "all", "drop_last_frames": True}},
         "vid": {"class_type": "CreateVideo", "inputs": {"images": ["out", 0], "fps": ["out", 2], "audio": ["out", 1]}},
         "save": {"class_type": "SaveVideo", "inputs": {"video": ["vid", 0], "filename_prefix": prefix, "format": "mp4", "format.codec": "h264", "format.codec.encoding": "re-encode", "format.codec.encoding.crf": 12.0}}}
    if w * h > 640 * 384 and a.get("quality") != "best":  # the first steps at a smaller size, only for the larger clips
        g["small1"] = {"class_type": "MAGI2HomeSmallSteps", "inputs": {"model": ["lora", 0], "vae": vae, "small_steps": 1, "scale": 0.6}}
        g["small2"] = {"class_type": "MAGI2HomeSmallSteps", "inputs": {"model": ["small1", 0], "vae": vae, "small_steps": steps - 2, "scale": 0.75}}
        g["run"]["inputs"]["model"] = ["small2", 0]
    elif a["seconds"] > 10 and a.get("quality") != "best":  # long clips: all steps but two at three quarters of the size, 10 instead of 14 minutes for 30 seconds
        g["small1"] = {"class_type": "MAGI2HomeSmallSteps", "inputs": {"model": ["lora", 0], "vae": vae, "small_steps": steps - 2, "scale": 0.75}}
        g["run"]["inputs"]["model"] = ["small1", 0]
    if a["start_picture"]:
        name = "studio/magi_" + hashlib.sha1(a["start_picture"].encode()).hexdigest()[:12] + ".png"
        os.makedirs(os.path.join(bridge.INPUT, "studio"), exist_ok=True)
        shutil.copyfile(a["start_picture"], os.path.join(bridge.INPUT, name))
        g["size"]["inputs"].update(first_frame=cast.load(g, "first", name), vae=vae)
    last = None
    for i, (kind, f) in enumerate(refs):
        x = {"fps": FPS, "video_sound": False, "too_long": "cut" if "cut" in json.dumps(info.get("MAGI2HomeReference", {})) else "stop"}
        if kind == "image":
            x["image"] = cast.load(g, f"pic{i}", f)
        else:
            to = "studio/voice_" + os.path.splitext(os.path.basename(f))[0] + ".wav"
            os.makedirs(os.path.join(bridge.INPUT, "studio"), exist_ok=True)
            subprocess.run([engine.ffmpeg(), "-v", "error", "-y", "-i", f, "-t", "9.9", "-ar", "48000", "-ac", "2", os.path.join(bridge.INPUT, to)], stdin=subprocess.DEVNULL, creationflags=bridge.NOWIN, check=True)
            g[f"snd{i}"] = {"class_type": "LoadAudio", "inputs": {"audio": to}}
            x["audio"] = [f"snd{i}", 0]
        if last:
            x["references"] = last
        g[f"ref{i}"] = {"class_type": "MAGI2HomeReference", "inputs": x}
        last = [f"ref{i}", 0]
    if last:
        g["refs"] = {"class_type": "MAGI2HomeEncodeReferences", "inputs": {"references": last, "vae": vae, "video_scale": 0.5, "image_scale": 0.5, "longest_side": 0, "video_fps": FPS, "image_fit": "pad", "loudest": -31.0}}
        g["text"]["inputs"]["references"] = last
        g["run"]["inputs"]["ref_latents"] = ["refs", 0]
    return g


# ---------- the order ----------
def text_(v, n=600):
    return re.sub(r"[<>\[\]@]+", " ", str(v or "")).strip()[:n]


SAID = {}


def order(a):
    """Checks the wish of the chat model and puts the clip into the queue."""
    chars = a.get("characters") or []
    chars = list(dict.fromkeys(str(c).lower() for c in ([chars] if isinstance(chars, str) else chars)))
    shots = a.get("shots") or []
    shots = [shots] if isinstance(shots, dict) else shots
    if not isinstance(shots, list) or not 1 <= len(shots) <= SHOTS or not all(isinstance(s, dict) for s in shots):
        return f"Give 1 to {SHOTS} shots.", True
    others = [o for o in (a.get("others") or []) if isinstance(o, dict) and text_(o.get("name")) and text_(o.get("look"))][:4]
    others = [{"name": bare(text_(o["name"], 60)), "look": text_(o["look"], 500), "voice": text_(o.get("voice"), 160), "one": o.get("many") is not True} for o in others]
    known = {o["name"].lower(): o["name"] for o in others}
    out = []
    for i, s in enumerate(shots, 1):
        try:
            sec = max(0.0, min(12.0, float(s.get("seconds") or 0)))
        except (TypeError, ValueError):
            sec = 0.0
        s = {k: text_(s.get(k), 900) for k in ("camera", "action", "speaker", "line", "emotion", "angle", "move", "ends", "sound")}
        s["seconds"] = sec
        s["angle"], s["move"] = s["angle"] if s["angle"] in bridge.ANGLES else "", s["move"] if s["move"] in bridge.MOVES else ""
        s["camera"], s["speaker"], s["line"] = s["camera"] or "medium", s["speaker"].lower() or "none", s["line"].strip(" \"'")
        if s["camera"] not in bridge.CAMERAS or len(s["action"]) < 15:
            return f"Shot {i}: camera must be one of {', '.join(bridge.CAMERAS)}, and action needs a full sentence.", True
        s["speaker"] = known.get(bare(s["speaker"]).lower(), s["speaker"])
        if s["line"] and s["speaker"] not in [*chars, *known.values()]:
            return f"Shot {i}: speaker must be somebody in the clip: {', '.join([*chars, *known.values()]) or 'nobody is there yet'}. Somebody who is not saved goes into 'others' first, with a look and a voice.", True
        out.append(s)
    try:
        sec = max(5, min(30, int(a.get("seconds") or 10)))
    except (TypeError, ValueError):
        sec = 10
    if len(out) > sec / 1.9:
        return f"Too many shots: {len(out)}. {sec} seconds hold at most {int(sec / 1.9)}.", True
    words = sum(len(s["line"].split()) for s in out)
    if words > sec * WPS:
        return f"Too many spoken words: {words}. {sec} seconds hold at most {int(sec * WPS)}. Shorten the lines, but keep every one that the user wrote himself.", True
    said, where = wish()
    if not words and TALK.search(said) and not MUTE.search(said) and SAID.get("where") != where:
        SAID["where"] = where  # only once for a message: perhaps the user meant something else
        return ("The user asked for speech and no shot has a line. Keep the story as it is and add the lines: speaker, line and emotion. Everybody can speak, also those in 'others'. "
                "If the user did not mean spoken lines, send the same order again."), True
    args = {"model": "magi2", "place": text_(a.get("place")), "story": text_(a.get("story")), "characters": chars, "shots": out, "prop": a.get("prop") or "none",
            "others": others,
            "sound": text_(a.get("sound")), "music": text_(a.get("music")), "style": a.get("style") or "photo", "seconds": sec, "start_picture": "", "film": "", "starts": "", "one_take": len(out) == 1, "lora": None,
            "tall": str(a.get("shape") or "") == "tall", "quality": a["quality"] if a.get("quality") in ("ultra", "fast", "best") else ext.settings()["quality"]}
    if len(args["place"]) < 10:
        return "Describe the place in one or two English sentences.", True
    said = json.dumps(args)
    if BLOCKED.search(said):
        return "MAGI-2 clips are never sexual and never show minors. Change the scene.", True
    if bad := bridge.rules.forbidden(args["place"], out, args["sound"], args["music"]):
        return bad, True
    for value, allowed, name in ([(c, cast.people(), "character") for c in chars] + [(args["prop"], ["none", *cast.things()], "prop"), (args["style"], ["photo", "anime"], "style")]):
        if value not in allowed:
            return f"Unknown {name} '{value}'. Use one of: {', '.join(allowed)}. Somebody who is not saved goes into 'others'.", True
    if a.get("start_picture"):
        f = bridge.find(str(a["start_picture"]), (".png",))
        if not f:
            return "start_picture was not found. Use the name of a finished PNG picture from image_status.", True
        if os.path.dirname(f) == bridge.PICS and bridge.see(f, "Is this a real photograph of a real, ordinary person, and not a drawing, a render or a fantasy character? Answer with one word, YES or NO.").upper().startswith("YES"):
            return "This looks like a photo of a real person. Clips are only made from drawings and invented characters.", True
        args["start_picture"] = f
    with bridge.LOCK:
        jobs = bridge.load()
        num = max([j["job"] for j in jobs], default=0) + 1
        jobs.append({"id": f"{num}-1", "job": num, "kind": "video", "state": "waiting", "look_from": "", "args": args, "film": "", "scene": 0, "after": "", "time": time.strftime("%H:%M")})
        bridge.save(jobs)
    w, h, m = size_for(sec, args["tall"])
    return (f"Clip job {num} saved for MAGI-2: {sec} seconds, {len(out)} shots, {w}x{h}. It starts by itself in a few seconds, when you stop talking, and takes about {m} minutes on a card with 16 GB. "
            "While it is made you cannot answer, so finish your message."), False


RULES = ("One MAGI-2 clip is a whole little story of 5 to 30 seconds with up to 10 shots and hard cuts, so a wish of up to 30 seconds is ONE call without plan_film. About 2.5 to 4 seconds per shot. "
         "'story' says in 2 sentences what happens and how it ends. People and beings who are not saved go into 'others' with a fixed look and a voice, and they can speak too. "
         "THE IDEA OF THE USER LEADS: everything the user said is in the order, nothing is swapped or left out, and you invent only what is still open.")


def chosen():
    return ext.settings().get("engine") == "magi" and ready()


def wants(a):
    if any(str(a.get(k) or "").strip() for k in ("film", "short", "continue_job")) or a.get("loop") is True:
        return False
    return ready() and (a.get("model") == "magi2" or chosen() and a.get("model") != "h3")


def install():
    tools0, make0, build0, guide0, update0, skill0 = bridge.tools, bridge.CALLS["make_video"], bridge.build_video, bridge.CALLS["video_guide"], bridge.update, ext.skill_now
    read0 = ext.read_skill

    def tools():
        t = tools0()
        if not ready():
            return t
        for x in t:
            if x["name"] != "make_video":
                continue
            p = x["inputSchema"]["properties"]
            p["model"] = {"type": "string", "enum": ["h3", "magi2"], "description": "Leave it out: the user has chosen it in the window. Set it only if the user names a model in words."}
            only = "Only for MAGI-2: "
            p["story"] = {"type": "string", "description": only + "in English, 2 sentences: what happens from beginning to end, and how it ends."}
            p["others"] = {"type": "array", "maxItems": 4, "description": only + "people, monsters or machines that are not saved.", "items": {"type": "object", "properties": {
                "name": {"type": "string", "description": "For example 'the stone giant'."}, "look": {"type": "string", "description": "Size, material, colours, clothes, weapon and how it moves."},
                "voice": {"type": "string", "description": "How this one sounds, for example 'a very deep slow voice like grinding stone'. Needed if it speaks."}, "many": {"type": "boolean", "description": "true for a group."}}, "required": ["name", "look"]}}
            p["shape"] = {"type": "string", "enum": ["wide", "tall"], "description": only + "tall only for Shorts, TikTok and Reels."}
            s = p["shots"]["items"]["properties"]
            s["line"] = {**s.get("line", {"type": "string"}), "description": "The spoken words, in English unless the user asks for another spoken language."}
            s["speaker"] = {"type": "string", "description": "Who says the line: 'none', the id of a saved character, or for MAGI-2 also the name of somebody in 'others'."}
            s["ends"] = {"type": "string", "description": only + "the last picture of the shot: who stands where, holds what, what is broken. The next shot begins there."}
            s["sound"] = {"type": "string", "description": only + "the one important sound of this shot."}
            s["seconds"] = {"type": "number", "description": only + "how long the shot is, 2 to 6."}
            p["shots"]["maxItems"], p["seconds"]["maximum"] = SHOTS, 30
            p["shots"]["description"] += " H3 takes at most 3, MAGI-2 up to 10."
            p["seconds"]["description"] = "H3: 5 to 10. MAGI-2: 5 to 30."
            if chosen():
                x["description"] = "Make one clip of 5 to 30 seconds with sound and speech. THE USER HAS CHOSEN MAGI-2 FOR CLIPS. " + RULES + " Films longer than 30 seconds, funny shorts and endless clips are still made with H3."
        return t

    def make_video(a):
        a = dict(a)
        if wants(a):
            return order(a)
        if a.pop("model", None) == "magi2":
            return ("MAGI-2 is not installed. Tell the user: Settings, Setup, MAGI-2." if not ready() else "MAGI-2 makes single clips. For a film, a short, a loop or a clip that goes on leave out 'model'."), True
        for s in a.get("shots") or []:
            if isinstance(s, dict) and s.get("ends"):
                s["action"] = dot(s.get("action")) + " At the end " + str(s["ends"])
        return make0(a)

    def build_video(a, prefix, *more, **named_):
        if a.get("model") != "magi2":
            return build0(a, prefix, *more, **named_)
        fresh()
        return graph(a, prefix, bridge.http("/object_info"))

    def update(jid, **kw):
        if kw.get("state") in ("done", "failed", "cancelled"):
            j = next((j for j in bridge.load() if j["id"] == jid), None)
            if j and (j.get("args") or {}).get("model") == "magi2" and j["state"] == "sent":
                engine.stop_comfy()  # gives back all the memory that is locked for the card
                if kw["state"] == "done":
                    for f in kw.get("files") or []:
                        smooth(os.path.join(bridge.VIDDIR, "job%03d" % j["job"], f))
        return update0(jid, **kw)

    def video_guide(a):
        text, bad = guide0(a)
        return (ext.read_skill({"name": "magi2"})[0] if chosen() and any(s["id"] == "magi2" and s["on"] for s in ext.skills()) else text), bad

    def read_skill(a, dice=None):
        text, bad = read0(a, dice)
        if not bad and chosen() and str(a.get("name", "")).strip().lstrip("/") in ("fights", "story", "voice", "camera", "continuity"):
            text = "[Written for H3. For MAGI-2 take only ideas from it. Length, number of shots and form come from the skill magi2.]\n" + text
        return text, bad

    def skill_now(asked):
        if chosen() and ASKS.search(asked) and any(s["id"] == "magi2" and s["on"] for s in ext.skills()):
            return ("\n\n[Skill for this request. It is open already, do not call read_skill for it. Follow it.]\n" + ext.read_skill({"name": "magi2"}, asked)[0] + "\n[End of the skill. The request of the user stands above it.]")
        return skill0(asked)

    bridge.tools, bridge.build_video, bridge.update, ext.skill_now, ext.read_skill = tools, build_video, update, skill_now, read_skill
    bridge.CALLS.update(make_video=make_video, video_guide=video_guide)


def fresh():
    """MAGI-2 needs nearly all the memory, so it begins in a ComfyUI that has not made anything yet."""
    try:
        used = bool(bridge.http("/history"))
    except (OSError, ValueError):
        used = True
    if used and engine.comfy_running():
        engine.stop_comfy()
        time.sleep(2)
        for _ in range(60):
            if engine.ensure_comfy():
                return
            time.sleep(2)
        raise OSError("ComfyUI")
    if used:  # a ComfyUI that the user started himself is not closed
        import urllib.request
        urllib.request.urlopen(urllib.request.Request(brain.COMFY + "/free", data=b'{"unload_models": true, "free_memory": true}', headers={"Content-Type": "application/json"}), timeout=20).read()
        time.sleep(3)


def smooth(path):
    """24 frames per second and, where NVIDIA's upscaler is installed, a larger picture. If anything goes wrong, the clip stays as the model made it."""
    out, d = path + ".new.mp4", engine.comfy_dir()
    try:
        r = subprocess.run([os.path.join(d, "python_embeded", "python.exe"), "-s", os.path.join(bridge.HERE, "lib", "magi_finish.py"), os.path.join(d, "ComfyUI"), engine.ffmpeg(), os.path.join(engine.models_dir(), "frame_interpolation", SMOOTH), path, out],
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900, creationflags=bridge.NOWIN)
        if r.returncode == 0 and os.path.getsize(out) > 50_000:
            os.replace(out, path)
            return True
        bridge.log("magi finish:", (r.stdout + r.stderr)[-600:])
    except (OSError, subprocess.SubprocessError) as e:
        bridge.log("magi finish:", e)
    if os.path.isfile(out):
        os.remove(out)
    return False
