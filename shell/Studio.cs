// The window of NoiraDEVIL Studio: starts the program and shows it in its own frame. Built by build.py with the compiler that is part of Windows.
using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Net;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

[assembly: AssemblyTitle("NoiraDEVIL Studio")]
[assembly: AssemblyProduct("NoiraDEVIL Studio")]
[assembly: AssemblyVersion("1.0.0.0")]

static class Start
{
    public static readonly string Here = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\');
    public static readonly string Port = Environment.GetEnvironmentVariable("STUDIO_PORT") ?? "8195";
    public static string Shot = "";   // --check file.png: stays off the screen, takes a picture and closes

    [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr h);
    [DllImport("user32.dll")] static extern bool ShowWindow(IntPtr h, int how);
    [DllImport("user32.dll")] static extern bool IsIconic(IntPtr h);
    [DllImport("shell32.dll", CharSet = CharSet.Unicode)] static extern int SetCurrentProcessExplicitAppUserModelID(string id);

    [STAThread]
    static int Main(string[] args)
    {
        AppDomain.CurrentDomain.AssemblyResolve += (o, e) =>
        {
            using (var s = Assembly.GetExecutingAssembly().GetManifestResourceStream(new AssemblyName(e.Name).Name + ".dll"))
            {
                if (s == null) return null;
                var b = new byte[s.Length];
                int n = 0;
                while (n < b.Length) { int k = s.Read(b, n, b.Length - n); if (k <= 0) break; n += k; }
                return Assembly.Load(b);
            }
        };
        if (args.Length == 2 && args[0] == "--check") Shot = Path.GetFullPath(args[1]);
        SetCurrentProcessExplicitAppUserModelID("NoiraDEVIL.Studio");
        string id;
        using (var sha = SHA1.Create()) id = BitConverter.ToString(sha.ComputeHash(Encoding.UTF8.GetBytes(Here.ToLowerInvariant() + Port + Shot))).Replace("-", "");
        bool first;
        using (var one = new Mutex(true, "NoiraDEVIL.Studio." + id, out first))
        {
            if (!first) { Front(); return 0; }
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            return Run();
        }
    }

    static int Run()   // apart from Main, so that the parts of WebView2 are looked for only after the line above
    {
        Application.Run(new Window());
        return Window.Code;
    }

    static void Front()
    {
        foreach (var p in Process.GetProcessesByName(Process.GetCurrentProcess().ProcessName))
        {
            try
            {
                if (p.Id == Process.GetCurrentProcess().Id || p.MainWindowHandle == IntPtr.Zero) continue;
                if (!string.Equals(p.MainModule.FileName, Application.ExecutablePath, StringComparison.OrdinalIgnoreCase)) continue;
                if (IsIconic(p.MainWindowHandle)) ShowWindow(p.MainWindowHandle, 9);
                SetForegroundWindow(p.MainWindowHandle);
            }
            catch (Exception) { }
        }
    }
}

class Window : Form
{
    public static int Code = 0;
    [DllImport("dwmapi.dll")] static extern int DwmSetWindowAttribute(IntPtr h, int what, ref int value, int size);
    [DllImport("user32.dll")] static extern bool PrintWindow(IntPtr h, IntPtr dc, int flags);

    readonly string url = "http://127.0.0.1:" + Start.Port + "/";
    readonly string data = Path.Combine(Start.Here, "window_app");
    Bitmap sign;
    string say = "", wrong = "";
    WebView2 web;
    Charm charm;
    bool full, shown;
    FormBorderStyle oldBorder; FormWindowState oldState;

    public Window()
    {
        Text = "NoiraDEVIL Studio";
        BackColor = Color.FromArgb(11, 5, 7);
        AutoScaleMode = AutoScaleMode.Dpi;
        MinimumSize = new Size(760, 560);
        StartPosition = FormStartPosition.Manual;
        try { Icon = new Icon(Path.Combine(Start.Here, @"ui\icon.ico")); } catch (Exception) { }
        try { using (var f = new MemoryStream(File.ReadAllBytes(Path.Combine(Start.Here, @"ui\logo.png")))) sign = new Bitmap(f); } catch (Exception) { }
        SetStyle(ControlStyles.OptimizedDoubleBuffer | ControlStyles.AllPaintingInWmPaint | ControlStyles.UserPaint | ControlStyles.ResizeRedraw, true);
        say = Say("Starting…", "Стартирам…", "Запускаю…");
        Place();
    }

    protected override bool ShowWithoutActivation { get { return Start.Shot != ""; } }

