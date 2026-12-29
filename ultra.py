"""Ultra fast clips: 2 steps with pi-H3 1.5 instead of 4. It adds to bridge.py without changing it."""
import bridge
import engine
import ext

SIGMAS = "1.0, 0.857143, 0"  # the author's schedule for 2 steps: shift 12 and a last step of half size
MINUTES = "about 6 minutes"


def lora():
    return engine.model("loras", *engine.ULTRA)


def quick(g, name):
    """Changes the finished ComfyUI graph of a 4-step clip into one of 2 steps."""
    if name and "lora" in g and g["sig"]["class_type"] == "ManualSigmas":
        g["lora"]["inputs"]["lora_name"] = name
        g["sig"]["inputs"]["sigmas"] = SIGMAS
    return g


def install():
    tools0, make0, build0 = bridge.tools, bridge.CALLS["make_video"], bridge.build_video

    def tools():
        t = tools0()
        for x in t:
            if x["name"] == "make_video":
                x["inputSchema"]["properties"]["quality"] = {"type": "string", "enum": ["ultra", "fast", "best"], "description": "Leave it out: the user has chosen it in the window. Set it only if the user asks for it in words: "
                                                             "ultra (ultra fast, 2 steps) is the quickest and good for trying an idea, fast has 4 steps, best has 50 steps and takes several times longer."}
        return t

    def make_video(a):
        a = dict(a)
        asked = a.get("quality") == "ultra"
        if asked:
            a["quality"] = "fast"
        with bridge.LOCK:
            before = {j["id"] for j in bridge.load()}
            text, bad = make0(a)
            if bad:
                return text, bad
            jobs, here, used = bridge.load(), bool(lora()), False
            for j in jobs:
                if j["id"] not in before and j.get("kind") == "video" and (asked or j["args"].get("quality") == "ultra"):
                    j["args"] = {**j["args"], "quality": "ultra" if here else "fast"}
                    used = True
            if used:
                bridge.save(jobs)
        if used and here:
            text = text.replace(MINUTES, "about 4 minutes") + " It is made ultra fast, with 2 steps."
        elif used:
            text += " The part for ultra fast clips is not installed yet, so this one is made with 4 steps. Tell the user: Settings, Setup, 'Ultra fast clips' downloads it (0.58 GB)."
        return text, bad

    def build_video(a, *more, **named):
        g = build0(a, *more, **named)
        return quick(g, lora()) if a.get("quality") == "ultra" else g

    bridge.tools, bridge.build_video = tools, build_video
    bridge.CALLS["make_video"] = make_video
