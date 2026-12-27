"""Noira Agent Bridge: a small MCP (stdio) server that lets a local chat model make pictures and clips in ComfyUI and look at them.
Standard library only. It talks only to ComfyUI on this computer, and has no tool that deletes, moves or opens files."""
import base64, glob, json, os, random, re, shutil, struct, subprocess, sys, tempfile, threading, time, urllib.request, urllib.error, zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import brain
import cast
import check
import engine
import ext
import loras
import rules
import song
COMFY = brain.COMFY
OLLAMA = "http://127.0.0.1:11434"
OLLAMA_EXE = os.path.join(os.path.expanduser("~"), r"AppData\Local\Programs\Ollama\ollama.exe")
FILMDIR = os.path.join(HERE, "films")
PICS = os.path.join(HERE, "pictures")
ROOT = INPUT = OUTDIR = VIDDIR = ""
on_film = None  # the window sets this to announce a finished film


def place():
    """Where ComfyUI reads and writes. Called again after an installation."""
    global ROOT, INPUT, OUTDIR, VIDDIR
    ROOT = engine.comfy_root() or os.path.join(HERE, "engine", "ComfyUI_windows_portable", "ComfyUI")
    INPUT = os.path.join(ROOT, "input")
    OUTDIR, VIDDIR = os.path.join(ROOT, "output", "AGENT_IMAGES"), os.path.join(ROOT, "output", "AGENT_VIDEOS")


place()
NOWIN = 0x08000000
CAMERAS = {"close-up": "a close-up", "medium": "a medium shot", "wide": "a wide shot"}
MOVES = {"still": "The camera holds a static shot.", "push in": "The camera pushes in with small amplitude at slow speed.", "pull out": "The camera pulls out with small amplitude at slow speed.",
         "pan left": "The camera pans left with small amplitude at slow speed.", "pan right": "The camera pans right with small amplitude at slow speed.", "follow": "The camera moves along in a smooth tracking shot.",
         "arc": "The camera moves in a slow arc shot around them.", "shake": "The camera shakes slightly at the moment of the hit and is still again."}
ANGLES = {"eye": "", "low": " from a low angle near the ground, looking up", "high": " from a high angle, looking down"}
JOBS = os.path.join(HERE, "jobs.json")
LOCK = threading.RLock()

SHAPES = {"wide": "16:9 (Widescreen)", "tall": "9:16 (Portrait Widescreen)", "square": "1:1 (Square)"}
BLOCKED = re.compile(r"\b(nude|naked|nsfw|topless|porn\w*|sex(ual|y)?|erotic\w*|genital\w*|nipple\w*|lingerie|child(ren)?|kids?|teen\w*|underage|loli|minor)\b", re.I)

def names(kind=None):
    p = [c["name"] for c in cast.people().values()]
    return (p + ["Anna", "Mark"])[:2] if kind == "example" else p


def tools():
    """The tools with the user's present characters."""
    who, props = list(cast.people()), ["none", *cast.things()]
    call = "Call the characters by name: " + ", ".join(names()) + ". Do not describe their faces or hair." if who else "Describe the people fully, because there are no saved characters."
    chars = {"type": "array", "items": {"type": "string", **({"enum": who} if who else {})}, "description": "Which saved characters appear. Empty for none."}
    prop = {"type": "string", "enum": props, "description": "A saved thing, only if the scene needs it."}
    style = {"type": "string", "enum": ["photo", "anime"]}
    known = [x["name"] for x in loras.all_() if x["set"]]
    lora = {"lora": {"type": "string", "enum": ["none", *known], "description": "Leave it out: the user has chosen the LoRA in the window. Set it only if the user names a LoRA in words. Never write its trigger words, the program adds them."}} if known else {}
    return [
        {"name": "make_image",
         "description": "Make pictures. Call it when the user asks for a picture. You only describe the scene; the looks of saved characters are added automatically. It works in the background.",
         "inputSchema": {"type": "object", "properties": {
             "scene": {"type": "string", "description": "In English, 2 to 5 full sentences: where it is, what each character does, pose, light, camera distance and mood. " + call},
             "characters": chars, "prop": prop, "style": style, "shape": {"type": "string", "enum": list(SHAPES)},
             **lora, "count": {"type": "integer", "minimum": 1, "maximum": 4, "description": "How many versions."}},
             "required": ["scene", "characters", "style"]}},
        {"name": "plan_film", "description": "Always the first step for a film or for a clip longer than 10 seconds. Saves the story, the places and the order of the scenes, so that nothing is forgotten between them. Then call make_video once for every scene.",
         "inputSchema": {"type": "object", "properties": {
             "title": {"type": "string"}, "shape": {"type": "string", "enum": ["wide", "tall"], "description": "tall only for Shorts, TikTok and Reels."},
             "want": {"type": "string", "description": "What the main character wants."}, "obstacle": {"type": "string", "description": "What stands in the way."}, "ending": {"type": "string", "description": "How the last scene answers the wish."},
             "one_take": {"type": "boolean", "description": "true only if the user asks in words for one shot without cuts: one place, every scene goes on from the one before. Otherwise leave it out, the user has chosen it in the window."},
             "places": {"type": "array", "items": {"type": "object", "properties": {"id": {"type": "string"}, "text": {"type": "string", "description": "In English, 1 or 2 sentences: the place, the time of day, one main light and the big things that stand there."}}, "required": ["id", "text"]}},
             "scenes": {"type": "array", "minItems": 2, "maxItems": 12, "items": {"type": "object", "properties": {
                 "place": {"type": "string", "description": "id of a place"}, "starts": {"type": "string", "description": "Who is where and holds what at the start. The same as the end of the scene before, unless time has passed."},
                 "happens": {"type": "string", "description": "The one event, and why it follows from the scene before."}, "ends": {"type": "string", "description": "Who is where and holds what at the end."},
                 "continues": {"type": "boolean", "description": "True when it goes on without a break from the scene before: same place and moment."}}, "required": ["place", "starts", "happens", "ends"]}}},
             "required": ["title", "want", "obstacle", "ending", "places", "scenes"]}},
        {"name": "plan_short", "description": "Always the first step for a funny vertical clip for YouTube Shorts, TikTok or Instagram Reels. Read shorts_guide first. Saves the joke and the text for the post. Then call make_video once with this title in 'short'.",
         "inputSchema": {"type": "object", "properties": {
             "title": {"type": "string", "description": "Title of the post, at most 60 characters."},
             "hook": {"type": "string", "description": "In English: the odd thing the viewer sees in the very first second."},
             "expect": {"type": "string", "description": "What the viewer then expects to happen."},
             "twist": {"type": "string", "description": "What happens instead. One thing that can be seen."},
             "ending": {"type": "string", "description": "The last second: a serious face or a picture that leads back to the start."},
             "caption": {"type": "string", "description": "One short sentence or question for the post."},
             "hashtags": {"type": "array", "minItems": 3, "maxItems": 5, "items": {"type": "string"}}}, "required": ["title", "hook", "expect", "twist", "ending", "caption", "hashtags"]}},
        {"name": "shorts_guide", "description": "Rules for a funny vertical short.", "inputSchema": {"type": "object", "properties": {}}},
        {"name": "make_video",
         "description": "Make one clip of 5 to 10 seconds with sound and speech (about 6 minutes). For a film call plan_film first, then this once per scene, in order: the film is then joined by itself. Read video_guide first.",
         "inputSchema": {"type": "object", "properties": {
             "place": {"type": "string", "description": "In English, 1 or 2 sentences: the place, the time of day and one main light source."},
             "characters": chars,
             "shots": {"type": "array", "minItems": 1, "maxItems": 3, "description": "The shots in order.", "items": {"type": "object", "properties": {
                 "camera": {"type": "string", "enum": list(CAMERAS)},
                 "angle": {"type": "string", "enum": list(ANGLES)}, "move": {"type": "string", "enum": list(MOVES), "description": "The one movement of the camera in this shot."},
                 "action": {"type": "string", "description": "In English: who is left and right, one clear action and how it ends. " + call},
                 "speaker": {"type": "string", "enum": ["none", *who]},
                 "line": {"type": "string", "description": "The exact spoken words, at most 12. Empty if nobody speaks."},
                 "emotion": {"type": "string", "description": "How the line is said and what the face does, for example 'quietly, her eyes wet'."}},
                 "required": ["camera", "action"]}},
             "film": {"type": "string", "description": "Title from plan_film. Empty for a single clip."},
             "short": {"type": "string", "description": "Title from plan_short. The clip is then vertical."},
             "scene": {"type": "integer", "description": "Number of the scene in the plan. Its place and its continuing come from the plan."},
             "prop": prop,
             "sound": {"type": "string", "description": "One sentence about the real sounds in the place."},
             "music": {"type": "string", "description": "Empty for no music. Speech is cleaner without music."},
             "quality": {"type": "string", "enum": ["fast", "best"], "description": "Leave it out: the user has chosen it in the window. Set it only if the user asks for it in words: fast has 4 steps, best has 50 steps and takes several times longer."},
             **lora, "style": style, "seconds": {"type": "integer", "minimum": 5, "maximum": 10},
             "continue_job": {"type": "integer", "description": "Only when the user wants an older finished clip to go on: its job number."},
             "start_picture": {"type": "string", "description": "Optional file name of a finished wide picture. The clip then starts exactly from it."}},
             "required": ["place", "characters", "shots", "style"]}},
        {"name": "join_clips", "description": "Join finished clips into one film, in the given order. Not needed for scenes that were made with a film title.",
         "inputSchema": {"type": "object", "properties": {"jobs": {"type": "array", "items": {"type": "integer"}, "description": "Job numbers of the finished clips in order."}, "title": {"type": "string"}}, "required": ["jobs", "title"]}},
        {"name": "look_at", "description": "Look at a picture or a finished clip and answer a question about it. Use 'latest' for the newest picture the user sent, or a file name from a job.",
         "inputSchema": {"type": "object", "properties": {"file": {"type": "string"}, "question": {"type": "string", "description": "In English, what to check or describe."}}, "required": ["file", "question"]}},
        {"name": "add_character", "description": "Save a new character or thing from a picture the user sent, so it looks the same in every picture and clip. Only when the user asks for it.",
         "inputSchema": {"type": "object", "properties": {
             "name": {"type": "string", "description": "In Latin letters."}, "kind": {"type": "string", "enum": ["person", "thing"]},
             "picture": {"type": "string", "description": "File name of the picture, or 'latest'."}, "style": style,
             "look": {"type": "string", "description": "In English, one phrase with the fixed features, for example 'The adult woman with short silver hair, green eyes and a long red coat'."},
             "voice": {"type": "string", "description": "In English, for example 'a warm deep male voice'."}}, "required": ["name", "kind", "picture", "style", "look"]}},
        {"name": "video_guide", "description": "Rules and a good example for make_video.", "inputSchema": {"type": "object", "properties": {}}},
        {"name": "image_status", "description": "Say which picture, clip and film jobs are waiting, running or finished.", "inputSchema": {"type": "object", "properties": {}}},
        {"name": "image_guide", "description": "Short rules and a good example for the scene text. Read it once before the first make_image.", "inputSchema": {"type": "object", "properties": {}}},
    ]