    protected override void OnHandleCreated(EventArgs e)
    {
        base.OnHandleCreated(e);
        int dark = 1, back = 0x07050B, edge = 0x2A12B4, text = 0xE8DEE0;   // colours are written as blue, green, red
        try
        {
            DwmSetWindowAttribute(Handle, 20, ref dark, 4);
            DwmSetWindowAttribute(Handle, 35, ref back, 4);
            DwmSetWindowAttribute(Handle, 34, ref edge, 4);
            DwmSetWindowAttribute(Handle, 36, ref text, 4);
        }
        catch (Exception) { }
    }

    void Tell(string text) { say = text; Invalidate(); }

    protected override void OnPaint(PaintEventArgs e)   // the first screen: the logo in the middle with a soft red light behind it
    {
        var g = e.Graphics; var c = ClientRectangle;
        g.Clear(BackColor);
        if (c.Width < 50 || c.Height < 50) return;
        g.SmoothingMode = System.Drawing.Drawing2D.SmoothingMode.HighQuality;
        g.InterpolationMode = System.Drawing.Drawing2D.InterpolationMode.HighQualityBicubic;
        g.PixelOffsetMode = System.Drawing.Drawing2D.PixelOffsetMode.HighQuality;
        g.TextRenderingHint = System.Drawing.Text.TextRenderingHint.AntiAliasGridFit;
        int s = Math.Max(140, Math.Min(c.Width, c.Height) * 2 / 5), x = (c.Width - s) / 2, y = (c.Height - s) / 2 - s / 8;
        float r = s * 1.15f, mx = c.Width / 2f, my = y + s / 2f;
        using (var p = new System.Drawing.Drawing2D.GraphicsPath())
        {
            p.AddEllipse(mx - r, my - r, 2 * r, 2 * r);
            using (var b = new System.Drawing.Drawing2D.PathGradientBrush(p))
            {
                var m = new System.Drawing.Drawing2D.ColorBlend(4);
                m.Positions = new[] { 0f, .35f, .7f, 1f };
                m.Colors = new[] { Color.FromArgb(0, 150, 14, 40), Color.FromArgb(16, 150, 14, 40), Color.FromArgb(52, 150, 14, 40), Color.FromArgb(84, 160, 16, 44) };
                b.InterpolationColors = m;
                g.FillPath(b, p);
            }
        }
        if (sign != null) g.DrawImage(sign, new Rectangle(x, y, s, s));
        using (var f = new Font("Segoe UI", 13f))
        using (var b = new SolidBrush(Color.FromArgb(232, 222, 224)))
        using (var m = new StringFormat { Alignment = StringAlignment.Center })
            g.DrawString(say, f, b, new RectangleF(c.Width * .1f, y + s + s / 9f, c.Width * .8f, c.Height), m);
    }

    // ---------- place on the screen ----------
    string PlaceFile { get { return Path.Combine(data, "place.txt"); } }

    void Place()
    {
        var area = Screen.PrimaryScreen.WorkingArea;
        int w = Math.Min(area.Width, Math.Max(1100, area.Width * 4 / 5)), h = Math.Min(area.Height, Math.Max(720, area.Height * 17 / 20));
        var r = new Rectangle(area.X + (area.Width - w) / 2, area.Y + (area.Height - h) / 2, w, h);
        if (Start.Shot != "") { ShowInTaskbar = false; Bounds = new Rectangle(-6000, -6000, 1440, 900); return; }
        try
        {
            var p = File.ReadAllText(PlaceFile).Split(' ');
            var old = new Rectangle(int.Parse(p[0]), int.Parse(p[1]), int.Parse(p[2]), int.Parse(p[3]));
            foreach (var s in Screen.AllScreens)
            {
                var seen = Rectangle.Intersect(s.WorkingArea, old);
                if (seen.Width > 300 && seen.Height > 200 && old.Y >= s.WorkingArea.Y - 10) r = old;
            }
            Bounds = r;
            if (p[4] == "1") WindowState = FormWindowState.Maximized;
        }
        catch (Exception) { Bounds = r; }
    }

    protected override void OnFormClosing(FormClosingEventArgs e)
    {
        if (Start.Shot == "")
            try
            {
                if (full) Full(false);
                var r = WindowState == FormWindowState.Normal ? Bounds : RestoreBounds;
                Directory.CreateDirectory(data);
                File.WriteAllText(PlaceFile, r.X + " " + r.Y + " " + r.Width + " " + r.Height + " " + (WindowState == FormWindowState.Maximized ? "1" : "0"));
            }
            catch (Exception) { }
        base.OnFormClosing(e);
    }

