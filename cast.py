"""The user's own characters and things, and the ComfyUI graphs. Only nodes that ship with ComfyUI are used."""
import glob, json, os, random, re, shutil, struct, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
DIR = os.path.join(HERE, "characters")
FILE = os.path.join(DIR, "characters.json")
LOCK = threading.RLock()


def all_():
    try:
        with open(FILE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def save(items):
    with LOCK:
        os.makedirs(DIR, exist_ok=True)
        with open(FILE + ".tmp", "w", encoding="utf-8") as f:
            json.dump(items, f, ensure_ascii=False, indent=1)
        os.replace(FILE + ".tmp", FILE)


def people():
    return {c["id"]: c for c in all_() if c["kind"] == "person"}


def things():
    return {c["id"]: c for c in all_() if c["kind"] == "thing"}


def line(v, n):
    return re.sub(r"[<>\[\]\s]+", " ", str(v or "")).strip()[:n]


def put(a, pic_path=None):
    """Adds or changes a character. pic_path is a PNG that the user has sent."""
    name = re.sub(r"[^\w '-]+", "", str(a.get("name") or "")).strip()[:30]
    kind = "thing" if a.get("kind") == "thing" else "person"
    if not name or not re.match(r"[A-Za-z]", name):
        raise ValueError("Дай име на латиница.")
    cid = a.get("id") or re.sub(r"\W+", "_", name.lower()).strip("_")
    with LOCK:
        items = all_()
        old = next((c for c in items if c["id"] == cid), None)
        if not a.get("id") and old:
            raise ValueError("Вече има герой с това име.")
        c = dict(old or {"id": cid, "kind": kind, "photo": "", "anime": "", "keep": "", "rules": ""})
        c.update(name=name, look=line(a.get("look"), 500), voice=line(a.get("voice"), 160))
        if not c["look"]:
            raise ValueError("Опиши как изглежда.")
        if "rules" in a:
            c["rules"] = line(a["rules"], 400)
        if pic_path:
            style = "anime" if a.get("style") == "anime" else "photo"
            f = f"{cid}_{style}_{int(time.time())}.png"
            os.makedirs(DIR, exist_ok=True)
            shutil.copyfile(pic_path, os.path.join(DIR, f))
            c[style] = f
            c["sheet"] = {**(c.get("sheet") or {}), style: a.get("sheet") is True}
            if a.get("sheet") is True:
                c.update({k: a[k] for k in ("look_anime", "keep") if k in a})
        if not c["photo"] and not c["anime"]:
            raise ValueError("Добави снимка на героя.")
        save([x for x in items if x["id"] != cid] + [c] if not old else [c if x["id"] == cid else x for x in items])
    return cid


def remove(cid):
    with LOCK:
        items = all_()
        if cid not in [c["id"] for c in items]:
            raise ValueError("Няма такъв герой.")
        save([c for c in items if c["id"] != cid])  # the picture stays in the folder


def ref(c, style, inp):
    """Copies the reference picture for ComfyUI and returns its name there."""
    f = c[style] or c["photo"] or c["anime"]
    os.makedirs(os.path.join(inp, "studio"), exist_ok=True)
    dst = os.path.join(inp, "studio", f)
    if not os.path.isfile(dst):
        shutil.copyfile(os.path.join(DIR, f), dst)
    return "studio/" + f


def look(c, style, plain=False):
    text = (c.get("look_anime") if style == "anime" else "") or c["look"]
    # the reference is a character sheet: one being, seen three times
    return text if plain or not (c.get("sheet") or {}).get(style) else text.rstrip(". ") + ", one single " + ("person" if re.search(r"\b(man|woman|person|girl|boy|guy|lady)\b", text, re.I) else "character") + " in all three views"


def keep(c):
    return c.get("keep") or ("the face, hair, body and outfit" if c["kind"] == "person" else "its shape, colors and material")


def subjects(text, ids):
    """Writes <Subject N> in place of every name, also in 'Noira's sister' or 'her sister'."""
    if not ids:
        return text
    P = people()
    num = {P[i]["name"].lower(): n for n, i in enumerate(ids, 1)}
    names = "|".join(re.escape(P[i]["name"]) for i in sorted(ids, key=lambda i: -len(P[i]["name"])))
    return re.sub(rf"\b(?:(?:the|her|his|(?:{names})'s) )?({names})\b", lambda m: f"<Subject {num[m.group(1).lower()]}>", text, flags=re.I)


def load(g, key, name):
    g[key] = {"class_type": "LoadImage", "inputs": {"image": name}}
    return [key, 0]


OVERLAP = 39  # frames of the clip before that a continuing clip starts with
WEAK = 17  # with the protection of Geiru Context Suite: so many of them, the last and weakest, are left out of the clip before and made again
GUARD = ("NoiraH3StoredLatent", "H3ClownContextNoise", "H3ClownKeyframe", "GeiruKeystoneAttention")  # by Roycho: every part of a long clip is pulled back to the first frame of the first one


def shot_middles(a):
    """The middle of every shot in seconds, by the same timing as in the prompt."""
    w = [1.2 + len(s["line"].split()) / 2.2 for s in a["shots"]]
    out, t = [], 0.0
    for x in w:
        out.append(t + a["seconds"] * x / sum(w) / 2)
        t += a["seconds"] * x / sum(w)
    return out


def anchor_times(a, n, wide=False):
    """Up to n moments of a clip that show its look best: the closest shot and the widest, the widest first when only the place matters."""
    order = {"close-up": 0, "medium": 1, "wide": 2}
    mid = sorted(zip((order.get(s["camera"], 1) for s in a["shots"]), shot_middles(a)))
    best = [mid[0]] + ([mid[-1]] if len(mid) > 1 else [])
    return [t for _, t in (best[::-1] if wide else best)[:n]]


def anchor_words(n, number, same_place, saved=False):
    """What the prompt says about a frame from an earlier scene: definition and what is kept."""
    if saved:  # the people have their own pictures, only the place comes from the frame
        return (f"<Subject {n}> is the place in <Picture {number}>, an earlier frame of the same film: its walls, doors, windows, furniture, lamps, light and colours.",
                f"<Subject {n}> (appears in every shot): partially_preserved - the same room or landscape with the same things in the same places and the same light, seen from the camera of each shot below. The people, their poses and what they hold come only from the shots below. Nobody appears twice.")
    return (f"<Subject {n}> is the look of this film in <Picture {number}>, an earlier frame of the same film: the faces, hair, eyes, clothes, things" + (", place" if same_place else "") + " and colours.",
            f"<Subject {n}> (appears in every shot): partially_preserved - everybody and everything that appears again has exactly the same face, hair, eyes, clothes, shape and colours"
            + (" and the place is the same" if same_place else ", in a new place") + ", while the poses, actions and camera follow the shots below. Nobody appears twice.")


def image_graph(prompt, refs, shape, prefix, m, lora=None):
    g = {"size": {"class_type": "ResolutionSelector", "inputs": {"aspect_ratio": shape, "megapixels": 8.0, "multiple": 32}},
         "unet": {"class_type": "UNETLoader", "inputs": {"unet_name": m["image"], "weight_dtype": "default"}},
         "clip": {"class_type": "CLIPLoader", "inputs": {"clip_name": m["text"], "type": "minimax", "device": "default"}},
         "vae": {"class_type": "VAELoader", "inputs": {"vae_name": m["ivae"]}},
         "cond": {"class_type": "MiniMaxH3ImageConditioning", "inputs": {"prompt": prompt, "width": ["size", 0], "height": ["size", 1], "clip": ["clip", 0], "vae": ["vae", 0]}},
         "zero": {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["cond", 0]}},
         "run": {"class_type": "KSampler", "inputs": {"seed": random.randint(1, 2 ** 48), "steps": 6, "cfg": 1.0, "sampler_name": "lcm", "scheduler": "simple", "denoise": 1.0,
                 "model": ["unet", 0], "positive": ["cond", 0], "negative": ["zero", 0], "latent_image": ["cond", 1]}},
         "dec": {"class_type": "VAEDecode", "inputs": {"samples": ["run", 0], "vae": ["vae", 0]}},
         "save": {"class_type": "SaveImage", "inputs": {"filename_prefix": prefix, "images": ["dec", 0]}}}
    for i, r in enumerate(refs):
        g["cond"]["inputs"][f"images.image_{i}"] = load(g, f"pic{i}", r)
    if lora:
        g["style"] = {"class_type": "LoraLoaderModelOnly", "inputs": {"lora_name": lora["file"], "strength_model": lora["strength"], "model": ["unet", 0]}}
        g["run"]["inputs"]["model"] = ["style", 0]
    return g


