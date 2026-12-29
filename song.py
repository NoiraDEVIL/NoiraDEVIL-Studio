"""Songs of the user: when every line is sung, and how a song is cut into scenes for a music video."""
import difflib, json, os, re, subprocess, threading, time, uuid
import engine
import pixels

HERE = os.path.dirname(os.path.abspath(__file__))
DIR = os.path.join(HERE, "songs")
LONGEST, SHORTEST, FPS = 10.0, 3.0, 24
LOCK = threading.RLock()
TYPES = (".mp3", ".wav", ".flac", ".m4a", ".ogg", ".opus", ".aac")


def read(name, end=".json"):
    try:
        with open(os.path.join(DIR, os.path.basename(name) + end), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def write(name, d):
    with LOCK:
        p = os.path.join(DIR, name + ".json")
        with open(p + ".tmp", "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
        os.replace(p + ".tmp", p)


def wav(name):
    return os.path.join(DIR, os.path.basename(name) + ".wav")


def ff(*args, **k):
    return subprocess.run([engine.ffmpeg(), "-v", "error", "-y", *args], stdin=subprocess.DEVNULL, capture_output=True, creationflags=engine.NOWIN, **k)


def add(src, title):
    """Takes a sound file of the user and starts to listen to it. Returns its name in the program."""
    os.makedirs(DIR, exist_ok=True)
    base = re.sub(r"[^\w-]+", "-", os.path.splitext(os.path.basename(title))[0]).strip("-")[:50] or "song"
    name = f"{base}_{uuid.uuid4().hex[:4]}"
    if ff("-i", src, "-vn", "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", wav(name), timeout=120).returncode or not os.path.isfile(wav(name)):
        raise ValueError("Това не е песен, която мога да отворя.")
    dur = (os.path.getsize(wav(name)) - 44) / (48000 * 4)
    if not 5 <= dur <= 900:
        os.remove(wav(name))
        raise ValueError("Песента трябва да е от 5 секунди до 15 минути.")
    write(name, {"name": name, "title": base.replace("-", " "), "seconds": round(dur, 2), "state": "listening", "words": [], "language": ""})
    threading.Thread(target=listen, args=(name,), daemon=True).start()
    return name


def voice(name):
    return wav(name)[:-4] + "_voice.wav"


def split_voice(name):
    """The voice without the band, for the mouth of the singer. Without it the whole song is used."""
    raw, out = wav(name) + ".in", wav(name) + ".out"
    try:
        ff("-i", wav(name), "-ar", "44100", "-ac", "2", "-f", "f32le", raw, check=True)
        r = subprocess.run([engine.comfy_python(), "-X", "utf8", os.path.join(HERE, "lib", "voice.py"), raw, out], stdin=subprocess.DEVNULL, capture_output=True, creationflags=engine.NOWIN, timeout=1200)
        if r.returncode == 0:
            ff("-f", "f32le", "-ar", "44100", "-ac", "2", "-i", out, "-c:a", "pcm_s16le", voice(name) + ".part.wav", check=True)
            os.replace(voice(name) + ".part.wav", voice(name))
    except (OSError, subprocess.SubprocessError, RuntimeError):
        pass
    finally:
        for p in (raw, out):
            if os.path.exists(p):
                os.remove(p)


def listen(name):
    d, raw, out = read(name), wav(name) + ".f32", wav(name) + ".words"
    band = threading.Thread(target=split_voice, args=(name,), daemon=True)
    band.start()
    try:
        ff("-i", wav(name), "-ar", "16000", "-ac", "1", "-f", "f32le", raw, check=True)
        r = subprocess.run([engine.comfy_python(), "-X", "utf8", os.path.join(HERE, "lib", "listen.py"), raw, "small", out], stdin=subprocess.DEVNULL, capture_output=True, text=True, creationflags=engine.NOWIN, timeout=1200)
        if r.returncode == 3:
            d.update(state="no listener")
        elif r.returncode:
            d.update(state="failed", error=r.stderr[-300:])
        else:
            with open(out, encoding="utf-8") as f:
                d.update(state="ready", **json.load(f))
    except (OSError, ValueError, subprocess.SubprocessError, RuntimeError) as e:
        d.update(state="failed", error=str(e)[:300])
    finally:
        for p in (raw, out):
            if os.path.exists(p):
                os.remove(p)
    band.join()
    write(name, d)


def norm(w):
    return re.sub(r"[^\w]+", "", w.lower())


def lyric_lines(text):
    """The sung lines of a text: without [tags], titles in brackets and empty lines."""
    out, text = [], str(text or "")
    if tag := re.search(r"^\s*\[[^\]]+\]", text, re.M):  # what stands before the first [Verse] is the user's own message
        text = text[tag.start():]
    for x in text.splitlines():
        x = re.sub(r"\[[^\]]*\]", "", x).strip()
        if norm(x):
            out.append(x)
    return out


def align(words, lyrics, dur):
    """[[start, end, line]]: when each line is sung. The words come from the lyrics, the times from the recording."""
    heard = [w for w in words if norm(w[2])]
    lines = lyric_lines(lyrics)
    if not lines or not heard:  # without lyrics: the heard words, a new line at every breath
        out = []
        for a, b, w in heard:
            if out and a - out[-1][1] < 0.55 and len(out[-1][2].split()) < 10:
                out[-1][1:] = [b, out[-1][2] + " " + w]
            else:
                out.append([a, b, w])
        return out
    want = [(norm(w), n) for n, l in enumerate(lines) for w in l.split() if norm(w)]
    m = difflib.SequenceMatcher(None, [w for w, _ in want], [norm(w[2]) for w in heard], autojunk=False)
    at = {}
    for i, j, k in m.get_matching_blocks():
        for x in range(k):
            at[i + x] = heard[j + x]
    out, i = [], 0
    for n, l in enumerate(lines):
        idx = [x for x, (_, y) in enumerate(want) if y == n]
        hit = [(x, at[x]) for x in idx if x in at]
        if len(hit) * 3 >= len(idx) and hit:  # at least a third of the line was heard: the ends are guessed from the speed of the rest
            a, b = hit[0][1][0] - 0.3 * (hit[0][0] - idx[0]), hit[-1][1][1] + 0.3 * (idx[-1] - hit[-1][0])
            out.append([a, b, l])
        else:
            out.append([None, None, l])
    while out and out[0][0] is None and not any(a < next((x[0] for x in out if x[0] is not None), dur) - 1 for a, _, _ in heard):
        del out[0]  # nothing is sung before the first line that was heard: a greeting or a title
    while out and out[-1][0] is None and not any(b > max((x[1] for x in out if x[1] is not None), default=0) + 1 for _, b, _ in heard):
        del out[-1]
    n = 0
    while n < len(out):  # lines that were not understood share the time between their neighbours
        if out[n][0] is None:
            e = n
            while e < len(out) and out[e][0] is None:
                e += 1
            a = out[n - 1][1] if n else max(0, (out[e][0] if e < len(out) else 3 * (e - n)) - 3 * (e - n))
            b = out[e][0] if e < len(out) else min(dur, a + 3 * (e - n))
            if b - a < 0.8 * (e - n):  # no room: they were not sung here
                del out[n:e]
                continue
            step = min(4.5, (b - a) / (e - n))
            for x in range(n, e):
                out[x][:2] = [a + step * (x - n), a + step * (x - n + 1) - 0.1]
            n = e
        else:
            n += 1
    last = 0.0
    for x in out:
        x[0] = min(dur, max(last, x[0]))
        x[1] = min(dur, max(x[0] + 0.3, x[1]))
        last = x[0]
    return [[round(a, 2), round(b, 2), l] for a, b, l in out]


def sections(lines, dur):
    """The scenes of a music video: [{start, end, sung}]. A cut never falls into a sung line, if the line is not too long."""
    units, t = [], 0.0  # (start, end, words) with '' for music only
    for n, (a, b, l) in enumerate(lines):
        a = max(t, a - 0.12)
        if a - t >= 3.5 or (not units and a - t >= 2):
            units.append([t, a, ""])
        elif units:
            units[-1][1] = a
        else:
            a = t
        units.append([a, max(b, a + 0.4), l])
        nxt = lines[n + 1][0] - 0.12 if n + 1 < len(lines) else dur
        t = units[-1][1] = nxt if nxt - b < 3.5 and nxt > a else min(dur, b + 0.5)
    if dur - t > 0.05:
        if units and dur - t < 2:
            units[-1][1] = dur
        else:
            units.append([t, dur, ""])
    out = []
    for a, b, l in units:
        long, w = b - a, l.split()
        parts = max(1, int(-(-long // (LONGEST if l else 8.0))))
        for p in range(parts):
            out.append([a + long * p / parts, a + long * (p + 1) / parts, " ".join(w[len(w) * p // parts:len(w) * (p + 1) // parts])])
    done = []
    for a, b, l in out:
        if done and bool(done[-1][2]) == bool(l) and l and b - done[-1][0] <= LONGEST:
            done[-1][1:] = [b, done[-1][2] + " / " + l]
        elif done and (b - a < SHORTEST or done[-1][1] - done[-1][0] < SHORTEST) and b - done[-1][0] <= LONGEST:  # too short alone
            done[-1][1:] = [b, " / ".join(x for x in (done[-1][2], l) if x)]
        else:
            done.append([a, b, l])
    f = [round(x[0] * FPS) for x in done] + [round(dur * FPS)]
    return [{"n": i + 1, "start": f[i], "end": f[i + 1], "sung": x[2]} for i, x in enumerate(done) if f[i + 1] > f[i]]


# ---------- the tools of the agent ----------
RULES = """How to make a music video (the short rules; the skill about music videos has more):
1. The words tell what happens. Find the story in them: who wants what, what goes wrong, how it ends. Show it in pictures, in the order of the song. What a line says and what the picture shows belong together, but do not only repeat the words: show what is before, behind or after them.
2. Mix two kinds of scenes: the singer sings (sings = the character), and the story goes on (sings = none, lips closed). A real music video is a mix: about 4 of 10 scenes sing, 3 of 10 dance with closed lips (whole body, one movement that ends in a pose), 3 of 10 are story and close details. Every chorus has a singing face and a dance. Never more than two singing scenes in a row in the same place. A scene with music only never has singing.
3. The loudest part gets the biggest picture. The first scene shows the place, the last one the answer.
4. Use 2 to 5 places and come back to them. Each place: one or two sentences with the time of day, one main light and the big things that stand there.
5. In every scene one clear action with a beginning and an end. Neighbouring scenes differ in distance and camera move. close-up for feelings, wide for places and big actions.
6. A person who is not a saved character: give a short first name and one fixed look in 'people' once (age, hair, eyes, clothes with colours, one special mark). In the actions write only the name, the program puts the look in. The same for a big thing like a ship.
7. In a singing scene the singer sings and does nothing difficult: she stands, walks, turns or holds something. What others do belongs into a scene without singing.
8. A saved thing, like a sword, goes into 'prop' in every scene where it is seen.
9. No written words in the picture, nobody looks into the camera, no white flashes.
10. One picture idea that belongs only to this song comes back three to five times and changes each time. A thing that has nothing to do with the words is left out.
11. A singing face is seen from the front, close or medium, never from the side or from behind. After the line say what the singer does with closed lips.
12. Cause and result are two scenes. Write what is seen at the end ("the cup lies broken on the floor"), not the way to it.
13. Dancing: step touch, shoulder hits, arm sweeps, hand signs, a frozen pose. No full spins, flips or hands over the face. The same gesture in every chorus.
14. The song decides the feelings: teasing, proud, crazy, happy, angry, hurt, whatever the line says, at least four different ones in a video. Every face has one that changes once. Do not name it only, say what eyes, brows and mouth do: "one brow goes up, a corner of her mouth lifts". It grows towards the last chorus."""
LANG = {"en": "English", "bg": "Bulgarian", "ru": "Russian", "de": "German", "fr": "French", "es": "Spanish", "it": "Italian", "pt": "Portuguese", "ja": "Japanese", "ko": "Korean", "zh": "Chinese", "tr": "Turkish", "pl": "Polish", "uk": "Ukrainian", "el": "Greek"}
PLANS = "_plans"
LEAD = 12  # frames before a scene that are made and cut off: a clip begins in the pose of its look picture
EARLY = 2  # measured in three clips: the drawn mouth is 2 to 3 frames ahead of the voice


def clock(f):
    return "%d:%04.1f" % (f // FPS // 60, f / FPS % 60)


def tools():
    import bridge, cast
    who = list(cast.people())
    plans = list(read(PLANS) or {})[-3:]
    saved = " Saved plans, newest last: " + ", ".join(f"'{x}'" for x in plans) + "." if plans else ""
    person = {"type": "string", "enum": ["none", *who]} if who else {"type": "string", "enum": ["none", "singer"]}
    return [
        {"name": "listen_song", "description": "First step for a music video from a song the user attached. Tells when each line is sung and how the song is cut into scenes. The lyrics are taken from the user's message by themselves: never repeat them.",
         "inputSchema": {"type": "object", "properties": {"song": {"type": "string", "description": "Name of the attached song."}}, "required": ["song"]}},
        {"name": "plan_music_video", "description": "Second step: saves what is seen in each scene of the song. At most 12 scenes in one call; call it again with the same title for the next ones. The user's own song is used as the sound.",
         "inputSchema": {"type": "object", "properties": {
             "title": {"type": "string"}, "song": {"type": "string"}, "style": {"type": "string", "enum": ["photo", "anime"]}, "shape": {"type": "string", "enum": ["wide", "tall"]},
             "story": {"type": "string", "description": "In English, 2 or 3 sentences: the story of the video and its ending."},
             "people": {"type": "array", "items": {"type": "object", "properties": {"name": {"type": "string"}, "look": {"type": "string"}}, "required": ["name", "look"]}, "description": "Everybody and every big thing that is not saved, with one fixed look."},
             "places": {"type": "array", "items": {"type": "object", "properties": {"id": {"type": "string"}, "text": {"type": "string"}}, "required": ["id", "text"]}},
             "scenes": {"type": "array", "maxItems": 12, "description": "Leave empty to read the saved plan.", "items": {"type": "object", "properties": {
                 "n": {"type": "integer", "description": "Number of the scene from listen_song."}, "place": {"type": "string", "description": "id of a place"},
                 "who": {"type": "array", "items": {"type": "string", **({"enum": who} if who else {})}, "description": "Saved characters in the picture. Empty for none."},
                 **({"prop": {"type": "string", "enum": ["none", *cast.things()]}} if cast.things() else {}),
                 "sings": {**person, "description": "Who sings the words of this scene in the picture, or none."},
                 "camera": {"type": "string", "enum": list(bridge.CAMERAS)}, "move": {"type": "string", "enum": list(bridge.MOVES)}, "angle": {"type": "string", "enum": list(bridge.ANGLES)},
                 "action": {"type": "string", "description": "In English, 1 or 2 sentences: who is left and right, one clear action, where they look and how it ends."},
                 "kind": {"type": "string", "enum": ["sing", "dance", "story"], "description": "What the scene is for. Mix them, every chorus has sing and dance."},
                 "face": {"type": "string", "description": "In English, the feeling as eyes, brows, mouth and breath do it, first and then: 'first her brows are pulled down, then one corner of her mouth lifts'. Only for a picture without a face: none."}},
                 "required": ["n", "place", "who", "kind", "sings", "camera", "action", "face"]}}},
             "required": ["title", "scenes"]}},
        {"name": "make_music_video", "description": "Last step, only after the user has read the plan and said yes: makes the scenes and puts them under the song. It may be a part of the song, for example first 4 and last 9." + saved,
         "inputSchema": {"type": "object", "properties": {"title": {"type": "string"}, "first": {"type": "integer"}, "last": {"type": "integer"}}, "required": ["title"]}}]


def short_call(k):
    """A plan from an earlier turn without its scenes; plan_music_video with no scenes reads them again."""
    if k["function"]["name"] != "plan_music_video":
        return k
    try:
        a = json.loads(k["function"]["arguments"])
        a = {x: a[x] for x in ("title", "song") if x in a} | {"scenes": (a.get("scenes") or [])[:1]}
    except (ValueError, TypeError, AttributeError):
        return k
    return {**k, "function": {**k["function"], "arguments": json.dumps(a, ensure_ascii=False)}}


def find(name):
    name = str(name or "").strip()
    if read(name) and name != PLANS:
        return name
    low = [f[:-5] for f in os.listdir(DIR) if f.endswith(".json") and f != PLANS + ".json"] if os.path.isdir(DIR) else []
    return next((x for x in low if norm(name) and norm(name) in norm(x)), "")


def listen_song(a):
    name = find(a.get("song"))
    if not name:
        return "There is no such song. Ask the user to drop the sound file into the chat.", True
    t = time.time()
    while read(name)["state"] == "listening" and time.time() - t < 600:
        time.sleep(0.5)
    d = read(name)
    if d["state"] == "no listener":
        return "Making a video for a song does not work on this computer yet: it needs two extra parts (openai-whisper and demucs) that this version does not install by itself. Say exactly that to the user, and offer a normal clip or film instead.", True
    if d["state"] != "ready":
        return "I could not listen to this song: " + d.get("error", d["state"]), True
    lyrics = a.get("_lyrics") or d.get("lyrics") or ""
    d["lyrics"], d["sections"] = lyrics, sections(align(d["words"], lyrics, d["seconds"]), d["seconds"])
    write(name, d)
    return (f"Song '{name}', {clock(d['seconds'] * FPS)} long, {len(d['sections'])} scenes" + ("" if lyrics else ". There were no lyrics, so the words below are only what I heard and may be wrong") + ":\n"
            + "\n".join(f"{s['n']}. {clock(s['start'])}-{clock(s['end'])} {s['sung'] or '(music only)'}" for s in d["sections"]) + "\n\n" + RULES
            + "\nNow think of the story and call plan_music_video, 12 scenes at a time, until every scene is planned."), False


def plan_music_video(a):
    import bridge, cast, rules
    title = bridge.film_name(a.get("title"))
    before = (read(PLANS) or {}).get(title) or {}
    name = find(a.get("song")) or before.get("song", "")
    if before and not a.get("scenes"):
        return "Story: " + before["story"] + "\nPeople: " + json.dumps(before.get("people", {}), ensure_ascii=False) + "\nPlaces: " + ", ".join(before["places"]) + "\n" + "\n".join(f"{n}. {x['place']}, sings {x['sings']}, {x['camera']}: {x['action']}" for n, x in sorted(before["scenes"].items(), key=lambda i: int(i[0]))), False
    d = read(name) if name else None
    if not d or not d.get("sections"):
        return "Call listen_song first.", True
    if not title:
        return "Give the video a title.", True
    old = (read(PLANS) or {}).get(title) or {}
    p = {"song": name, "style": a.get("style") if a.get("style") in ("photo", "anime") else old.get("style", "anime"), "tall": a.get("shape", "tall" if old.get("tall") else "wide") == "tall",
         "story": cast.line(a.get("story"), 700) if len(str(a.get("story") or "")) >= 40 or not old.get("story") else old["story"], "places": dict(old.get("places", {})), "people": dict(old.get("people", {})), "scenes": dict(old.get("scenes", {})) if old.get("song") == name else {}, "asked": a.get("_asked", 0), "chat": a.get("_chat", "")}
    for x in a.get("places") or []:
        if isinstance(x, dict) and len(str(x.get("text") or "")) >= 15:
            p["places"][str(x.get("id"))] = cast.line(x["text"], 500)
    for x in a.get("people") or []:
        if isinstance(x, dict) and norm(str(x.get("name") or "")) and len(str(x.get("look") or "")) >= 10:
            p["people"][cast.line(x["name"], 40)] = cast.line(x["look"], 300).rstrip(".")
    people, sec = cast.people(), {s["n"]: s for s in d["sections"]}
    new = {}
    for s in a.get("scenes") or []:
        try:
            n = int(s.get("n"))
        except (TypeError, ValueError, AttributeError):
            return "Every scene needs its number n.", True
        if n not in sec:
            return f"The song has scenes 1 to {len(sec)}, there is no scene {n}.", True
        if str(s.get("place")) not in p["places"]:
            return f"Scene {n}: 'place' must be the id of a described place. Known: {', '.join(p['places']) or 'none'}.", True
        who = list(dict.fromkeys(str(w).lower() for w in ([s["who"]] if isinstance(s.get("who"), str) else s.get("who") or []) if str(w).lower() not in ("none", "")))
        sings = str(s.get("sings") or "none").lower()
        if bad := [w for w in who if w not in people]:
            return f"Scene {n}: unknown character '{bad[0]}'. Saved: {', '.join(people) or 'none; describe the person in action and leave who empty'}.", True
        if sings not in ("none", "singer") and sings not in people:
            return f"Scene {n}: 'sings' must be a saved character or none.", True
        if sings in people and sings not in who:
            who.append(sings)
        act = cast.line(s.get("action"), 700)
        if len(act) < 15 or s.get("camera") not in bridge.CAMERAS:
            return f"Scene {n}: action needs a full sentence and camera must be one of {', '.join(bridge.CAMERAS)}.", True
        face = cast.line(s.get("face"), 300)
        if (who or sings != "none") and len(face) < 15:
            return f"Scene {n}: say in 'face' what the eyes, brows and mouth do, first and then. Not only the name of a feeling.", True
        kind = s["kind"] if s.get("kind") in ("sing", "dance", "story") else "sing" if sings != "none" else "story"
        new[str(n)] = {"kind": kind, "face": face if len(face) >= 15 else "", "place": str(s["place"]), "who": who, "sings": sings if sec[n]["sung"] else "none", "camera": s["camera"],
                       "move": s["move"] if s.get("move") in bridge.MOVES else "", "angle": s["angle"] if s.get("angle") in bridge.ANGLES else "", "action": act, "prop": s["prop"] if s.get("prop") in cast.things() else "none"}
    if bridge.BLOCKED.search(json.dumps([p["story"], p["places"], p["people"], new])):
        return "No sexual clips and no minors. Change the scene.", True
    if bad := rules.forbidden(p["story"], p["places"], p["people"], [x["action"] + " " + x["face"] for x in new.values()]):
        return bad, True
    asked = any(x.get("asked") for x in p["scenes"].values())
    p["scenes"].update(new)
    dull = "" if [n for n in sec if str(n) not in p["scenes"]] or asked else mixed(p["scenes"])
    with LOCK:
        all_ = read(PLANS) or {}
        all_.pop(title, None)
        all_[title] = p
        write(PLANS, all_)
    left = [n for n in sec if str(n) not in p["scenes"]]
    if left:
        return f"Saved. Still without a picture: scenes {', '.join(map(str, left))}. Call plan_music_video again with title '{title}' for the next ones, with only title, song, style, a one-word story and the new scenes (the story, people and places are remembered), or stop here if the user only wants a part.", False
    if dull:
        return f"The plan is saved, but it is not a real music video yet: {dull} Change some scenes with plan_music_video, same title, only the scenes that change.", False
    mins = round(len(sec) * 4.5)
    return (f"The whole plan '{title}' is saved: {len(sec)} scenes, about {mins // 60} h {mins % 60} min to make. Now tell the user in their language, briefly: the story, which parts are sung in the picture, and how long it takes. "
            "Ask if you should start with the whole song or first with a part of 3 or 4 scenes as a test. Do not call make_music_video before the user answers."), False


def mixed(scenes):
    """What is missing in the mix of singing, dancing and story, or an empty text. Only said once per plan, so the user's own wish wins."""
    k = [scenes[n].get("kind") for n in sorted(scenes, key=int)]
    if len(k) < 8 or not all(k) or any(x.get("asked") for x in scenes.values()):
        return ""
    for x in scenes.values():
        x["asked"] = True
    out = []
    if k.count("dance") < len(k) / 6:
        out.append("there is almost no dancing.")
    if k.count("sing") < len(k) / 5:
        out.append("the singing face is hardly seen.")
    three = next((i + 1 for i in range(len(k) - 2) if k[i] == k[i + 1] == k[i + 2]), 0)
    if three:
        out.append(f"from scene {three} on, three scenes in a row are of the same kind ({k[three - 1]}).")
    return " ".join(out)


def with_looks(text, people):
    """Puts the fixed look behind the first mention of every person who is not saved. Long names first: 'Old Kael' is not 'Kael'."""
    if not people:
        return text
    look, seen = {n.lower(): v for n, v in people.items()}, set()

    def put(m):
        n = m.group(0).lower()
        if n in seen:
            return m.group(0)
        seen.add(n)
        return f"{m.group(0)} ({look[n]})"
    return re.sub(r"\b(?:" + "|".join(re.escape(n) for n in sorted(people, key=len, reverse=True)) + r")\b", put, text, flags=re.I)


def make_music_video(a):
    import bridge, cast, ext
    title = bridge.film_name(a.get("title"))
    p = (read(PLANS) or {}).get(title)
    if not p:
        return "There is no such plan. Call plan_music_video first.", True
    if a.get("_chat", "") == p.get("chat", "") and a.get("_asked", 1) <= p.get("asked", 0):
        return "Wait: show the plan to the user first and ask. Start only after their answer.", True
    d = read(p["song"])
    try:
        first, last = int(a.get("first") or 1), int(a.get("last") or len(d["sections"]))
    except (TypeError, ValueError):
        return "first and last must be numbers of scenes.", True
    part = [s for s in d["sections"] if first <= s["n"] <= last]
    if not part:
        return f"The song has scenes 1 to {len(d['sections'])}.", True
    if lost := [s["n"] for s in part if str(s["n"]) not in p["scenes"]]:
        return f"Scenes {', '.join(map(str, lost))} have no plan yet. Call plan_music_video for them.", True
    lora, bad = bridge.pick_lora(a)
    if bad:
        return bad, True
    style = lora["style"] if lora and lora["use"] != "image" and lora["style"] else p["style"]
    with bridge.LOCK:
        jobs = bridge.load()
        if any(j.get("film") == title and j["state"] in ("waiting", "sent") for j in jobs):
            return "This video is already being made.", True
        for j in jobs:  # an older part is a film of its own
            if j.get("film") == title:
                j["joined"] = True
        num, made = max([j["job"] for j in jobs], default=0), []
        for s in part:
            x, num, size = p["scenes"][str(s["n"])], num + 1, s["end"] - s["start"]
            frames = 5 + 17 * max(6, -(-(size + LEAD - 5) // 17))
            sings = x["sings"] if s["sung"] else "none"
            words = re.sub(r"[<>\[\]]", "", s["sung"].replace(" / ", " "))
            act = with_looks(x["action"], p.get("people", {}))
            if x.get("face"):
                act = act.rstrip(". ") + ". The face shows it, small and real: " + x["face"].rstrip(". ") + "."
            if x.get("kind") == "dance":
                act += " The dance is one clear movement on the beat, with the whole body, and ends in a still pose."
            thing = x.get("prop", "none")
            if thing != "none" and x["who"] and not re.search(rf"\b{re.escape(cast.things()[thing]['name'])}\b", act, re.I):  # a thing that no sentence names is not drawn
                act = act.rstrip(".") + f". {cast.people()[x['who'][0]]['name']} holds the {cast.things()[thing]['name'].lower()} in one hand the whole time."
            act += " All eyes stay on the people and things in the scene, past the camera. The light stays even and soft the whole time: a cut or a hit shows only moving metal, cloth, splinters and dust."
            if sings == "none":
                act += " Nobody speaks or sings, all lips stay closed."
            elif sings == "singer":  # not a saved character
                act += f" This person (S1) sings, with a wide open mouth on the long notes and every word clearly shaped by the lips: <d>[English] {words}</d>"
            camera, move = x["camera"], x["move"]
            if sings != "none":  # a small mouth cannot be seen singing
                camera, move = ("medium" if camera == "wide" else camera), ("still" if camera == "close-up" else move)
                act += " From the first frame to the last the whole face of the singer, with the complete mouth and chin, is large and clearly visible, in a three-quarter view: the head is turned toward the LEFT edge of the frame and both eyes keep looking at something far beyond that edge."
            shot = {"camera": camera, "angle": x["angle"], "move": move, "action": act, "speaker": sings if sings not in ("none", "singer") else "none",
                    "line": words if sings not in ("none", "singer") else "", "emotion": "with a wide open mouth on the long notes, every word clearly shaped by the lips" if sings != "none" else ""}
            args = {"place": p["places"][x["place"]], "characters": x["who"], "shots": [shot], "prop": x.get("prop", "none"), "sound": "", "music": "", "style": style, "seconds": frames / FPS, "start_picture": "",
                    "quality": ext.settings()["quality"], "mp": ext.settings()["mp"], "film": title, "starts": "", "tall": p["tall"], "lora": lora, "song": {"name": p["song"], "start": s["start"], "frames": size, "lead": LEAD, "sings": sings != "none"}}
            before = next((m for m in made if m["args"]["place"] == args["place"]), made[0] if made and not x["who"] else None)
            made.append({"id": f"{num}-1", "job": num, "kind": "video", "state": "waiting", "look_from": before["id"] if before else "", "args": args, "film": title, "scene": s["n"], "after": "", "time": time.strftime("%H:%M")})
        bridge.save(jobs + made)
    return (f"Clip job {made[0]['job']} saved. {len(made)} scenes of '{title}' are waiting, jobs {made[0]['job']} to {made[-1]['job']}. They start by themselves when you stop talking and take about {round(len(made) * 4.5)} minutes. "
            "Then the video is joined by itself with the user's own song. Finish your message now."), False


CALLS = {"listen_song": listen_song, "plan_music_video": plan_music_video, "make_music_video": make_music_video}


# ---------- the work ----------
def tagged(words, lang):
    """The sung words with their language. A line may change the language in the middle."""
    runs = []
    for w in words.split():
        kind = "c" if re.search("[\u0400-\u04ff]", w) else "l" if re.search("[A-Za-z]", w) else runs[-1][0] if runs else ""
        if runs and kind == runs[-1][0]:
            runs[-1][1].append(w)
        else:
            runs.append((kind, [w]))
    cyr = lang if lang in ("Bulgarian", "Russian", "Ukrainian") else "Russian" if re.search("[ыэё]", words) else "Bulgarian"
    lat = "English" if lang in ("Bulgarian", "Russian", "Ukrainian") else lang
    return " ".join(f"<d>[{cyr if k == 'c' else lat if k == 'l' else lang}] {' '.join(w)}</d>" for k, w in runs)


def dress(g, a, inputs):
    """Changes the graph of a scene: the real voice of the song is the fixed sound of the clip and only the picture is drawn, so the mouth follows every sound."""
    s, c = a["song"], g["cond"]["inputs"]
    lang = LANG.get((read(s["name"]) or {}).get("language"), "English")
    p = re.sub(r"<d>\[English\] (.*?)</d>", lambda m: tagged(m.group(1), lang), c["prompt"].replace(" says in ", " sings in "))
    p = re.sub(r"(overall_soundscape:\s*)[^\n]*", r"\1" + ("Only the singing voice is heard." if s["sings"] else "Quiet natural sounds of the place."), p)
    if s["sings"]:
        alone = os.path.isfile(voice(s["name"]))
        if not alone:
            p = re.sub(r"(non_diegetic_music:\s*)[^\n]*", r"\1The band of the song plays under the singing the whole time.", p)
        os.makedirs(os.path.join(inputs, "studio"), exist_ok=True)
        part = "studio/song_%s_%d%s.wav" % (s["name"], s["start"], "_voice" if alone else "")
        begin = s["start"] - s.get("lead", 0)
        ff("-ss", f"{max(0, begin) / FPS:.5f}", "-t", f"{a['seconds']:.5f}", "-i", voice(s["name"]) if alone else wav(s["name"]), "-ar", "44100", "-af", f"adelay={round(max(0, -begin) * 1000 / FPS)}:all=1,apad",
           "-t", f"{a['seconds']:.5f}", os.path.join(inputs, part), check=True)
        g["song"] = {"class_type": "LoadAudio", "inputs": {"audio": part}}
        g["parts"] = {"class_type": "LTXVSeparateAVLatent", "inputs": {"av_latent": ["cond", 1]}}
        g["heard"] = {"class_type": "VAEEncodeAudio", "inputs": {"audio": ["song", 0], "vae": ["avae", 0]}}
        g["zero"] = {"class_type": "SolidMask", "inputs": {"value": 0.0, "width": 64, "height": 64}}
        g["fixed"] = {"class_type": "SetLatentNoiseMask", "inputs": {"samples": ["heard", 0], "mask": ["zero", 0]}}
        g["sing"] = {"class_type": "LTXVConcatAVLatent", "inputs": {"video_latent": ["parts", 0], "audio_latent": ["fixed", 0]}}
        g["run"]["inputs"]["latent_image"] = ["sing", 0]
    c["prompt"] = p
    return g


def join(jobs, title, path_of, out):
    """All scenes in the order of the song, cut to the frame, with the untouched song as the sound. A scene that failed is filled by the picture before it."""
    jobs = sorted(jobs, key=lambda j: j["args"]["song"]["start"])
    good = [j for j in jobs if j["state"] == "done" and j.get("files")]
    if not good:
        raise RuntimeError("Нито една сцена не стана.")
    want, w, h = {}, *pixels.canvas(pixels.of(jobs[0]), bool(jobs[0]["args"].get("tall")))
    for j in jobs:
        own = j if j in good else next((x for x in reversed(good) if x["args"]["song"]["start"] < j["args"]["song"]["start"]), good[0])
        want[own["id"]] = want.get(own["id"], 0) + j["args"]["song"]["frames"]
    cmd, graph, use = [], "", [j for j in good if j["id"] in want]
    for n, j in enumerate(use):
        g = j["args"]["song"]
        cut = max(0, g.get("lead", 0) - (EARLY if g["sings"] else 0))
        cmd += ["-i", path_of(j)]
        graph += f"[{n}:v]fps={FPS},scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:-1:-1,setsar=1,tpad=stop=-1:stop_mode=clone,trim=start_frame={cut}:end_frame={cut + want[j['id']]},setpts=PTS-STARTPTS[v{n}];"
    start, total = jobs[0]["args"]["song"]["start"], sum(want.values())
    graph += "".join(f"[v{n}]" for n in range(len(use))) + f"concat=n={len(use)}:v=1:a=0[v]"
    r = ff(*cmd, "-ss", f"{start / FPS:.5f}", "-t", f"{total / FPS:.5f}", "-i", wav(jobs[0]["args"]["song"]["name"]), "-filter_complex", graph, "-map", "[v]", "-map", f"{len(use)}:a",
           "-c:v", "libx264", "-crf", "16", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "320k", out + ".part.mp4")
    if r.returncode:
        raise RuntimeError("Клипът не се сглоби: " + r.stderr.decode(errors="replace")[-200:])
    os.replace(out + ".part.mp4", out)
    return out