    // ---------- start ----------
    protected override async void OnShown(EventArgs e)
    {
        base.OnShown(e);
        try { await Open(); }
        catch (WebView2RuntimeNotFoundException) { Edge(); }
        catch (Exception x) { Trouble(x.Message); }
    }

    async Task Open()
    {
        bool ready = await Task.Run(() => Server());
        if (IsDisposed) return;
        if (!ready && wrong != "") { Trouble(Say("There is a mistake in a file of the program: ", "Има грешка във файл на програмата: ", "Ошибка в файле программы: ") + wrong + "\n" + Say("Fix it, or copy this file from the package, and open the program again.", "Поправи го или копирай този файл от пакета и отвори програмата пак.", "Исправь её или скопируй этот файл из пакета и открой программу снова.")); return; }
        if (!ready) { Trouble(Say("The program did not start. Check the internet connection and open it again. The reason is in studio.log, in the folder of the program.", "Програмата не тръгна. Провери интернета и я отвори пак. Причината е в studio.log, в папката на програмата.", "Программа не запустилась. Проверь интернет и открой её снова. Причина в файле studio.log, в папке программы.")); return; }
        CoreWebView2Environment.SetLoaderDllFolderPath(Path.Combine(Start.Here, "lib"));
        Directory.CreateDirectory(data);
        var env = await CoreWebView2Environment.CreateAsync(null, data, new CoreWebView2EnvironmentOptions("--disable-background-timer-throttling --disable-renderer-backgrounding --disable-backgrounding-occluded-windows --autoplay-policy=no-user-gesture-required"));   // the talk goes on while the window is minimised
        web = new WebView2();
        web.DefaultBackgroundColor = BackColor;
        web.Dock = DockStyle.Fill;
        web.Visible = false;
        Controls.Add(web);
        await web.EnsureCoreWebView2Async(env);
        var c = web.CoreWebView2;
        c.Settings.AreDevToolsEnabled = false;
        c.Settings.IsStatusBarEnabled = false;
        c.Settings.IsZoomControlEnabled = true;
        c.Settings.IsPasswordAutosaveEnabled = false;
        c.Settings.IsGeneralAutofillEnabled = false;
        c.Settings.AreHostObjectsAllowed = false;
        c.NavigationStarting += (o, a) => { if (!Mine(a.Uri)) { a.Cancel = true; Outside(a.Uri); } };
        c.NewWindowRequested += (o, a) => { a.Handled = true; if (Mine(a.Uri)) c.Navigate(a.Uri); else Outside(a.Uri); };
        c.PermissionRequested += (o, a) => { bool talk = a.PermissionKind == CoreWebView2PermissionKind.Microphone && Mine(a.Uri); if (talk) a.State = CoreWebView2PermissionState.Allow; else if (a.PermissionKind != CoreWebView2PermissionKind.ClipboardRead || !Mine(a.Uri)) a.State = CoreWebView2PermissionState.Deny; };
        c.WebMessageReceived += (o, a) => { if (!Mine(a.Source)) return; string t; try { t = a.TryGetWebMessageAsString(); } catch (ArgumentException) { return; } Sign(t); };
        c.ContainsFullScreenElementChanged += (o, a) => Full(c.ContainsFullScreenElement);
        c.ProcessFailed += (o, a) => { if (a.ProcessFailedKind == CoreWebView2ProcessFailedKind.RenderProcessExited) BeginInvoke((Action)(() => c.Reload())); };
        c.NavigationCompleted += async (o, a) =>
        {
            if (!shown && a.IsSuccess) { shown = true; web.Visible = true; web.BringToFront(); if (Start.Shot == "") web.Focus(); else await Picture(); }
            else if (!a.IsSuccess && a.WebErrorStatus != CoreWebView2WebErrorStatus.OperationCanceled) { await Task.Run(() => Server()); if (!IsDisposed) c.Navigate(url); }
        };
        c.Navigate(url);
        int gone = 0; bool busy = false;   // after sleep or a crash the program is started again by itself
        var look = new System.Windows.Forms.Timer { Interval = 10000 };
        look.Tick += async (o, a) =>
        {
            if (busy || !shown) return;
            busy = true;
            gone = await Task.Run(() => Alive(url)) ? 0 : gone + 1;
            if (gone >= 2 && await Task.Run(() => Server()) && !IsDisposed) { gone = 0; c.Reload(); }
            busy = false;
        };
        look.Start();
    }