def video_graph(prompt, refs, first, seconds, prefix, m, have, best=False, tail="", shape="16:9 (Widescreen)", lora=None, take=None):
    """take: {"keep": name} stores the clip for a later one, {"before", "first"} goes on from a stored one."""
    take = take or {}
    frames = 5 + 17 * round((seconds * 24 - 5 + (OVERLAP if tail or take.get("before") else 0)) / 17)
    import engine
    kind = engine.shape_of(m["video"])
    full, plain = not kind["pruned"], not kind["quant"]  # the full-size model uses the NoiraDEVIL loader where it is installed
    g = {"size": {"class_type": "ResolutionSelector", "inputs": {"aspect_ratio": shape, "megapixels": 1.0, "multiple": 32}},
         "unet": {"class_type": "NoiraDEVILH3CurveLoader", "inputs": {"unet_name": m["video"]}} if full and "NoiraDEVILH3CurveLoader" in have else
                 {"class_type": "UNETLoader", "inputs": {"unet_name": m["video"], "weight_dtype": "default"}},
         "att": {"class_type": "ModelAttentionBackend", "inputs": {"attention": "comfy kitchen attention", "model": ["unet", 0]}},
         "lora": {"class_type": "LoraLoaderModelOnly", "inputs": {"lora_name": m["turbo"], "strength_model": 1.0, "model": ["att", 0]}},
         "shift": {"class_type": "MiniMaxH3SigmaShift", "inputs": {"shift_video": 12.0, "shift_audio": 3.0, "model": ["lora", 0]}},
         "sparse": {"class_type": "BlockSparseAttention", "inputs": {"selection": "spark-attn", "selection.keep_percent": 20.0, "start_percent": 0.0, "end_percent": 1.0, "dense_blocks": "",
                    "min_tokens": 12288, "extra_tokens": 256, "sink_conditioning": "exact_kv_and_rows", "verbose": False, "model": ["shift", 0]}},
         "clip": {"class_type": "CLIPLoader", "inputs": {"clip_name": m["text"], "type": "minimax", "device": "default"}},
         "vvae": {"class_type": "VAELoader", "inputs": {"vae_name": m["vvae"]}},
         "avae": {"class_type": "VAELoader", "inputs": {"vae_name": m["avae"]}},
         "guide": {"class_type": "BasicGuider", "inputs": {"model": ["sparse", 0], "conditioning": ["cond", 0]}},
         "noise": {"class_type": "RandomNoise", "inputs": {"noise_seed": random.randint(1, 2 ** 40)}},
         "euler": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "euler"}},
         "sig": {"class_type": "ManualSigmas", "inputs": {"sigmas": "1.0, 0.96774, 0.9, 0.66667, 0"}},
         "run": {"class_type": "SamplerCustomAdvanced", "inputs": {"noise": ["noise", 0], "guider": ["guide", 0], "sampler": ["euler", 0], "sigmas": ["sig", 0], "latent_image": ["cond", 1]}},
         "sep": {"class_type": "LTXVSeparateAVLatent", "inputs": {"av_latent": ["run", 0]}},
         "pics": {"class_type": "VAEDecode", "inputs": {"samples": ["sep", 0], "vae": ["vvae", 0]}},
         "snd": {"class_type": "VAEDecodeAudio", "inputs": {"samples": ["sep", 1], "vae": ["avae", 0]}},
         "vid": {"class_type": "CreateVideo", "inputs": {"images": ["pics", 0], "fps": 24.0, "audio": ["snd", 0]}},
         "save": {"class_type": "SaveVideo", "inputs": {"video": ["vid", 0], "filename_prefix": prefix, "format": "mp4", "format.codec": "h264", "format.codec.encoding": "re-encode", "format.codec.encoding.crf": 16.0}}}
    if best:  # 50 steps without the turbo LoRA, with the user's own acceleration where it is installed
        del g["lora"], g["sparse"]
        g["shift"]["inputs"]["model"] = ["att", 0]
        last = ["shift", 0]
        chain = [("H3MemoryOptimization", {"fused_qkv": "auto", "mlp_memory": "auto", "chunk_rows": 4096, "preserve_precision": True, "precision_mode": "Preserve native", "qkv_streaming_mode": "Auto",
                                           "embedding_memory_mode": "Auto", "kitchen_v_memory_mode": "Standard"}),
                 ("H3SparseAttention", {"video_budget": 0.15, "denser_early_late_steps": True}),
                 ("NoiraDEVILH3HyperDriveV4" if plain or "NoiraDEVILH3HyperDriveV4Curve" not in have else "NoiraDEVILH3HyperDriveV4Curve", {"threshold": 0.15, "start_percent": 0.08, "end_percent": 0.92, "max_consecutive_hits": 4, "temporal_guard": True, "verbose": True})]
        if full and not plain:  # partly INT8: the normal loader, as in the NoiraDEVIL workflow for mixed models
            g["unet"] = {"class_type": "UNETLoader", "inputs": {"unet_name": m["video"], "weight_dtype": "default"}}
        if full and plain and "NoiraDEVILH3GroupReadAheadLoaderV105" in have:
            g["unet"] = {"class_type": "NoiraDEVILH3GroupReadAheadLoaderV105", "inputs": {"unet_name": m["video"], "weight_dtype": "default"}}
            g["rid"] = {"class_type": "NoiraDEVILH3AutoRunID", "inputs": {}}
            chain += [("NoiraDEVILH3AdaLNPinRetirementV75", {"mode": "release", "run_id": ["rid", 0]}), ("NoiraDEVILH3GroupReadAheadV105", {"enabled": True, "run_id": ["rid", 0]})]
        for i, (kind, values) in enumerate(chain):
            if kind in have:
                g[f"acc{i}"] = {"class_type": kind, "inputs": {**values, "model": last}}
                last = [f"acc{i}", 0]
        g["guide"]["inputs"]["model"] = last
        g["sig"] = {"class_type": "BasicScheduler", "inputs": {"scheduler": "simple", "steps": 50, "denoise": 1.0, "model": ["shift", 0]}}
    if lora:  # before the turbo LoRA and before every acceleration
        g["style"] = {"class_type": "LoraLoaderModelOnly", "inputs": {"lora_name": lora["file"], "strength_model": lora["strength"], "model": ["att", 0]}}
        g["shift" if best else "lora"]["inputs"]["model"] = ["style", 0]
    base = {"prompt": prompt, "width": ["size", 0], "height": ["size", 1], "length": frames, "clip": ["clip", 0], "vae": ["vvae", 0]}
    if first:
        g["cond"] = {"class_type": "MiniMaxH3ImageToVideo", "inputs": {**base, "first_frame": load(g, "first", first)}}
    else:
        g["cond"] = {"class_type": "MiniMaxH3ReferenceToVideo", "inputs": {**base, "ref_image_size": "match", "audio_vae": ["avae", 0]}}
        for i, r in enumerate(refs):
            g["cond"]["inputs"][f"ref_images.ref_image_{i}"] = load(g, f"pic{i}", r)
    if tail:  # the last frames and sound of the clip before are anchored at the start, the references stay
        g["old"] = {"class_type": "LoadVideo", "inputs": {"file": tail}}
        g["oldp"] = {"class_type": "GetVideoComponents", "inputs": {"video": ["old", 0]}}
        g["go_on"] = {"class_type": "MiniMaxH3AddGuide", "inputs": {"positive": ["cond", 0], "vae": ["vvae", 0], "audio_vae": ["avae", 0], "latent": ["cond", 1],
                      "image": ["oldp", 0], "audio": ["oldp", 1], "frame_idx": 0}}
        g["guide"]["inputs"]["conditioning"] = ["go_on", 0]
    if take.get("before"):  # straight from the model's own result, held at the light and contrast of the first clip
        g["long"] = {"class_type": "NoiraH3LongTake", "inputs": {"model": g["guide"]["inputs"]["model"], "latent": ["cond", 1], "before": take["before"], "first": take["first"], "held_steps": 12, "strength": 0.7}}
        g["guide"]["inputs"]["model"], g["run"]["inputs"]["latent_image"] = ["long", 0], ["long", 1]
        if take.get("guard"):
            g["long"]["inputs"].update(held_steps=7, drop_steps=5, sound_release=12)
            g["root"] = {"class_type": "NoiraH3StoredLatent", "inputs": {"name": take["first"]}}
            g["soft"] = {"class_type": "H3ClownContextNoise", "inputs": {"latent": ["long", 1], "enabled": True, "strength": 1.0, "fade": "linear", "skip_first": True, "model": ["long", 0]}}
            g["key"] = {"class_type": "H3ClownKeyframe", "inputs": {"latent": ["soft", 0], "enabled": True, "placement": "keystone front", "source_clip": 1, "keyframe": ["root", 0],
                        "latent_folder": "", "front_late_lock": 0, "back_late_lock": 0, "model": ["soft", 1]}}
            g["pull"] = {"class_type": "GeiruKeystoneAttention", "inputs": {"model": ["key", 1], "latent": ["key", 0], "balance": 10.0, "block_mode": "lighting blocks", "blocks": "31-33, 36-44, 47",
                         "head_chunks": 0, "enabled": True, "take_from": "context slice"}}
            g["guide"]["inputs"]["model"], g["run"]["inputs"]["latent_image"] = ["pull", 0], ["key", 0]
    if take.get("keep"):
        g["keep"] = {"class_type": "NoiraH3KeepLatent", "inputs": {"samples": ["run", 0], "name": take["keep"]}}
    if m["flow"]:
        g["flow"] = {"class_type": "OpticalFlowLoader", "inputs": {"model_name": m["flow"]}}
        g["calm"] = {"class_type": "VideoDeflicker", "inputs": {"strength": 0.7, "direction": "bidirectional", "threshold": 0.1, "optical_flow": ["flow", 0], "images": ["pics", 0]}}
        g["vid"]["inputs"]["images"] = ["calm", 0]
    return g
