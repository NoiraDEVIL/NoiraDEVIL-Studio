"""Builds NoiraDEVIL Studio.exe with the compiler that is part of Windows. Give the unpacked WebView2 package (nuget.org, Microsoft.Web.WebView2) as the argument."""
import os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), "NoiraDEVIL Studio.exe")
lib = os.path.join(os.path.abspath(sys.argv[1]), "lib", "net462")
core, forms = (os.path.join(lib, f"Microsoft.Web.WebView2.{n}.dll") for n in ("Core", "WinForms"))
csc = os.path.join(os.environ["WINDIR"], r"Microsoft.NET\Framework64\v4.0.30319\csc.exe")
sys.exit(subprocess.run([csc, "/nologo", "/target:winexe", "/platform:x64", "/optimize+", "/out:" + OUT, "/win32icon:" + os.path.join(os.path.dirname(HERE), "ui", "icon.ico"),
    "/win32manifest:" + os.path.join(HERE, "app.manifest"), "/r:" + core, "/r:" + forms, "/r:System.Windows.Forms.dll", "/r:System.Drawing.dll",
    "/resource:" + core + ",Microsoft.Web.WebView2.Core.dll", "/resource:" + forms + ",Microsoft.Web.WebView2.WinForms.dll", os.path.join(HERE, "Studio.cs"), os.path.join(HERE, "Charm.cs")]).returncode)
