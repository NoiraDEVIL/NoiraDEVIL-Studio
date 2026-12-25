"""Makes a clean package for other people: only the program, never chats, pictures, characters or settings."""
import json, os, sys, zipfile
HERE = os.path.dirname(os.path.abspath(__file__))
FILES = ["app.py", "brain.py", "bridge.py", "cast.py", "check.py", "loras.py", "rules.py", "update.py", "finder.py", "version.json", "LICENSE.txt", "engine.py", "ext.py", "start.pyw", "NoiraDEVIL Studio.exe", "NoiraDEVIL Studio.cmd", "README.txt",
         "lib/WebView2Loader.dll", "lib/WebView2 LICENSE.txt", "lib/WebView2 NOTICE.txt", "lib/skill_fights.md", "lib/skill_story.md", "lib/skill_camera.md", "shell/Studio.cs", "shell/app.manifest", "shell/build.py"]
FILES += ["ui/" + f for f in ("index.html", "style.css", "app.js", "settings.js", "lang.js", "ru.js", "logo.png", "signature.png", "icon.ico", "icon.png", "hero.webp", "looks.css", "blade.webp", "key_film.webp", "key_photo.webp", "key_clip.webp", "key_cast.webp", "key_wild.webp", "key_short.webp", "anime_short.webp", "casino_table.webp", "tape_room.webp", "anime_film.webp", "anime_photo.webp", "anime_clip.webp", "anime_cast.webp", "anime_wild.webp")]
out = os.path.join(HERE, "package", f"NoiraDEVIL-Studio-{json.load(open(os.path.join(HERE, 'version.json')))['version']}.zip")
os.makedirs(os.path.dirname(out), exist_ok=True)
me = os.path.expanduser("~").replace("\\", "/").lower()
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for f in FILES:
        with open(os.path.join(HERE, f), "rb") as h:
            data = h.read()
        if me.encode() in data.replace(b"\\", b"/").lower():
            sys.exit(f"{f} holds a personal path, nothing was packed")
        z.writestr("NoiraDEVIL Studio/" + f, data)
print(out, round(os.path.getsize(out) / 1e6, 1), "MB")
