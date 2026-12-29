"""Character sheets for any character, pictures in the highest quality and a richer anime look. It adds to bridge.py without changing it."""
import json
import os
import re
import shutil

import bridge
import cast

NEVER = re.compile(r"\b(nude|naked|nsfw|topless|porn\w*|sex(ual|y)?|erotic\w*|genital\w*|nipple\w*|lingerie|child(ren)?|kids?|teen\w*|underage|loli|minor)\b", re.I)
BIG = 16.0  # megapixels
FLAT = "one single finished 2D anime illustration with clean dark outlines and flat cel shading, not a reference sheet"
RICH = ("one single key visual of an expensive 2D anime film, drawn by hand: very thin fine dark lines with no thick outline around the figures, soft and hard cel shadows in several layers, glowing rim light along the hair and shoulders, realistic adult proportions, "
        "detailed eyes with several highlights, hair in many separate strands, folds and seams in the clothes, a richly painted background with depth and light in the air, not a reference sheet")
FLAT_END, RICH_END = "Clean consistent line work, hard-edged cel shadows, hand-painted background.", "Delicate line work, cinematic colour grading, strong contrast between light and shadow, every face and hand carefully finished. Not a comic book, not a cartoon with thick outlines."
VIEWS = {
    "person": "on the left <Subject 1> full body straight from the front, in the middle <Subject 1> full body straight from the back, on the right a large head and shoulders portrait of <Subject 1> straight from the front",
    "creature": "on the left the whole body of <Subject 1> from the front, in the middle the whole body of <Subject 1> straight from the back, on the right a large close view of the head of <Subject 1> from the front",
    "thing": "on the left the whole <Subject 1> from the front, in the middle the whole <Subject 1> from the back, on the right a large close view of its most important part from the front"}
STAND = {
    "person": "In both full-body views the same person stands upright with the arms relaxed a little away from the body, both hands open and visible, from the top of the head to the soles. Seen from behind, left and right are swapped: what is on the left side of the picture in the front view is on the right side in the back view. Prints, pictures, buttons and zips on the front of the clothes are only on the front: the back of the clothes is plain, unless the description says otherwise. The face is calm with closed lips.",
    "creature": "It stands still on the ground in a neutral pose, with every leg, arm, wing and tail visible and nothing cut off.",
    "thing": "It is complete and undamaged in every view, at the same size, and nothing is cut off."}


def tools():
    who = list(cast.people()) + list(cast.things())
    return [
        {"name": "make_character_sheet",
         "description": "Make a real character sheet for ANY character: from the front, from the back and the face close up, 16 megapixels. For a person, a monster, an animal, a robot or a thing; saved, from a picture the user sends, or completely new. Call it when the user asks for a character sheet or reference sheet, to make or remake a character, or to make a character more detailed or in better quality. Only invented characters, never a real person. Never use make_image for that.",
         "inputSchema": {"type": "object", "properties": {
             "character": {"type": "string", **({"enum": ["new", *who]} if who else {"enum": ["new"]}), "description": "A saved character, or new."},
             "name": {"type": "string", "description": "Only for a new one: its name in Latin letters. If the user gave none, choose a short fitting one."},
             "kind": {"type": "string", "enum": list(VIEWS), "description": "creature: a monster, an animal or a robot without a human body."},
             "look": {"type": "string", "description": "For a new one, in English, one phrase with all fixed features: 'The adult man with ...', 'The stone giant with ...'. Say on which side of the picture one-sided things are. For a saved one leave it empty."},
             "outfit": {"type": "string", "description": "In English, all clothes from top to shoes. For a saved character only if the user wants other clothes."},
             "picture": {"type": "string", "description": "When the user has sent a picture of the character: its file name, or 'latest'. Then look at it first and describe it in look."},
             "style": {"type": "string", "enum": ["photo", "anime"]},
             "more_detail": {"type": "boolean", "description": "true when the user wants it more detailed, sharper or in better quality, or when the given picture is small, simple or blurred. The character stays the same."},
             "count": {"type": "integer", "minimum": 1, "maximum": 4, "description": "How many versions to choose from. Usually 2."}},
             "required": ["character", "kind", "style"]}},
        {"name": "save_character_sheet",
         "description": "Keep one finished character sheet, so the character looks like that in every picture and clip from now on. Call it only after the user has chosen a version.",
         "inputSchema": {"type": "object", "properties": {
             "job": {"type": "integer", "description": "Job number of the sheet."}, "version": {"type": "integer", "minimum": 1, "maximum": 4, "description": "Which version the user chose."},
             "voice": {"type": "string", "description": "For a new character, in English, for example 'a warm deep male voice'."}}, "required": ["job", "version"]}}]


