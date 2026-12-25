"""Opens NoiraDEVIL Studio: starts the program if it is not running and shows its window."""
import os, subprocess, sys, time, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__))
URL = "http://127.0.0.1:" + os.environ.get("STUDIO_PORT", "8195") + "/"


def alive():
    try:
        urllib.request.urlopen(URL, timeout=2).read()
        return True
    except OSError:
        return False


own = os.path.join(HERE, "NoiraDEVIL Studio.exe")
if "edge" not in sys.argv[1:] and os.path.isfile(own) and os.path.isfile(os.path.join(HERE, "lib", "WebView2Loader.dll")):  # its own window
    subprocess.Popen([own], cwd=HERE)
    sys.exit()
if not alive():
    subprocess.Popen([sys.executable, "-I", "-X", "utf8", os.path.join(HERE, "app.py")], cwd=HERE, creationflags=0x08000000)
    for _ in range(40):
        if alive():
            break
        time.sleep(0.5)
edge = next((p for p in (os.path.join(os.environ.get(k, ""), r"Microsoft\Edge\Application\msedge.exe") for k in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")) if os.path.isfile(p)), "")
if edge:
    subprocess.Popen([edge, "--app=" + URL, "--user-data-dir=" + os.path.join(HERE, "window"), "--no-first-run", "--no-default-browser-check", "--window-size=1440,900"])
else:
    os.startfile(URL)