GUIDE = """How to write a good scene (always in English):
1. Start with the place and time of day.
2. One clear action per character, with where the hands are.
3. Light: one main source, for example 'soft window light from the left'.
4. Camera: close-up, medium shot or full body, and the angle.
5. Full clothing if it differs from the usual outfit. Otherwise do not mention clothes.
6. Say what is there. Do not list what should be missing.
Rules: One of each character. For photos use calm, natural words, not 'epic', 'glowing' or 'dramatic'.
Example: 'A quiet harbor pier at sunset after rain. AAA sits on a wooden crate with both elbows on the knees and looks out at the water, while BBB stands beside with relaxed arms and smiles. Soft orange light from the low sun on the left, wet planks reflecting the sky. Medium shot at eye level, 50 mm lens.'"""

VGUIDE = """How to make a good clip:
1. One clip = one place and one moment, 1 to 3 shots. For a film call plan_film first, then make_video once per scene.
2. One action per shot, and say how it ends. Say who is on the left and who is on the right, and keep the same sides in every shot.
3. Speech: about 2 words per second. 10 seconds hold at most 20 words in all. One speaker per shot.
4. Feelings are things the camera sees: wet eyes, a tight jaw, a trembling chin, a small smile. Not 'she is sad'.
5. The characters look at each other or at things, not into the camera.
6. One soft main light. No music when people speak.
7. Two shots of the same person need a different camera distance. If one stands and one sits, use wide, and whoever speaks has the face in the picture.
8. A film needs a story: someone wants something, something stands in the way, and the end answers it. Each scene starts where the last one ended: same place, clothes and light, unless the story moves.
9. Every scene happens because of the scene before it. A thing or a person may appear only if the viewer saw where it came from. The characters say in plain words what they want.
10. A clip longer than 10 seconds is a film of scenes of 10 seconds: 30 seconds are 3 scenes. If the moment goes on, the scene continues. Its first shot then keeps the camera, the places and the poses of the last shot before it, goes on with the same movement, and nobody speaks in its first second. After two continuing scenes in a row start a new camera set-up that does not continue.
11. A person or animal who is not saved gets ONE fixed look before the first scene: age, hair and its colour, eyes and their colour, clothes and their colours, one special mark, how big. Write exactly the same words for that look at their first action in EVERY scene, never other colours or clothes. An important thing keeps one size and colour in all scenes.
Example: place 'An old living room with dark wood walls at night, lit by one shaded brass lamp.' Shot 1: medium, 'AAA sits on the left at a small table and BBB sits on the right. AAA looks across and rests both hands on the table.', speaker AAA, line 'Three winters. You never even wrote to me.', emotion 'quiet and hurt, eyes wet'. Shot 2: close-up, 'BBB alone, the face turned toward the left edge of the frame. BBB swallows and one tear runs down.', speaker BBB, line 'I was too ashamed.', emotion 'softly, the voice trembling'."""


SGUIDE = """How to make a funny short (vertical, 8 to 10 seconds, one clip):
1. Think of five jokes silently and take the least expected one. Never the first idea.
2. One joke, and the viewer SEES it, also with the sound off. Good shapes: deadly serious about something tiny; a huge power used for a silly chore; two people who want the same small thing; everybody expects a fight and something harmless happens; a perfect plan that fails in the plainest way.
3. The first second already shows something odd. No greeting, no slow start.
4. Shots: 1 the serious set-up, about 4 seconds; 2 the twist, about 4 seconds, closer or from another side; 3 a silent serious face, about 2 seconds. The characters never laugh at the joke themselves.
5. At most 12 spoken words, the funniest word last. One simple thing and one clear movement per shot. No fast fights, no crowds, no writing in the picture.
6. The important things stay in the middle of the tall frame, because buttons cover the bottom and the right edge.
7. Kind humour: nobody real, no brands, nobody hurt, nobody shamed for their body.
Example: hook 'AAA kneels on a kitchen floor and slowly draws a huge sword'; expect 'a duel'; twist 'she slices one tiny cherry tomato with perfect care while BBB holds the plate like a holy object'; ending 'both stare at the two halves, then AAA slowly draws the sword again'."""