def prompt(s):
    """The text for one sheet. s: kind, style, look, outfit, pic (a reference picture is given)."""
    k, photo = s["kind"], s["style"] == "photo"
    look = s["look"].rstrip(". ")
    look = look[0].upper() + look[1:]
    p = [f"{look}, shown in <Picture 1>, is <Subject 1>." if s["pic"] else f"{look} is <Subject 1>."]
    paper = "one clean photographic reference sheet, real studio photographs on a plain mid-grey background" if photo else "one clean 2D anime model sheet on a plain light grey background"
    p.append(f"The target image is {paper}, with exactly three views of the same single {'character' if k != 'thing' else 'object'}, 1 row and 3 columns: {VIEWS[k]}.")
    if s["pic"]:
        what = {"person": "the face, age, hair, hair colours on their sides, eyes, body shape", "creature": "the shape, head, eyes, skin, colours and proportions", "thing": "the shape, colours, material and every detail"}[k]
        p.append(f"<Subject 1> is partially preserved; {what}{' and clothes' if k == 'person' and not s['outfit'] else ''} remain exactly, while the pose, light and background are new"
                 + (" and the clothes are replaced." if s["outfit"] else "."))
        if photo and s.get("drawn"):
            p.append("The drawing is turned into a real living " + ("person" if k == "person" else "being" if k == "creature" else "object") + " with the same features.")
    if s["pic"] and s.get("detail"):
        p.append("<Picture 1> is only a simple early version. <Subject 1> is the same one, now finished in far greater detail: " + {
            "person": "finely drawn eyes with iris and highlights, separate strands of hair, clear seams, stitching, buckles and folds, and the real structure of every fabric, leather and metal",
            "creature": "finely worked eyes, teeth and claws, and the clear structure of fur, scales, skin, stone, ice or metal over the whole body",
            "thing": "clear edges, joints, engravings, scratches and the real structure of every material"}[k] + ". Nothing is added that changes who or what it is, and the colours stay the same.")
    if s["outfit"]:
        p.append(f"<Subject 1> wears {s['outfit'].rstrip('. ')}.")
    p.append(STAND[k] + " All three views have the same colours, the same size of features and the same details.")
    p.append("The large close view fills the whole right third of the picture from the top edge to the bottom edge and is cut off only by the edges of the picture, never floating like a sticker.")
    if photo:
        p.append("Even soft studio light without coloured light. " + ("Matte natural skin with fine pores, natural proportions, two hands with five fingers each, real fabric. " if k == "person" else "Real surfaces and textures. ") + "85 mm lens, extremely sharp from edge to edge, natural colours.")
    else:
        p.append("The drawing quality of an expensive anime film: even light, very thin fine dark lines with no thick outline around the figure, cel shadows in several layers, realistic adult proportions, detailed eyes with several highlights, hair in separate strands, folds and seams in the clothes." if k == "person" else "The drawing quality of an expensive anime film: even light, very thin fine dark lines, cel shadows in several layers, clear surface details.")
    p.append("No other figures, no objects around, no letters, no labels, no lines between the views, no logo, no watermark.")
    return " ".join(p)


