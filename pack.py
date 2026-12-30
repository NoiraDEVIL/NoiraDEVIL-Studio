"""Makes a clean package for other people: only the program, never chats, pictures, characters or settings."""
import json, os, sys, zipfile
HERE = os.path.dirname(os.path.abspath(__file__))
FILES = ["app.py", "discord.py", "brain.py", "bridge.py", "cast.py", "check.py", "review.py", "loras.py", "rules.py", "update.py", "finder.py", "web.py", "titles.py", "lib/node_Noira_H3_LongTake.py", "lib/anim_title.exe", "lib/wgpu_native.dll", "lib/anim_title.blood", "lib/anim_effect.exe", "lib/anim_effect.blood", "lib/anim_card.exe", "lib/anim_card.blood", "lib/Bloodshot LICENSES.txt", "version.json", "LICENSE.txt", "engine.py", "ext.py", "start.pyw", "NoiraDEVIL Studio.exe", "NoiraDEVIL Studio.cmd", "README.txt",
         "lib/WebView2Loader.dll", "lib/WebView2 LICENSE.txt", "lib/WebView2 NOTICE.txt", "lib/skill_fights.md", "lib/skill_story.md", "lib/skill_camera.md", "lib/skill_continuity.md", "lib/skill_voice.md", "lib/skill_songs.md", "lib/skill_musicvideo.md", "lib/listen.py", "lib/voice.py", "song.py", "sheets.py", "loops.py", "ultra.py", "pixels.py", "magi.py", "lib/magi_finish.py", "lib/skill_magi2.md", "lib/node_MiniMaxH3_Loop.py", "talk.py", "lib/hear.py", "lib/ear.py", "lib/noira.py", "lib/noira_voice.pt", "lib/lead_bg.wav", "lib/lead_ru.wav", "lib/say.ps1", "shell/Studio.cs", "shell/Charm.cs", "shell/app.manifest", "shell/build.py"]
FILES += ["ui/" + f for f in ("index.html", "style.css", "app.js", "settings.js", "effects.js", "pc.js", "voice.js", *(f"fx_{k}.webp" for k in ("title", "fire", "lightning", "embers", "ring", "ball", "crystal", "chart", "credits", "lines")), "lang.js", "ru.js", "logo.png", "signature.png", "icon.ico", "icon.png", "hero.webp", "looks.css", "blade.webp", "key_film.webp", "key_photo.webp", "key_clip.webp", "key_cast.webp", "key_wild.webp", "key_short.webp", "key_title.webp", "anime_title.webp", "anime_short.webp", "casino_table.webp", "tape_room.webp", "anime_film.webp", "anime_photo.webp", "anime_clip.webp", "anime_cast.webp", "anime_wild.webp")]
out = os.path.join(HERE, "package", f"NoiraDEVIL-Studio-{json.load(open(os.path.join(HERE, 'version.json')))['version']}.zip")
os.makedirs(os.path.dirname(out), exist_ok=True)
sys.path.insert(0, HERE)
import update  # versions from 1.0.2 on refuse a package with any other name in it
if bad := [f for f in FILES if not update.OURS.fullmatch(f)]:
    sys.exit(f"the updater would refuse: {bad}")
me = os.path.expanduser("~").replace("\\", "/").lower()
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for f in FILES:
        with open(os.path.join(HERE, f), "rb") as h:
            data = h.read()
        if me.encode() in data.replace(b"\\", b"/").lower():
            sys.exit(f"{f} holds a personal path, nothing was packed")
        z.writestr("NoiraDEVIL Studio/" + f, data)
print(out, round(os.path.getsize(out) / 1e6, 1), "MB")