    void Sign(string t)   // "nd show", "nd hide", "nd speak 0.42" from the page
    {
        var p = (t ?? "").Split(' ');
        if (p.Length < 2 || p[0] != "nd") return;
        if (p[1] == "hide") { if (charm != null) { charm.Close(); charm.Dispose(); charm = null; } return; }
        if (charm == null)
        {
            if (sign == null) return;
            float z; using (var g = CreateGraphics()) z = g.DpiX / 96f;
            charm = new Charm(sign, data, z, Start.Shot != "");
            charm.Talk = () => Page("ndClick()"); charm.Away = () => Page("ndIcon(false)");
            charm.Open = () => { if (WindowState == FormWindowState.Minimized) WindowState = FormWindowState.Normal; Show(); Activate(); };
            charm.Show();
        }
        float v = 0;
        if (p.Length > 2) float.TryParse(p[2], System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out v);
        charm.Set(p[1] == "show" || p[1] == "rest" ? "" : p[1], v);
    }

    async void Page(string code) { try { await web.CoreWebView2.ExecuteScriptAsync(code); } catch (Exception) { } }

    static bool Alive(string url)
    {
        try
        {
            var q = (HttpWebRequest)WebRequest.Create(url);
            q.Proxy = null; q.Timeout = 2000;
            using (var a = (HttpWebResponse)q.GetResponse()) return a.StatusCode == HttpStatusCode.OK;
        }
        catch (Exception) { return false; }
    }

    bool Server()
    {
        if (Alive(url)) return true;
        var py = Python();
        if (py == "") return false;
        var i = new ProcessStartInfo(py, "-I -X utf8 \"" + Path.Combine(Start.Here, "app.py") + "\"");
        i.WorkingDirectory = Start.Here; i.UseShellExecute = false; i.CreateNoWindow = true;
        using (var p = Process.Start(i))
            for (int n = 0; n < 80; n++)
            {
                Thread.Sleep(400);
                if (Alive(url)) return true;
                if (p.HasExited && n > 5) { wrong = Broken(py); return false; }
            }
        return false;
    }

    static string Broken(string py)   // which program file does not compile, and the line
    {
        try
        {
            var o = Path.Combine(Path.GetTempPath(), "noiradevil_check_" + Process.GetCurrentProcess().Id + ".txt");
            var code = "import os,sys\nfor n in sorted(os.listdir(sys.argv[1])):\n if n.endswith('.py'):\n  try: compile(open(os.path.join(sys.argv[1],n),'rb').read(),n,'exec')\n  except (SyntaxError,ValueError) as e: open(sys.argv[2],'w').write('%s, %s' % (n,getattr(e,'lineno',0))); break\n";
            var f = o + ".py"; File.WriteAllText(f, code);
            var i = new ProcessStartInfo(py, "-I -X utf8 \"" + f + "\" \"" + Start.Here + "\" \"" + o + "\"") { UseShellExecute = false, CreateNoWindow = true };
            using (var p = Process.Start(i)) p.WaitForExit(15000);
            var t = File.Exists(o) ? File.ReadAllText(o) : "";
            File.Delete(f); if (File.Exists(o)) File.Delete(o);
            return t;
        }
        catch (Exception) { return ""; }
    }

    static string Say(string en, string bg, string ru)
    {
        var l = System.Globalization.CultureInfo.CurrentUICulture.TwoLetterISOLanguageName;
        return l == "bg" ? bg : l == "ru" ? ru : en;
    }