def make(a):
    a = {k: v for k, v in a.items() if v not in (None, "")}
    said = json.dumps(a, ensure_ascii=False)
    if NEVER.search(said) or getattr(bridge, "BLOCKED", NEVER).search(said):
        return "Characters must be adults and dressed. Change the description.", True
    cid, style = str(a.get("character") or "new").lower(), "anime" if a.get("style") == "anime" else "photo"
    saved = {**cast.people(), **cast.things()}
    kind = a.get("kind") if a.get("kind") in VIEWS else "person"
    s = {"kind": kind, "style": style, "outfit": cast.line(a.get("outfit"), 700), "pic": "", "drawn": False, "id": "", "name": "", "detail": a.get("more_detail") is True}
    if re.match(r"(no|none|without|bare)\b", s["outfit"], re.I):  # "no clothes" for an animal
        s["outfit"] = ""
    if cid in saved:
        c = saved[cid]
        s.update(id=cid, name=c["name"], look=cast.look(c, style, plain=True), pic=c[style] or c["photo"] or c["anime"], drawn=not c["photo"])
        if c["kind"] == "thing" and kind == "person":
            s["kind"] = "thing"
        if a.get("picture") and (f := bridge.find(str(a["picture"]), (".png",))):
            s.update(pic=f, drawn=False)
        if s["outfit"]:  # the old clothes are not described next to the new ones
            s["look"] = re.sub(r",? (?:and )?(?:wearing|dressed in|in a|in an) .*$", "", s["look"]) or s["look"]
    elif cid != "new":
        return f"There is no saved character '{cid}'. Use 'new' and give name and look.", True
    else:
        s["name"] = re.sub(r"[^\w '-]+", "", str(a.get("name") or "")).strip()[:30]
        s["look"] = cast.line(a.get("look"), 700)
        if not re.match(r"[A-Za-z]", s["name"]):
            return "A new character needs a name in Latin letters.", True
        if any(c["name"].lower() == s["name"].lower() for c in saved.values()):
            return f"'{s['name']}' is already saved. Use its id as 'character'.", True
        if len(s["look"]) < 15:
            return "Describe the new character in 'look': body, face, hair, eyes and everything that must stay the same.", True
        if a.get("picture"):
            f = bridge.find(str(a["picture"]), (".png",))
            if not f:
                return "The picture was not found. Ask the user to send it again, or leave 'picture' out.", True
            s["pic"] = f
    try:
        count = max(1, min(4, int(a.get("count") or 2)))
    except (TypeError, ValueError):
        count = 2
    with bridge.LOCK:
        jobs = bridge.load()
        num = max([j["job"] for j in jobs], default=0) + 1
        for i in range(count):
            jobs.append({"id": f"{num}-{i + 1}", "job": num, "state": "waiting", "time": bridge.time.strftime("%H:%M"),
                         "args": {"scene": f"Character sheet of {s['name']}", "characters": [s["id"]] if s["id"] else [], "prop": "none", "style": style, "shape": "wide", "lora": None, "sheet": s}})
        bridge.save(jobs)
    return (f"Job {num} saved: {count} character sheet(s) of {s['name']} with three views, 16 megapixels. It starts by itself when you stop talking and takes a few minutes for each. "
            f"NOTHING IS READY YET. Finish your message now: say that the sheets are being made and that the user can choose a version when they appear. Never say that they are done. Nothing is saved for the character yet. When the user has chosen, call save_character_sheet with job {num}."), False


