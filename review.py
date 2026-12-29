"""Looks at a finished film once and says where a character is there twice or has changed sides. Makes a scene again when the user wants it."""
import base64, json, os, re, shutil, subprocess, tempfile, time, traceback
import brain, bridge, cast, engine

TIMES = 8  # pictures of each clip


def pictures(clip, folder):
    n = max(1, bridge.frames_of(clip))
    out = []
    for i in range(TIMES):
        t = (i + 0.5) * n / 24 / TIMES
        f = os.path.join(folder, f"{i}.jpg")
        subprocess.run([engine.ffmpeg(), "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", clip, "-frames:v", "1", "-vf", "scale=896:-2", f], stdin=subprocess.DEVNULL, creationflags=bridge.NOWIN, timeout=60)
        if os.path.isfile(f):
            with open(f, "rb") as h:
                out.append((t, base64.b64encode(h.read()).decode()))
    return out


def question(who):
    letters = "ABCDEFGH"[:len(who)]
    return "\n".join(f"{a} = {c['look'].strip()[0].lower() + c['look'].strip()[1:]}." for a, c in zip(letters, who)) + (
        "\nLook at the whole picture, also at the middle and the background. List every person you see from left to right, one letter for each body: "
        + ", ".join(letters) + ", or X for anybody else. If the same person is there twice, write the letter twice. Answer only with the letters, separated by commas.")


def judge(seen, n):
    """seen: [(second, 'AB')]. Only what is there in at least two pictures counts, because one look can be wrong."""
    out = []
    for i, a in enumerate("ABCDEFGH"[:n]):
        t = [s for s, x in seen if x.count(a) > 1]
        if len(t) > 1:
            out.append(("twice", i, t[0]))
    for i in range(n):
        for k in range(i + 1, n):
            a, b = "ABCDEFGH"[i], "ABCDEFGH"[k]
            side = [(s, x.index(a) < x.index(b)) for s, x in seen if x.count(a) == 1 and x.count(b) == 1]
            first = [v for _, v in side[:2]]
            other = [s for s, v in side if len(first) == 2 and first[0] == first[1] != v]
            if len(other) > 1:
                out.append(("sides", i, other[0]))
    return out


def look(job, stop=lambda: False):
    """What is wrong in one clip: [(kind, name, second)]. None: it could not be looked at."""
    who = [cast.people()[c] for c in job["args"].get("characters", []) if c in cast.people()]
    if not who or not brain.sees():
        return None
    d, seen = tempfile.mkdtemp(prefix="noira_check_"), []
    try:
        for t, pic in pictures(bridge.job_file(job), d):
            if stop():
                return None
            answer = re.sub(r"[^A-HX]", "", brain.glance(pic, question(who)).upper())
            seen.append((t, answer))
        return [(k, who[i]["name"], s) for k, i, s in judge(seen, len(who))]
    finally:
        shutil.rmtree(d, ignore_errors=True)


def again(num):
    """Makes one scene again. The scenes that go on from it are made again too, and the film is joined again. The old film stays."""
    with bridge.LOCK:
        jobs = bridge.load()
        j = next((x for x in jobs if str(x["job"]) == str(num) and x.get("kind") == "video"), None)
        if not j or j["state"] not in ("done", "failed", "cancelled"):
            raise ValueError("Този клип още се прави.")
        ids = {j["id"]}
        for x in jobs:  # in order, so a chain is followed to its end
            if x.get("after") in ids:
                ids.add(x["id"])
        if any(x["id"] in ids and x["state"] in ("waiting", "sent") for x in jobs):
            raise ValueError("Този клип още се прави.")
        run, mine = 0, {}  # a title can be used for two films: each one begins with its own first scene
        for x in jobs:
            if j.get("film") and x.get("film") == j["film"] and x.get("kind") == "video":
                run += x.get("scene") == 1 and x["state"] not in ("failed", "cancelled")
                mine[x["id"]] = run
        for x in jobs:
            if x["id"] in mine and mine[x["id"]] == mine[j["id"]]:
                x["joined"] = False
            if x["id"] in ids:
                x.update(state="waiting", files=[], error="", tries=0)
                x.pop("prompt_id", None)
        bridge.save(jobs)
    return len(ids)