    string Python()
    {
        var own = Path.Combine(Start.Here, @"python\pythonw.exe");
        if (File.Exists(own)) return own;
        foreach (var root in new[] { Microsoft.Win32.Registry.CurrentUser, Microsoft.Win32.Registry.LocalMachine })
            foreach (var v in new[] { "3.11" })
                using (var k = root.OpenSubKey(@"SOFTWARE\Python\PythonCore\" + v + @"\InstallPath"))
                {
                    var f = k == null ? null : k.GetValue("WindowedExecutablePath") as string;
                    if (f != null && File.Exists(f)) return f;
                }
        var get = Path.Combine(Start.Here, "NoiraDEVIL Studio.cmd");   // gets a small Python of its own, the first time
        if (!File.Exists(get)) return "";
        if (IsHandleCreated) BeginInvoke((Action)(() => Tell(Say("Preparing for the first time. This takes about a minute…", "Подготвям се за първи път. Отнема около минута…", "Готовлюсь к первому запуску. Это займёт около минуты…"))));
        var i = new ProcessStartInfo("cmd.exe", "/c \"\"" + get + "\" python\"");
        i.WorkingDirectory = Start.Here; i.UseShellExecute = false; i.CreateNoWindow = true;
        using (var p = Process.Start(i)) p.WaitForExit(300000);
        return File.Exists(own) ? own : "";
    }

    // ---------- links, full screen, trouble ----------
    bool Mine(string u) { return u.StartsWith(url, StringComparison.OrdinalIgnoreCase) || u.StartsWith("blob:" + url, StringComparison.OrdinalIgnoreCase) || u == "about:blank"; }

    static void Outside(string u)   // web pages open in the usual browser, nothing else opens
    {
        Uri x;
        if (Uri.TryCreate(u, UriKind.Absolute, out x) && (x.Scheme == "https" || x.Scheme == "http"))
            try { Process.Start(new ProcessStartInfo(x.AbsoluteUri) { UseShellExecute = true }); } catch (Exception) { }
    }

    void Full(bool on)
    {
        if (on == full) return;
        full = on;
        if (on) { oldBorder = FormBorderStyle; oldState = WindowState; WindowState = FormWindowState.Normal; FormBorderStyle = FormBorderStyle.None; WindowState = FormWindowState.Maximized; }
        else { WindowState = FormWindowState.Normal; FormBorderStyle = oldBorder; WindowState = oldState; }
    }

    void Edge()   // Windows without WebView2: the window of Edge, as before
    {
        try { Process.Start(new ProcessStartInfo(Python(), "-X utf8 \"" + Path.Combine(Start.Here, "start.pyw") + "\" edge") { UseShellExecute = false }); Close(); }
        catch (Exception x) { Trouble(x.Message); }
    }

    void Trouble(string text)
    {
        Code = 1;
        if (IsDisposed) return;
        if (web != null) web.Visible = false;
        Tell(text);
        if (Start.Shot != "") { File.WriteAllText(Start.Shot + ".txt", "TROUBLE " + text); Photo(); Close(); }
    }

    void Photo()
    {
        Refresh();
        using (var b = new Bitmap(Width, Height))
        {
            using (var g = Graphics.FromImage(b)) { var dc = g.GetHdc(); PrintWindow(Handle, dc, 2); g.ReleaseHdc(dc); }
            b.Save(Start.Shot + ".window.png", ImageFormat.Png);
        }
    }

    async Task Picture()
    {
        await Task.Delay(4000);
        using (var f = File.Create(Start.Shot)) await web.CoreWebView2.CapturePreviewAsync(CoreWebView2CapturePreviewImageFormat.Png, f);
        Photo();
        await web.CoreWebView2.ExecuteScriptAsync("(async()=>{window.t='no clip here';const j=(await(await fetch('/api/state')).json()).jobs.filter(j=>j.kind==='video'&&j.files.length).pop();if(!j)return;const v=document.createElement('video');v.muted=true;v.src=url('media',j.files[0]);await v.play();setTimeout(()=>window.t='clip plays: '+v.videoWidth+'x'+v.videoHeight+' at '+v.currentTime.toFixed(1)+' s',1500)})().catch(e=>window.t='clip: '+e)");
        await Task.Delay(3500);
        var clip = await web.CoreWebView2.ExecuteScriptAsync("window.t");
        await web.CoreWebView2.ExecuteScriptAsync("ndIcon(true);tap(new Audio()).then(()=>{if(ear)ear.n.disconnect();readOut('Hello! This is a test of the sign on the desktop.')})");
        await Task.Delay(3500);
        string nd = "no sign";
        if (charm != null) { nd = "sign " + charm.State + " top " + charm.Peak.ToString("0.00", System.Globalization.CultureInfo.InvariantCulture) + " frames " + charm.Frames; using (var b = charm.Frame()) b.Save(Start.Shot + ".sign.png", ImageFormat.Png); }
        await web.CoreWebView2.ExecuteScriptAsync("stopTalk();ndIcon(false)");
        File.WriteAllText(Start.Shot + ".txt", "OK " + web.CoreWebView2.DocumentTitle + " | runtime " + web.CoreWebView2.Environment.BrowserVersionString + " | " + clip
            + " | " + nd + " | page " + await web.CoreWebView2.ExecuteScriptAsync("[innerWidth,innerHeight,devicePixelRatio,document.querySelectorAll('.idea').length,document.body.dataset.look].join(' ')"));
        Close();
    }
}