def keep(a):
    try:
        num, v = int(a.get("job")), int(a.get("version") or 1)
    except (TypeError, ValueError):
        return "Give the job number and the version.", True
    j = next((j for j in bridge.load() if j["id"] == f"{num}-{v}" and (j.get("args") or {}).get("sheet")), None)
    if not j:
        return "There is no such character sheet. Look at image_status for the right job number.", True
    if j["state"] != "done" or not j.get("files"):
        return "This sheet is not finished yet.", True
    if NEVER.search(str(a.get("voice") or "")):
        return "Characters must be adults and dressed.", True
    s, path = j["args"]["sheet"], os.path.join(bridge.OUTDIR, j["files"][-1])
    old = {**cast.people(), **cast.things()}.get(s["id"] or re.sub(r"\W+", "_", s["name"].lower()).strip("_"))
    look = s["look"] + (f", wearing {s['outfit']}" if s["outfit"] else "")
    more = {"keep": ""} if s["outfit"] else {}  # "the face, hair, body and outfit": the old clothes are no longer named
    if old and s["style"] == "anime" and old.get("look_anime"):  # the realistic look has its own words
        more["look_anime"], look = look, old["look"]
    try:
        cid = cast.put({**more, "id": old["id"] if old else None, "name": old["name"] if old else s["name"], "kind": "thing" if s["kind"] == "thing" else "person", "look": look,
                        "voice": a.get("voice") or (old or {}).get("voice", ""), "style": s["style"], "sheet": True}, path)
    except (ValueError, OSError) as e:
        return str(e), True
    return f"Saved. '{cid}' now looks like this sheet in every {'anime picture and clip' if s['style'] == 'anime' else 'realistic picture and clip'}. The older picture stays on the disk.", False


def install():
    """Joins the new tools and the better pictures with the program."""
    tools0, build0, make0, guide0 = bridge.tools, bridge.build, bridge.CALLS["make_image"], bridge.CALLS["image_guide"]

    def all_tools():
        t = tools0()
        for x in t:
            if x["name"] == "make_image":
                x["description"] += " Not for character sheets."
                x["inputSchema"]["properties"]["quality"] = {"type": "string", "enum": ["normal", "best"], "description": "best: 16 megapixels, takes twice as long. Set it when the user asks for the highest quality, for many details, or for a wallpaper, poster or cover."}
        return t + tools()

    def build(a, prefix):
        s = a.get("sheet")
        if s:
            refs = []
            if s["pic"]:
                inp = os.path.join(bridge.INPUT, "studio")
                os.makedirs(inp, exist_ok=True)
                src = s["pic"] if os.path.isabs(s["pic"]) else os.path.join(cast.DIR, s["pic"])
                name = os.path.basename(src)
                if not os.path.isfile(os.path.join(inp, name)):
                    shutil.copyfile(src, os.path.join(inp, name))
                refs = ["studio/" + name]
            g = cast.image_graph(prompt(s), refs, bridge.SHAPES["wide"], prefix, bridge.files())
            g["size"]["inputs"]["megapixels"] = BIG
            return g
        g = build0(a, prefix)
        if a.get("quality") == "best":
            g["size"]["inputs"]["megapixels"] = BIG
        if a["style"] == "anime" and not a.get("lora"):
            c = g["cond"]["inputs"]
            c["prompt"] = c["prompt"].replace(FLAT, RICH).replace(FLAT_END, RICH_END)
        return g

    def make_image(a):
        if re.search(r"\b(character|reference|model|turnaround) ?sheet\b", str(a.get("scene")), re.I):
            return "Use make_character_sheet for a character sheet.", True
        with bridge.LOCK:
            before = {j["id"] for j in bridge.load()}
            text, bad = make0(a)
            if not bad and a.get("quality") == "best":
                jobs = bridge.load()
                for j in jobs:
                    if j["id"] not in before:
                        j["args"] = {**j["args"], "quality": "best"}
                bridge.save(jobs)
                text += " Quality: best, 16 megapixels."
        return text, bad

    def image_guide(a):
        text, bad = guide0(a)
        return text + ("\nFor a cool or impressive picture: nobody just stands and smiles. Catch the middle of an action (a leap, a turn, a drawn sword, wind in the hair and clothes), choose a low, high or tilted camera, "
                       "put something close to the camera and something far away, and give one strong light from the side or from behind. Set quality to best when the user asks for the best quality."), bad

    bridge.tools, bridge.build = all_tools, build
    bridge.CALLS.update(make_image=make_image, image_guide=image_guide, make_character_sheet=make, save_character_sheet=keep)