# ---------- by itself, when everything is finished ----------
SEEN = os.path.join(brain.HERE, "reviewed.json")
SAYS = {"bg": ("Прегледах „{}“.", "Клипът", "Сцена {}", "около секунда {} {} се вижда два пъти", "около секунда {} героите са си сменили местата", "Не видях двойници и сменени места. Ръцете и дребните неща провери ти."),
        "ru": ("Я просмотрел «{}».", "Клип", "Сцена {}", "около {}-й секунды {} видно два раза", "около {}-й секунды герои поменялись местами", "Двойников и перепутанных мест не заметил. Руки и мелочи проверь сам."),
        "en": ("I looked through “{}”.", "The clip", "Scene {}", "around second {} {} is there twice", "around second {} the characters have changed sides", "I saw no doubles and no changed sides. Please check hands and small things yourself.")}
TOOL = {"type": "function", "function": {"name": "make_again", "description": "Makes a finished clip or one scene of a finished film again with the same plan, for example because a character is there twice. The film is joined again by itself. Only when the user asks for it.",
        "parameters": {"type": "object", "properties": {"job": {"type": "integer", "description": "The job number of the clip."}}, "required": ["job"]}}}


def use(a):
    try:
        n = again(a.get("job"))
    except ValueError:
        return "There is no finished clip with this number, or it is still being made.", True
    return f"{n} clip(s) will be made again, about 6 to 8 minutes each. It starts by itself when you stop talking.", False


def known():
    try:
        with open(SEEN, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def remember(d):
    with open(SEEN + ".tmp", "w", encoding="utf-8") as f:
        json.dump(d, f)
    os.replace(SEEN + ".tmp", SEEN)


def mark(j):
    return j["files"][-1] if j.get("files") else ""


def due(jobs, old):
    """The newest film or clip that is finished and was not looked at in this form yet."""
    groups = {}
    for j in jobs:
        if j.get("kind") == "video" and j.get("args"):
            groups.setdefault(j.get("film") or j["id"], []).append(j)
    for part in reversed(list(groups.values())):
        if part[0].get("film") and len(part) > 1 and not all(j.get("joined") for j in part):
            continue
        new = [j for j in part if j["state"] == "done" and mark(j) and old.get(j["id"]) != mark(j)]
        if new:
            return new
    return []


def text(new, found, lang):
    s = SAYS.get(lang, SAYS["en"])
    title = new[0].get("film") or s[1]
    out = [s[0].format(title) if new[0].get("film") else ""]
    for j, bad in found:
        for kind, name, t in bad:
            where = s[2].format(j["scene"]) if j.get("scene") else s[1]
            out.append(f"{where}: " + (s[3].format(round(t), name) if kind == "twice" else s[4].format(round(t))) + ".")
    if not any(b for _, b in found):
        out.append(s[5])
    return " ".join(x for x in out if x)


def loop(busy, say, settings):
    """busy(): somebody talks or something is being made. say(jobs, text, fix): writes into the conversation."""
    tries = {}
    while True:
        time.sleep(5)
        try:
            jobs, old = bridge.load(), known()
            if old is None:  # the clips from before this check existed are left alone
                remember({j["id"]: mark(j) for j in jobs if j.get("kind") == "video"})
                continue
            if not settings()["review"] or not brain.sees() or busy() or brain.card_taken():
                continue
            new = due(jobs, old)
            if not new:
                continue
            was, found = brain.running(), []
            key = new[0]["id"] + mark(new[0])
            tries[key] = tries.get(key, 0) + 1
            try:
                found = [(j, look(j, busy)) for j in new]
            except (RuntimeError, OSError, subprocess.SubprocessError):
                found = [(new[0], None)]
            if any(b is None for _, b in found) and tries[key] < 3 and any(c in cast.people() for j in new for c in j["args"].get("characters", [])):
                continue  # interrupted: later again
            remember({**old, **{j["id"]: mark(j) for j in new}})
            found = [(j, b) for j, b in found if b is not None]
            if found:
                say([j["job"] for j in new], text(new, found, settings()["lang"]), [{"job": j["job"], "scene": j.get("scene") or 0} for j, b in found if b])
            if not was and not busy() and not brain.state["active"]:
                brain.stop_model()  # the card is free again, as before
        except Exception:
            traceback.print_exc()