def guide(scope):
    text = rules.guide(scope)
    a, b = names("example")
    keep = " ".join(c["rules"] for c in cast.all_() if c.get("rules"))
    return text.replace("AAA", a).replace("BBB", b) + ("\nRules for the characters: " + keep if keep else ""), False


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def load():
    try:
        with open(JOBS, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def save(jobs):
    tmp = JOBS + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(jobs[-100:], f, ensure_ascii=False, indent=1)
    os.replace(tmp, JOBS)


def http(path, body=None):
    req = urllib.request.Request(COMFY + path, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=40) as r:
        return json.loads(r.read() or b"{}")


def model_on_card():
    """True while a chat model that this program does not control holds the video card."""
    return brain.foreign_model()


def files():
    """The model files as ComfyUI knows them."""
    e = engine
    return {"image": e.model("diffusion_models", *e.PICTURE), "text": e.model("text_encoders", *e.TEXT), "ivae": e.model("vae", *e.IVAE), "video": e.model("diffusion_models", *e.VIDEO),
            "vvae": e.model("vae", *e.VVAE), "avae": e.model("vae", *e.AVAE), "turbo": e.model("loras", *e.TURBO), "flow": e.model("optical_flow", "raft_large_C_T_SKHT_V2-ff5fadd5.pth")}


def lora_of(a, what):
    """The LoRA of a job when it fits pictures or clips, as it was saved when the job was ordered."""
    x = a.get("lora")
    return x if x and x["use"] in (what, "both") and loras.get(x["file"]) else None


def triggered(prompt, x):
    """Trigger words come first. The program writes them, so they are never forgotten."""
    return x["trigger"] + "\n\n" + prompt if x and x["trigger"] else prompt


def pick_lora(a):
    """The LoRA the user named in words, otherwise the one chosen in the window. Returns (LoRA or None, error)."""
    name = str(a.get("lora") or "").strip()
    if name.lower() == "none":
        return None, ""
    x = loras.by_name(name) if name else loras.get(ext.settings()["lora"])
    if name and not x:
        return None, "There is no such LoRA. Use one of: " + ", ".join(i["name"] for i in loras.all_()) + "."
    return ({k: x[k] for k in ("file", "name", "trigger", "strength", "style", "use")} if x else None), ""


def build(a, prefix):
    lora = lora_of(a, "image")
    style, people = a["style"], cast.people()
    refs, defs, keeps, scene = [], [], [], cast.subjects(a["scene"].strip(), a["characters"])
    for cid in a["characters"]:
        c, n = people[cid], len(refs) + 1
        refs.append(cast.ref(c, style, INPUT))
        defs.append(f"{cast.look(c, style)} shown in <Picture {n}> is <Subject {n}>.")
        keeps.append(f"<Subject {n}> is partially preserved; {cast.keep(c)} remain, while the pose, expression and surroundings change to the new scene.")
    if a["prop"] != "none":
        c, n = cast.things()[a["prop"]], len(refs) + 1
        refs.append(cast.ref(c, style, INPUT))
        defs.append(f"{cast.look(c, style)} in <Picture {n}> is <Subject {n}>.")
        keeps.append(f"<Subject {n}> is fully preserved.")
    kind = ("one single real photograph, not an illustration and not a reference sheet" if style == "photo"
            else "one single finished 2D anime illustration with clean dark outlines and flat cel shading, not a reference sheet")
    end = ("Natural matte skin with fine pores, real fabric and metal texture, natural muted color grading, fine film grain."
           if style == "photo" else "Clean consistent line work, hard-edged cel shadows, hand-painted background.")
    prompt = " ".join(defs + [f"The target image is {kind}.", *keeps, scene, end,
                              "Each person appears exactly once. No character-sheet panels, no text, no logos, no watermark."])
    return cast.image_graph(triggered(prompt, lora), refs, SHAPES[a["shape"]], prefix, files(), lora)


def job_file(j):
    return os.path.join(VIDDIR, "job%03d" % j["job"], j["files"][-1])


def cut_tail(j):
    """The last frames of a finished clip, with their sound, as a small file for ComfyUI."""
    src, out = job_file(j), "studio/tail_job%03d_%d.mov" % (j["job"], int(time.time()))
    os.makedirs(os.path.join(INPUT, "studio"), exist_ok=True)
    n = cast.OVERLAP
    # reversed twice: exactly the last n frames, whatever the length is
    vf = f"reverse,trim=end_frame={n},setpts=PTS-STARTPTS,reverse,setpts=PTS-STARTPTS"
    af = f"areverse,atrim=end={n / 24:.6f},asetpts=PTS-STARTPTS,areverse,asetpts=PTS-STARTPTS"
    total = subprocess.run([engine.ffmpeg(), "-v", "error", "-y", "-i", src, "-filter_complex", f"[0:v]{vf}[v];[0:a]{af}[a]", "-map", "[v]", "-map", "[a]",
                            "-c:v", "libx264", "-crf", "4", "-preset", "fast", "-pix_fmt", "yuv420p", "-c:a", "pcm_s16le", os.path.join(INPUT, out)],
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, creationflags=NOWIN)
    if total.returncode:
        raise OSError(total.stderr[-200:])
    return out


def keep_name(j):
    """Job numbers repeat in another copy of the program that uses the same ComfyUI, so the folder is part of the name."""
    return "job%03d_%06x" % (j["job"], zlib.crc32(HERE.lower().encode()) & 0xffffff)


def kept_file(name):
    return os.path.join(os.path.dirname(VIDDIR), "studio_latents", name + ".safetensors")


def kept(j):
    """The name of a clip's stored result, or an empty text."""
    n = keep_name(j) if j else ""
    return n if n and os.path.isfile(kept_file(n)) else ""


def tidy_kept(most=40):
    """Only the newest results stay on the disk, about 30 MB each."""
    d = os.path.join(os.path.dirname(VIDDIR), "studio_latents")
    old = sorted((f for f in glob.glob(os.path.join(glob.escape(d), "job*.safetensors"))), key=os.path.getmtime, reverse=True)[most:]
    for f in old:
        try:
            os.remove(f)
        except OSError:
            pass


def film_root(j, jobs):
    """The first clip of the same film, whose look every later scene keeps, or None."""
    by, seen = {x["id"]: x for x in jobs}, set()
    r = j
    while r.get("after") in by and r["id"] not in seen:
        seen.add(r["id"])
        r = by[r["after"]]
    if r is j and j.get("look_from") in by:
        r = by[j["look_from"]]
    return r if r is not j else None


def anchors(root, n, wide=False):
    """Frames from the first clip of the film as reference pictures. So a long film does not drift copy by copy."""
    out, a, src = [], root["args"], job_file(root)
    os.makedirs(os.path.join(INPUT, "studio"), exist_ok=True)
    for i, t in enumerate(cast.anchor_times(a, n, wide)):
        name = "studio/look_job%03d_%d.png" % (root["job"], i)
        r = subprocess.run([engine.ffmpeg(), "-v", "error", "-y", "-ss", f"{t:.3f}", "-i", src, "-frames:v", "1", "-update", "1", os.path.join(INPUT, name)],
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, creationflags=NOWIN)
        if not r.returncode and os.path.isfile(os.path.join(INPUT, name)):
            out.append(name)
    return out


def one_take_part(text):
    """The action and the line of one planned shot, without its camera."""
    text = re.sub(r"^\[Shot \d\] (?:At \d\d:\d\d\.\d{3}, the camera cuts to )?[^.]*\. ?", "", text)
    text = re.sub(r"^The shot goes on without a cut .*?For the first two seconds nobody speaks\. ?", "", text)
    for m in MOVES.values():
        if text.endswith(m):
            text = text[:-len(m)]
    return text.strip()


def video_prompt(a, refs, tail="", look_pics=(), same_place=True):
    lora = lora_of(a, "video")
    chars, shots, T, people = a["characters"], a["shots"], a["seconds"], cast.people()
    defs, keeps = [], []
    if not a["start_picture"]:
        for n, cid in enumerate(chars, 1):
            c = people[cid]
            look = cast.look(c, a["style"])
            refs.append(cast.ref(c, a["style"], INPUT))
            defs.append(f"<Subject {n}> is {look[0].lower() + look[1:]} in <Picture {n}>.")
            keeps.append(f"<Subject {n}> (appears in " + ", ".join(f"[Shot {i + 1}]" for i in range(len(shots))) + f"): fully_preserved - {cast.keep(c)} are kept.")
        if a["prop"] != "none":
            c, n = cast.things()[a["prop"]], len(refs) + 1
            look = cast.look(c, a["style"])
            refs.append(cast.ref(c, a["style"], INPUT))
            defs.append(f"<Subject {n}> is {look[0].lower() + look[1:]} in <Picture {n}>.")
            keeps.append(f"<Subject {n}> (appears in [Shot 1]): fully_preserved - {cast.keep(c)} are kept.")
        for f in look_pics:
            d, k = cast.anchor_words(len(refs) + 1, len(refs) + 1, same_place, bool(chars))
            refs.append(f)
            defs.append(d)
            keeps.append(k)
    sub = (lambda t: cast.subjects(t, chars)) if not a["start_picture"] else (lambda t: t)
    who = {c: (f"<Subject {n}>" if not a["start_picture"] else people[c]["name"]) for n, c in enumerate(chars, 1)}
    speakers = list(dict.fromkeys(s["speaker"] for s in shots if s["line"]))
    weight = [1.2 + len(s["line"].split()) / 2.2 for s in shots]
    body, t = [], 0.0
    for i, s in enumerate(shots):
        head = f"[Shot {i + 1}] " + (CAMERAS[s["camera"]].capitalize() + ANGLES[s.get("angle") or "eye"] + "." if i == 0 else
                                       "At %02d:%06.3f, the camera cuts to %s." % (int(t // 60), t % 60, CAMERAS[s["camera"]] + ANGLES[s.get("angle") or "eye"]))
        text = head + (" The shot goes on without a cut from the moment before: the same camera, places, poses, light and movement. For the first two seconds nobody speaks." if tail and i == 0 else "") + " " + sub(s["action"])
        if s["line"]:
            v = who[s["speaker"]]
            text += f" {v} (S{speakers.index(s['speaker']) + 1}) says in {people[s['speaker']]['voice'] or 'a natural voice'}" + (", " + sub(s["emotion"]).rstrip(".") if s["emotion"] else "") + f": <d>[English] {s['line']}</d>"
            if len(chars) > 1:
                text += " The others listen with their lips closed."
        text += " " + MOVES[s.get("move") or ("push in" if i == 0 and not tail else "still")]
        body.append(text)
        t += T * weight[i] / sum(weight)
    if a.get("one_take"):  # everything in one shot of one camera
        body = [f"[Shot 1] {CAMERAS[shots[0]['camera']].capitalize()}{ANGLES[shots[0].get('angle') or 'eye']}. The whole video is one single continuous take: no cut and no change of angle."
                + (" The take goes on without a break from the moment before: the same camera, places, poses, light and movement. For the first two seconds nobody speaks." if tail else "")
                + "".join(" " + one_take_part(x) for x in body) + " " + MOVES[shots[0].get("move") or "still"] + " Every line is spoken only once. In the last second nobody speaks and all lips are closed."]
        keeps = [re.sub(r", \[Shot [23]\]", "", k) for k in keeps]
    look = ("The target video is a photorealistic live-action feature film with real actors, natural matte skin texture with fine pores, real fabric and metal and soft even light. The acting is small and natural."
            if a["style"] == "photo" else
            "The target video is a 2D-animated Japanese cel animation with clean consistent dark outlines, flat colours, hard-edged cel shadows and hand-painted backgrounds.")
    if lora:
        look = (lora["trigger"] + ". " if lora["trigger"] else "") + look + (" Every person is an original character, not one from an existing series." if a["style"] == "anime" else "")
    look += " Every head stays completely inside the frame the whole time. If somebody stands up, the camera moves back and up at once, so that every face stays in view."
    if a.get("tall"):
        look += (" It is a vertical comedy short: everybody plays it completely seriously, the timing is dry and every reaction is clear on the face."
                 " In the tall frame the faces and the important things stay in the middle, with free space at the bottom and at the right edge.")
    place = sub(a["place"]) + (" At the start: " + sub(a["starts"]).rstrip(".") + "." if a.get("starts") and not tail else "")
    sound = a["sound"] or "Quiet natural room tone and the soft rustle of clothes."
    music = a["music"] or "N/A"
    if a["start_picture"]:
        return triggered("For the target video, at 0.00 seconds into the target video, <Picture 1> (from [Shot 1]) is fully referenced.\n\n"
                "integrated_multimodal_description: " + body[0].replace("[Shot 1] ", "[Shot 1] " + look + " The shot begins from <Picture 1>. " + place + " ", 1)
                + "".join("\n" + b for b in body[1:]) + f"\n\noverall_soundscape: {sound}\n\nnon_diegetic_music: {music}", lora)
    return triggered("subject_definitions:\n" + "\n".join(defs) + "\n\nsummary:\n[reference generation] " + place + " " + sub(shots[0]["action"])
            + "\n\nretention_analysis:\n" + "\n".join(keeps) + "\n\ndetailed_description:\n" + look + " " + place + "\n" + "\n".join(body)
            + f"\n\noverall_soundscape:\n{sound}\n\nnon_diegetic_music:\n{music}", lora)


def build_video(a, prefix, tail="", look_pics=(), same_place=True, take=None):
    refs, first = [], ""
    prompt = video_prompt(a, refs, tail or (take or {}).get("before", ""), look_pics, same_place)
    if a["start_picture"]:
        first = "studio/start_" + re.sub(r"\W+", "_", os.path.splitext(os.path.basename(a["start_picture"]))[0]) + ".png"
        os.makedirs(os.path.join(INPUT, "studio"), exist_ok=True)
        subprocess.run([engine.ffmpeg(), "-v", "error", "-y", "-i", a["start_picture"], "-vf", "scale={0}:force_original_aspect_ratio=increase:flags=lanczos,crop={0}".format("768:1376" if a.get("tall") else "1376:768"),
                        "-frames:v", "1", os.path.join(INPUT, first)], stdin=subprocess.DEVNULL, creationflags=NOWIN, check=True)
    info = http("/object_info")
    return cast.video_graph(prompt, refs, first, a["seconds"], prefix, files(), info, a.get("quality") == "best", tail, SHAPES["tall" if a.get("tall") else "wide"], lora_of(a, "video"), take)


def check_sent(j):
    """Looks after one job that ComfyUI has."""
    h = http("/history/" + j["prompt_id"]).get(j["prompt_id"])
    if not h:
        q = http("/queue")
        if any(x[1] == j["prompt_id"] for k in ("queue_running", "queue_pending") for x in q[k]) or http("/history/" + j["prompt_id"]):
            return
        ok, stopped, error = False, False, "ComfyUI спря по време на задачата."  # it was restarted and forgot the job
    else:
        ok = h["status"]["status_str"] == "success"
        events = h["status"].get("messages") or []
        stopped = any(e[0] == "execution_interrupted" for e in events)
        error = next((str(e[1].get("exception_message", "")).strip()[:300] for e in events if e[0] == "execution_error"), "")
    if ok:
        if j.get("kind") == "video":
            done = [os.path.basename(f) for f in sorted(glob.glob(os.path.join(VIDDIR, "job%03d" % j["job"], "*.mp4")))]
        else:
            done = [i["filename"] for o in h["outputs"].values() for i in o.get("images", [])]
        x = lora_of(j["args"], "video" if j.get("kind") == "video" else "image") if j.get("args") else None
        if x and engine.lora_ignored():
            loras.not_understood(x["file"])
        return update(j["id"], state="done", files=done, error="")
    if not stopped and j.get("tries", 0) < 1:
        return update(j["id"], state="waiting", tries=j.get("tries", 0) + 1)
    update(j["id"], state="failed", error=check.explain(error)[0] or "ComfyUI спря задачата.")


def finish_films():
    """Joins every film whose scenes are all finished."""
    jobs = load()
    for title in dict.fromkeys(j["film"] for j in jobs if j.get("film") and not j.get("joined")):
        part = [j for j in jobs if j.get("film") == title and not j.get("joined")]
        if any(j["state"] in ("waiting", "sent") for j in part) or brain.state["active"] or time.time() - brain.state["last"] < brain.QUIET:
            continue
        plan = plans().get(title)
        if plan and any(j.get("scene") for j in part) and max(j.get("scene") or 0 for j in part) < len(plan["scenes"]) and time.time() - brain.state["last"] < 600:
            continue  # the model has not ordered all the scenes yet
        good = [j for j in part if j["state"] == "done" and j.get("files")]
        out, error = "", ""
        if good and part[0]["args"].get("song"):
            try:
                out = song.join(part, title, job_file, film_path(title))
            except (RuntimeError, OSError) as e:
                error = str(e)
        elif len(good) > 1:
            try:
                kept = {j["id"] for j in good}
                out = join_files([job_file(j) for j in good], title, None, [j.get("trim", 0) if j.get("after") in kept else 0 for j in good],
                                 [next((x.get("weak", 0) for x in good if x.get("after") == j["id"]), 0) for j in good])
            except RuntimeError as e:
                error = str(e)
        with LOCK:
            jobs = load()
            num = max(j["job"] for j in jobs) + 1
            for j in jobs:
                if j["id"] in [p["id"] for p in part]:
                    j["joined"] = True
            if out or error:
                jobs.append({"id": f"{num}-1", "job": num, "kind": "film", "state": "done" if out else "failed", "args": {}, "time": time.strftime("%H:%M"),
                             "files": ["films/" + os.path.basename(out)] if out else [], "error": error})
            save(jobs)
        if (out or error) and on_film:
            on_film(title, [p["job"] for p in part], num, len(part) - len(good))


def worker():
    while True:
        try:
            jobs = load()
            waiting = [j for j in jobs if j["state"] == "waiting"]
            sent = [j for j in jobs if j["state"] == "sent"]
            brain.state["rendering"] = bool(sent)
            ready = (waiting or sent) and engine.ensure_comfy()
            if ready:
                for j in sent:
                    check_sent(j)
                sent = [j for j in load() if j["state"] == "sent"]
                brain.state["rendering"] = bool(sent)
            finish_films()
            state = {j["id"]: j for j in load()}
            waiting = [j for j in waiting if not any(state.get(j.get(k), {}).get("state") in ("waiting", "sent") for k in ("after", "look_from"))]  # a continuing scene waits for the one before
            if waiting and ready and brain.take_card():
                j = waiting[0]
                try:
                    if j.get("kind") == "video":
                        before = state.get(j.get("after"), {})
                        root = film_root(j, list(state.values()))
                        take, goes_on = {}, before.get("state") == "done" and bool(before.get("files"))
                        if j["args"].get("quality") != "best" and not j["args"].get("song") and "NoiraH3LongTake" in http("/object_info/NoiraH3LongTake"):
                            tidy_kept()
                            take = {"keep": keep_name(j)}
                            if kept(j):  # left from an older job with this number
                                os.remove(kept_file(kept(j)))
                            if goes_on and kept(before) and root and kept(root):
                                take.update(before=kept(before), first=kept(root), guard=all(k in http("/object_info/" + k) for k in cast.GUARD))
                        tail = cut_tail(before) if goes_on and not take.get("before") else ""
                        saved = bool(j["args"]["characters"])
                        pics = anchors(root, 1 if saved else 2, saved) if root and root.get("state") == "done" and root.get("files") and not j["args"]["start_picture"] else []
                        g = build_video(j["args"], "AGENT_VIDEOS/job%03d/clip" % j["job"], tail, pics, goes_on or not root or root["args"]["place"] == j["args"]["place"], take)
                        if j["args"].get("song"):
                            g = song.dress(g, j["args"], INPUT)
                        weak = cast.WEAK if take.get("guard") else 0
                        update(j["id"], trim=cast.OVERLAP - weak if goes_on else 0, weak=weak, long=bool(take.get("before")))
                    else:
                        g = build(j["args"], "AGENT_IMAGES/job%03d" % j["job"])
                    update(j["id"], state="sent", prompt_id=http("/prompt", {"prompt": g})["prompt_id"])
                except urllib.error.HTTPError as e:
                    update(j["id"], state="failed", error=e.read().decode(errors="replace")[:300])
                except (KeyError, OSError, subprocess.SubprocessError) as e:
                    if isinstance(e, urllib.error.URLError):
                        raise
                    update(j["id"], state="failed", error=f"Липсва файл или герой: {e}"[:300])
        except RuntimeError as e:  # nothing is installed yet
            for j in load():
                if j["state"] in ("waiting", "sent"):
                    update(j["id"], state="failed", error=str(e))
            brain.state["rendering"] = False
        except Exception as e:  # ComfyUI closed or busy: try again later
            log("worker:", e)
        time.sleep(3)


def update(jid, **kw):
    with LOCK:
        jobs = load()
        for j in jobs:
            if j["id"] == jid:
                j.update(kw)
        save(jobs)


def make_image(a):
    scene = str(a.get("scene", "")).strip()
    if len(scene) < 20:
        return "The scene is too short. Write 2 to 5 full sentences in English.", True
    if BLOCKED.search(scene):
        return "This bridge does not make sexual pictures or pictures of minors. Change the scene.", True
    if bad := rules.forbidden(scene):
        return bad, True
    chars = a.get("characters") or []
    if isinstance(chars, str):
        chars = [chars]
    chars = list(dict.fromkeys(str(c).lower() for c in chars))
    args = {"scene": scene[:3000], "characters": chars, "prop": a.get("prop") or "none",
            "style": a.get("style") or "photo", "shape": a.get("shape") or "wide"}
    args["lora"], bad = pick_lora(a)
    if bad:
        return bad, True
    if args["lora"] and args["lora"]["use"] != "video" and args["lora"]["style"]:
        args["style"] = args["lora"]["style"]
    for value, allowed, name in ([(c, cast.people(), "character") for c in chars] + [
            (args["prop"], ["none", *cast.things()], "prop"), (args["style"], ["photo", "anime"], "style"), (args["shape"], SHAPES, "shape")]):
        if value not in allowed:
            return f"Unknown {name} '{value}'. Use one of: {', '.join(allowed)}.", True
    try:
        count = max(1, min(4, int(a.get("count") or 1)))
    except (TypeError, ValueError):
        count = 1
    with LOCK:
        jobs = load()
        num = max([j["job"] for j in jobs], default=0) + 1
        for i in range(count):
            jobs.append({"id": f"{num}-{i + 1}", "job": num, "state": "waiting", "args": args, "time": time.strftime("%H:%M")})
        save(jobs)
    note = "It starts by itself in a few seconds, when you stop talking. While it is made you cannot answer, so finish your message now."
    if args["lora"] and args["lora"]["use"] == "video":
        note += f" The LoRA {args['lora']['name']} is only for clips, so it was not used here."
    return f"Job {num} saved, {count} picture(s). {note} The files will be in {OUTDIR}, with names starting job{num:03d}.", False


def find(name, exts):
    """Only files in the pictures folder and in the bridge's own output folders can be used."""
    files = [f for d in (PICS, OUTDIR, os.path.join(VIDDIR, "*"), FILMDIR) for f in glob.glob(os.path.join(d, "*")) if f.lower().endswith(exts)]
    if name.strip().lower() == "latest":
        files = [f for f in files if os.path.dirname(f) == PICS]
        return max(files, key=os.path.getmtime) if files else None
    want = name.strip().replace("/", "\\").lower()
    hits = [f for f in files if f.lower() == want or f.lower().endswith("\\" + want)]
    return max(hits, key=os.path.getmtime) if hits else None


PLANS = os.path.join(HERE, "plans.json")


def plans():
    try:
        with open(PLANS, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_plans(p):
    with open(PLANS + ".tmp", "w", encoding="utf-8") as f:
        json.dump(dict(list(p.items())[-40:]), f, ensure_ascii=False, indent=1)
    os.replace(PLANS + ".tmp", PLANS)


def film_name(t):
    return re.sub(r"[^\w -]+", "", str(t or "")).strip()[:60]


def plan_film(a):
    title = film_name(a.get("title"))
    places = {str(p.get("id")): cast.line(p.get("text"), 500) for p in a.get("places") or [] if isinstance(p, dict)}
    scenes = [s for s in a.get("scenes") or [] if isinstance(s, dict)]
    one = a["one_take"] if isinstance(a.get("one_take"), bool) else ext.settings()["one_take"]
    if one:
        if len(scenes) > 6:
            return "One continuous take has at most 6 scenes, that is one minute.", True
        if len({str(s.get("place")) for s in scenes}) > 1:
            return "The user wants one continuous take without cuts. Plan everything in ONE place at one time, without jumps.", True
        scenes = [{**s, "continues": i > 0} for i, s in enumerate(scenes)]
    if not title or not 2 <= len(scenes) <= 12:
        return "A film needs a title and 2 to 12 scenes.", True
    for k in ("want", "obstacle", "ending"):
        if len(str(a.get(k) or "")) < 8:
            return f"Write '{k}' in one clear sentence. Without it the film has no story.", True
    out, run = [], 0
    for i, s in enumerate(scenes, 1):
        if str(s.get("place")) not in places or len(places[str(s["place"])]) < 15:
            return f"Scene {i}: 'place' must be the id of a described place.", True
        for k in ("starts", "happens", "ends"):
            if len(str(s.get(k) or "")) < 8:
                return f"Scene {i}: write '{k}' in a full sentence.", True
        goes_on = bool(s.get("continues")) and i > 1
        if goes_on and str(s["place"]) != out[-1]["place"]:
            return f"Scene {i} cannot continue scene {i - 1}, because the place is different.", True
        run = run + 1 if goes_on else 0
        out.append({"place": str(s["place"]), **{k: cast.line(s[k], 400) for k in ("starts", "happens", "ends")}, "continues": goes_on and run <= 5})
    if BLOCKED.search(json.dumps([a.get("want"), a.get("ending"), places, out])):
        return "No sexual films and no minors. Change the story.", True
    if bad := rules.forbidden(a.get("want"), a.get("ending"), places, out):
        return bad, True
    with LOCK:
        p = plans()
        p.pop(title, None)
        p[title] = {"shape": "tall" if a.get("shape") == "tall" else "wide", "one_take": one, "want": a["want"], "obstacle": a["obstacle"], "ending": a["ending"], "places": places, "scenes": out}
        save_plans(p)
    lines = [f"{i}. {'(goes on) ' if s['continues'] else ''}Starts: {s['starts']} Happens: {s['happens']} Ends: {s['ends']}" for i, s in enumerate(out, 1)]
    return (f"Plan '{title}' saved.\n" + "\n".join(lines) + "\nRead it once as a viewer who knows nothing: does each scene follow from the one before, does nothing come from nowhere, are the sides and the things in the hands the same, "
            f"does the last scene answer '{a['want']}'? If something is wrong, call plan_film again with the same title. If it is right, call make_video for scene 1 to {len(out)} with film '{title}'."), False


def plan_short(a):
    title = film_name(a.get("title"))
    if not title:
        return "Give the short a title.", True
    for k in ("hook", "expect", "twist", "ending", "caption"):
        if len(str(a.get(k) or "")) < 8:
            return f"Write '{k}' in one clear sentence. Without it there is no joke.", True
    tags = ["#" + t for t in dict.fromkeys(re.sub(r"\W", "", str(t)) for t in a.get("hashtags") or []) if t][:5]
    if len(tags) < 3:
        return "Give 3 to 5 hashtags.", True
    plan = {"short": True, **{k: cast.line(a[k], 300) for k in ("hook", "expect", "twist", "ending", "caption")}, "hashtags": tags}
    if BLOCKED.search(json.dumps(plan)):
        return "No sexual clips and no minors. Change the joke.", True
    if bad := rules.forbidden(plan):
        return bad, True
    with LOCK:
        p = plans()
        p.pop(title, None)
        p[title] = plan
        save_plans(p)
    return (f"Short '{title}' saved. Check it once: is the twist something the camera sees, and is it really not what one expects? If not, call plan_short again. "
            f"If it is good, call make_video now with short '{title}': shot 1 opens with the hook, shot 2 is the twist, shot 3 the ending. Then finish with a message that holds the title, "
            f"the caption and the hashtags in separate lines, ready to copy: {title} | {plan['caption']} | {' '.join(tags)}"), False


def make_video(a):
    a = dict(a)
    film = film_name(a.get("film"))
    short, tall, one = film_name(a.get("short")), False, ext.settings()["one_take"]
    if short:
        if not plans().get(short, {}).get("short"):
            return f"There is no plan for the short '{short}'. Call plan_short first, with the same title.", True
        film, tall = "", True
        a.update(continue_job=None)
    if film and not a.get("continue_job"):
        plan = plans().get(film)
        if not plan or plan.get("short"):
            return f"There is no plan for the film '{film}'. Call plan_film first, with the same title.", True
        try:
            n = int(a.get("scene") or 0)
        except (TypeError, ValueError):
            n = 0
        if not 1 <= n <= len(plan["scenes"]):
            return f"Give 'scene', a number from 1 to {len(plan['scenes'])}.", True
        made = [j.get("scene") for j in load() if j.get("film") == film and not j.get("joined") and j["state"] not in ("failed", "cancelled")]
        if n in made:
            return f"Scene {n} of this film is already being made.", True
        if n > 1 and n - 1 not in made:
            return f"Make scene {n - 1} first. The scenes go in order.", True
        s = plan["scenes"][n - 1]
        a.update(place=plan["places"][s["place"]], starts=s["starts"], continues=s["continues"], scene=n)
        tall, one = plan.get("shape") == "tall", bool(plan.get("one_take"))
    else:
        a.update(scene=0, starts="", continues=False)
    shots = a.get("shots") or []
    if isinstance(shots, dict):
        shots = [shots]
    chars = a.get("characters") or []
    chars = [chars] if isinstance(chars, str) else chars
    chars = list(dict.fromkeys(str(c).lower() for c in chars))
    if not isinstance(shots, list) or not 1 <= len(shots) <= 3 or not all(isinstance(s, dict) for s in shots):
        return "Give 1 to 3 shots.", True
    out = []
    for i, s in enumerate(shots, 1):
        s = {k: str(s.get(k) or "").strip() for k in ("camera", "action", "speaker", "line", "emotion", "angle", "move")}
        s["angle"], s["move"] = s["angle"] if s["angle"] in ANGLES else "", s["move"] if s["move"] in MOVES else ""
        s["camera"], s["speaker"] = s["camera"] or "medium", s["speaker"].lower() or "none"
        s["line"] = re.sub(r"[<>\[\]]", "", s["line"]).strip(" \"'")
        if s["camera"] not in CAMERAS or len(s["action"]) < 15:
            return f"Shot {i}: camera must be one of {', '.join(CAMERAS)}, and action needs a full sentence.", True
        if s["line"] and s["speaker"] not in chars:
            return f"Shot {i}: speaker must be one of the characters in the clip.", True
        out.append(s)
    try:
        sec = max(5, min(10, int(a.get("seconds") or 10)))
    except (TypeError, ValueError):
        sec = 10
    words = sum(len(s["line"].split()) for s in out)
    if words > sec * 2.2:
        return f"Too many spoken words: {words}. {sec} seconds hold at most {int(sec * 2.2)}. Make the lines shorter or use two clips.", True
    args = {"place": str(a.get("place") or "").strip(), "characters": chars, "shots": out, "prop": a.get("prop") or "none",
            "sound": str(a.get("sound") or "").strip(), "music": str(a.get("music") or "").strip(), "style": a.get("style") or "photo", "seconds": sec, "start_picture": "", "quality": a["quality"] if a.get("quality") in ("fast", "best") else ext.settings()["quality"], "film": film, "starts": a["starts"], "tall": tall, "one_take": one}
    args["lora"], bad = pick_lora(a)
    if bad:
        return bad, True
    if args["lora"] and args["lora"]["use"] != "image" and args["lora"]["style"]:
        args["style"] = args["lora"]["style"]
    if len(args["place"]) < 10:
        return "Describe the place in one or two English sentences.", True
    if BLOCKED.search(json.dumps(args)):
        return "This bridge does not make sexual clips or clips of minors. Change the scene.", True
    if bad := rules.forbidden("" if film else args["place"], args["shots"], args["sound"], args["music"]):
        return bad, True
    for value, allowed, name in ([(c, cast.people(), "character") for c in chars] + [(args["prop"], ["none", *cast.things()], "prop"), (args["style"], ["photo", "anime"], "style")]):
        if value not in allowed:
            return f"Unknown {name} '{value}'. Use one of: {', '.join(allowed)}.", True
    if a.get("start_picture"):
        f = find(str(a["start_picture"]), (".png",))
        if not f:
            return "start_picture was not found. Use the name of a finished PNG picture from image_status.", True
        with open(f, "rb") as h:
            w, h = struct.unpack(">II", h.read(24)[16:24])
        if not (1.3 < (h / w if tall else w / h) < 2.4):
            return f"start_picture must be a {'tall' if tall else 'wide'} picture.", True
        if os.path.dirname(f) == PICS and see(f, "Is this a real photograph of a real, ordinary person, and not a drawing, a render or a fantasy character? Answer with one word, YES or NO.").upper().startswith("YES"):
            return "This looks like a photo of a real person. Clips are only made from drawings and invented characters.", True
        args["start_picture"] = f
    with LOCK:
        jobs = load()
        num = max([j["job"] for j in jobs], default=0) + 1
        clips = [j for j in jobs if j.get("kind") == "video" and j["state"] not in ("failed", "cancelled")]
        before = None
        if a.get("continue_job"):
            before = next((j for j in clips if str(j["job"]) == str(a["continue_job"])), None)
            if not before:
                return f"There is no clip job {a['continue_job']} to go on from.", True
            if not args["film"] or before.get("joined"):  # the older clip becomes the first part of a new film
                args["film"] = (args["film"] or before.get("film") or f"Long clip {before['job']}")
                before.update(film=args["film"], joined=False)
            elif not before.get("film"):
                before["film"] = args["film"]
        elif a.get("continues") and args["film"]:
            before = next((j for j in reversed(clips) if j.get("film") == args["film"] and not j.get("joined")), None)
        if before:
            args["tall"] = bool(before["args"].get("tall"))
            args.update(lora=before["args"].get("lora"), style=before["args"]["style"])  # one look from beginning to end
        if before and args["start_picture"]:
            args["start_picture"] = ""
        part = [j for j in clips if args["film"] and j.get("film") == args["film"] and not j.get("joined")] if not before and not args["start_picture"] else []
        # a scene without frames to go on from: a place that comes back looks as in its first scene,
        # and people who are not saved look as in the first scene of the film
        look_from = next((j["id"] for j in part if j["args"]["place"] == args["place"]), part[0]["id"] if part and not args["characters"] else "")
        jobs.append({"id": f"{num}-1", "job": num, "kind": "video", "state": "waiting", "look_from": look_from, "args": args, "film": args["film"], "scene": a["scene"], "after": before["id"] if before else "", "time": time.strftime("%H:%M")})
        save(jobs)
    note = "It starts by itself in a few seconds, when you stop talking, and takes " + ("a long time, often more than 20 minutes" if args["quality"] == "best" else "about 6 minutes") + ". While it is made you cannot answer, so add all scenes now and then finish your message." + (" The film is joined by itself after the last scene." if args["film"] else "")
    if args["lora"] and args["lora"]["use"] == "image":
        note += f" The LoRA {args['lora']['name']} is only for pictures, so it was not used here."
    return f"Clip job {num} saved. {note}", False


def join_clips(a):
    try:
        nums = [int(n) for n in a.get("jobs") or []]
    except (TypeError, ValueError):
        return "jobs must be a list of numbers.", True
    files = []
    for n in nums:
        f = sorted(glob.glob(os.path.join(VIDDIR, "job%03d" % n, "*.mp4")))
        if not f:
            return f"Clip job {n} has no finished file yet.", True
        files.append(f[-1])
    if len(files) < 2:
        return "Give at least two clip jobs.", True
    out = film_path(str(a.get("title") or "film"))
    threading.Thread(target=join_files, args=(files, "", out), daemon=True).start()
    return f"Joining {len(files)} clips. In about a minute the film is here: {out}", False


def film_path(title):
    os.makedirs(FILMDIR, exist_ok=True)
    name = re.sub(r"[^\w -]+", "", title).strip()[:60] or "film"
    return os.path.join(FILMDIR, f"{name} {time.strftime('%Y-%m-%d %H%M%S')}.mp4")


def frames_of(f):
    """The length of a finished clip in frames of 1/24 second."""
    t = subprocess.run([engine.ffmpeg(), "-hide_banner", "-i", f, "-map", "0:v", "-vf", "fps=24", "-f", "null", "-"], stdin=subprocess.DEVNULL, capture_output=True, text=True, creationflags=NOWIN).stderr
    n = re.findall(r"frame=\s*(\d+)", t)
    if not n:
        raise RuntimeError("Филмът не се сглоби: " + t[-200:])
    return int(n[-1])


def join_files(files, title, out=None, trims=None, ends=None):
    """Joins the clips and returns the path of the film. trims: frames that a clip shares with the one before it. ends: last frames that the next clip has made again."""
    out = out or film_path(title)
    cmd = [engine.ffmpeg(), "-v", "error", "-n"]
    for f in files:
        cmd += ["-i", f]
    n = len(files)
    trims, ends = trims or [0] * n, ends or [0] * n
    stop = [frames_of(f) - e if e else 0 for f, e in zip(files, ends)]
    info = subprocess.run([engine.ffmpeg(), "-hide_banner", "-i", files[0]], stdin=subprocess.DEVNULL, capture_output=True, text=True, creationflags=NOWIN).stderr
    size = re.search(r"Video:.*?\b(\d{3,5})x(\d{3,5})", info)
    w, h = (768, 1376) if size and int(size[2]) > int(size[1]) else (1376, 768)
    graph = "".join(f"[{i}:v]scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:-1:-1,fps=24,setsar=1,trim=start_frame={t}{f':end_frame={stop[i]}' if stop[i] else ''},setpts=PTS-STARTPTS[v{i}];"
                    f"[{i}:a]aresample=48000,aformat=channel_layouts=stereo,atrim=start={t / 24:.6f}{f':end={stop[i] / 24:.6f}' if stop[i] else ''},asetpts=PTS-STARTPTS[a{i}];" for i, t in enumerate(trims))
    graph += "".join(f"[v{i}][a{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=1[v][a]"
    tmp = out + ".part.mp4"
    cmd += ["-filter_complex", graph, "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-crf", "16", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "256k", tmp]
    r = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, creationflags=NOWIN)
    if r.returncode:
        raise RuntimeError("Филмът не се сглоби: " + r.stderr[-200:])
    os.replace(tmp, out)
    return out


LOOKS = {}


def look_work(key, path, question):
    try:
        LOOKS[key] = see(path, question)
    except Exception as e:
        LOOKS[key] = f"Could not look at the file: {e}"


def see(path, question):
    d = tempfile.mkdtemp(prefix="noira_look_")
    try:
        if path.lower().endswith(".mp4"):
            img = os.path.join(d, "sheet.jpg")
            subprocess.run([engine.ffmpeg(), "-v", "error", "-y", "-i", path, "-vf", "fps=0.9,scale=448:-1,tile=3x3", "-frames:v", "1", img], stdin=subprocess.DEVNULL, creationflags=NOWIN, check=True)
            question = "This sheet shows moments of one video clip in order, left to right and top to bottom. " + question
        else:
            img = os.path.join(d, "small.jpg")
            subprocess.run([engine.ffmpeg(), "-v", "error", "-y", "-i", path, "-vf", "scale='min(1120,iw)':-2", "-frames:v", "1", img], stdin=subprocess.DEVNULL, creationflags=NOWIN, check=True)
        with open(img, "rb") as f:
            data = base64.b64encode(f.read()).decode()
        if engine.vision_files():
            return see_local(data, question)
        try:
            urllib.request.urlopen(OLLAMA + "/api/version", timeout=3).read()
        except OSError:
            if not os.path.isfile(OLLAMA_EXE):
                raise RuntimeError("Моделът, който вижда снимките, не е инсталиран. Отвори Настройки, Инсталиране.")
            subprocess.Popen([OLLAMA_EXE, "serve"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=NOWIN)
            time.sleep(4)
        # num_gpu 0: the vision model runs on the processor, so it never fights with the chat model or ComfyUI for the video card
        body = {"model": "qwen2.5vl:7b", "stream": False, "keep_alive": "2m", "options": {"num_gpu": 0, "num_ctx": 4096, "num_predict": 300},
                "messages": [{"role": "user", "content": question, "images": [data]}]}
        req = urllib.request.Request(OLLAMA + "/api/chat", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=600) as r:
            return json.loads(r.read())["message"]["content"].strip()
    finally:
        shutil.rmtree(d, ignore_errors=True)


EYES = threading.Lock()


def see_local(data, question):
    """Looks with the program's own vision model, on the processor. It is closed again after the answer."""
    port, (gguf, proj) = brain.INNER + 1, engine.vision_files()
    with EYES:
        p = subprocess.Popen([engine.llama(), "-m", gguf, "--mmproj", proj, "--no-mmproj-offload", "-ngl", "0", "-c", "6144", "-np", "1", "--no-webui", "--jinja", "--host", "127.0.0.1", "--port", str(port)],
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=NOWIN, env={**os.environ, "CUDA_VISIBLE_DEVICES": "-1"})
        brain.tie(p)
        brain.state["eyes"] = p.pid
        try:
            for _ in range(120):
                if p.poll() is not None:
                    raise RuntimeError("Моделът, който вижда снимките, не тръгна.")
                try:
                    urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2).read()
                    break
                except OSError:
                    time.sleep(1)
            body = {"max_tokens": 300, "messages": [{"role": "user", "content": [{"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + data}}, {"type": "text", "text": question}]}]}
            req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=600) as r:
                return json.loads(r.read())["choices"][0]["message"]["content"].strip()
        finally:
            p.kill()
            brain.state["eyes"] = 0


def add_character(a):
    f = find(str(a.get("picture") or "latest"), (".png",))
    if not f:
        return "The picture was not found. Ask the user to send a picture first.", True
    if BLOCKED.search(json.dumps(a)):
        return "Characters must be adults and dressed.", True
    try:
        cid = cast.put({k: a.get(k) for k in ("name", "kind", "look", "voice", "style")}, f)
    except ValueError as e:
        return str(e), True
    return f"Saved. Use the id '{cid}' in make_image and make_video from now on.", False


def look_at(a):
    path = find(str(a.get("file") or "latest"), (".png", ".jpg", ".jpeg", ".webp", ".mp4"))
    if not path:
        return f"File not found. The user can put pictures in {PICS}, and then use 'latest'.", True
    q = str(a.get("question") or "Describe this picture in detail.")
    key = (path, os.path.getmtime(path), q)
    if key not in LOOKS:
        LOOKS[key] = None
        threading.Thread(target=look_work, args=(key, path, q), daemon=True).start()
    for _ in range(48):
        if LOOKS[key]:
            return f"{os.path.basename(path)}: {LOOKS[key]}", False
        time.sleep(0.5)
    return "Still looking. Call look_at again with exactly the same file and question to get the answer.", False


def cancel_job(jid):
    """Stops one job of this program, never other work in ComfyUI."""
    with LOCK:
        j = next((j for j in load() if j["id"] == jid and j["state"] in ("waiting", "sent")), None)
        if not j:
            return False
        update(jid, state="cancelled")
    if j["state"] == "sent":
        for path, body in (("/queue", {"delete": [j["prompt_id"]]}), ("/interrupt", {"prompt_id": j["prompt_id"]})):
            try:
                urllib.request.urlopen(urllib.request.Request(COMFY + path, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}), timeout=5).read()
            except OSError:
                pass
    return True


def image_status(_):
    jobs = load()[-12:]
    if not jobs:
        return "No jobs yet.", False
    lines = []
    for j in jobs:
        s = {"waiting": "waiting for the video card", "sent": "in the ComfyUI queue or being made",
             "done": "finished: " + ", ".join(os.path.join(VIDDIR, "job%03d" % j["job"], f) if j.get("kind") == "video" else os.path.join(OUTDIR, f) for f in j.get("files", [])),
             "cancelled": "cancelled by the user", "failed": "failed " + j.get("error", "")}[j["state"]]
        lines.append(f"{'Clip' if j.get('kind') == 'video' else 'Picture'} job {j['id']} ({j['time']}): {s}")
    return "\n".join(lines), False


CALLS = {"plan_film": plan_film, "plan_short": plan_short, "shorts_guide": lambda _: guide("short"), "make_video": make_video, "join_clips": join_clips, "look_at": look_at, "add_character": add_character, "video_guide": lambda _: guide("video"), "make_image": make_image, "image_status": image_status, "image_guide": lambda _: guide("image")}


def main():
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    if brain.serve():  # only the first copy runs the jobs
        threading.Thread(target=worker, daemon=True).start()
    for line in sys.stdin:
        try:
            m = json.loads(line)
        except ValueError:
            continue
        if "id" not in m:
            continue
        out, method, p = {"jsonrpc": "2.0", "id": m["id"]}, m.get("method"), m.get("params") or {}
        if method == "initialize":
            out["result"] = {"protocolVersion": p.get("protocolVersion", "2025-06-18"), "capabilities": {"tools": {}},
                             "serverInfo": {"name": "noira-comfyui", "version": "1.0"},
                             "instructions": "You control ComfyUI on this computer: pictures, clips with speech, joining clips into a film, and looking at pictures. Read image_guide or video_guide before the first job. Scene texts are in English; talk to the user in their language."}
        elif method == "tools/list":
            out["result"] = {"tools": tools()}
        elif method == "ping":
            out["result"] = {}
        elif method == "tools/call" and p.get("name") in CALLS:
            try:
                text, bad = CALLS[p["name"]](p.get("arguments") or {})
            except Exception as e:
                text, bad = f"Error: {e}", True
            out["result"] = {"content": [{"type": "text", "text": text}], "isError": bad}
        else:
            out["error"] = {"code": -32601, "message": f"Unknown method or tool: {method} {p.get('name', '')}"}
        print(json.dumps(out, ensure_ascii=False), flush=True)
    brain.stop_model()


if __name__ == "__main__":
    main()
