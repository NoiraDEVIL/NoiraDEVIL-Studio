// The ND sign on the desktop: stays above other windows, is dragged with the mouse, and moves with the voice of the agent.
using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.IO;
using System.Runtime.InteropServices;
using System.Windows.Forms;

class Charm : Form
{
    [StructLayout(LayoutKind.Sequential)] struct P { public int X, Y; public P(int x, int y) { X = x; Y = y; } }
    [StructLayout(LayoutKind.Sequential, Pack = 1)] struct Blend { public byte Op, Flags, Alpha, Format; }
    [DllImport("user32.dll", SetLastError = true)] static extern bool UpdateLayeredWindow(IntPtr h, IntPtr dst, ref P pos, ref P size, IntPtr src, ref P from, int key, ref Blend b, int flags);
    [DllImport("user32.dll")] static extern IntPtr GetDC(IntPtr h);
    [DllImport("user32.dll")] static extern int ReleaseDC(IntPtr h, IntPtr dc);
    [DllImport("gdi32.dll")] static extern IntPtr CreateCompatibleDC(IntPtr dc);
    [DllImport("gdi32.dll")] static extern bool DeleteDC(IntPtr dc);
    [DllImport("gdi32.dll")] static extern IntPtr SelectObject(IntPtr dc, IntPtr o);
    [DllImport("gdi32.dll")] static extern bool DeleteObject(IntPtr o);

    readonly int size, wide; readonly Bitmap[] part = new Bitmap[4]; readonly string file; readonly bool hidden;
    readonly Timer beat = new Timer { Interval = 15 };
    readonly System.Diagnostics.Stopwatch clock = System.Diagnostics.Stopwatch.StartNew();
    public string State = ""; public float Goal, Level, Peak; public int Frames;
    public Action Talk = () => { }, Open = () => { }, Away = () => { };
    Point grip, from; bool held, moved; readonly Timer once = new Timer(); double calm;   // one click opens the studio, a double click talks

    // letters, left horn, right horn, star: outlines in percent of the picture, and the point each one turns around
    static readonly float[][] Cut = {
        new[] { 0, 24.8f, 27.5f, 24.8f, 30, 27.6f, 38, 24.2f, 60, 23, 68, 25, 72, 28.2f, 80, 24, 100, 24, 100, 100, 62, 100, 48, 74, 0, 74 },
        new[] { 0, 0, 50, 0, 50, 21, 38, 23.8f, 30, 27.6f, 27.5f, 24.6f, 0, 24.6f },
        new[] { 50, 0, 100, 0, 100, 23.8f, 80, 23.8f, 72, 28.2f, 66, 24, 50, 21 },
        new[] { 38, 74.5f, 48, 74.5f, 62, 86, 62, 100, 38, 100 } };
    static readonly PointF[] Pivot = { new PointF(.5f, .5f), new PointF(.30f, .26f), new PointF(.71f, .27f), new PointF(.506f, .865f) };

    public Charm(Bitmap sign, string folder, float scale, bool offscreen)
    {
        size = (int)(150 * scale); wide = size * 2; file = Path.Combine(folder, "charm.txt"); hidden = offscreen;
        FormBorderStyle = FormBorderStyle.None; ShowInTaskbar = false; TopMost = true; StartPosition = FormStartPosition.Manual; Text = "NoiraDEVIL"; AutoScaleMode = AutoScaleMode.None;
        int s = (int)(size * .74f);
        for (int i = 0; i < 4; i++)
        {
            part[i] = new Bitmap(s, s, PixelFormat.Format32bppPArgb);
            using (var g = Graphics.FromImage(part[i])) using (var p = new GraphicsPath())
            {
                var pts = new PointF[Cut[i].Length / 2];
                for (int k = 0; k < pts.Length; k++) pts[k] = new PointF(Cut[i][2 * k] * s / 100f, Cut[i][2 * k + 1] * s / 100f);
                p.AddPolygon(pts); g.SetClip(p);
                g.InterpolationMode = InterpolationMode.HighQualityBicubic; g.PixelOffsetMode = PixelOffsetMode.HighQuality;
                using (var dark = new ImageAttributes())   // the picture is a little see-through: a dark copy under it keeps the metal solid on a white window
                {
                    dark.SetColorMatrix(new ColorMatrix(new[] { new float[] { 0, 0, 0, 0, 0 }, new float[] { 0, 0, 0, 0, 0 }, new float[] { 0, 0, 0, 0, 0 }, new float[] { 0, 0, 0, 1, 0 }, new[] { .10f, .01f, .03f, 0, 1 } }));
                    for (int k = 0; k < 4; k++) g.DrawImage(sign, new Rectangle(0, 0, s, s), 0, 0, sign.Width, sign.Height, GraphicsUnit.Pixel, dark);
                }
                g.DrawImage(sign, new Rectangle(0, 0, s, s));
            }
        }
        var a = Screen.PrimaryScreen.WorkingArea; var at = new Point(a.X + (a.Width - wide) / 2, a.Y + 10);
        try
        {
            var t = File.ReadAllText(file).Split(' '); var old = new Rectangle(int.Parse(t[0]), int.Parse(t[1]), wide, size);
            foreach (var x in Screen.AllScreens) { var seen = Rectangle.Intersect(x.WorkingArea, old); if (seen.Width > size / 2 && seen.Height > size / 2) at = old.Location; }
        }
        catch (Exception) { }
        if (hidden) at = new Point(-6000, -6000);
        Bounds = new Rectangle(at, new Size(wide, size));
        beat.Tick += (o, e) => Step();
        once.Interval = Math.Min(350, SystemInformation.DoubleClickTime); once.Tick += (o, e) => { once.Stop(); Open(); };
        var m = new ContextMenuStrip();
        m.Items.Add(Say("Talk", "Говори", "Говорить"), null, (o, e) => Talk());
        m.Items.Add(Say("Open the studio", "Отвори студиото", "Открыть студию"), null, (o, e) => Open());
        m.Items.Add(Say("Hide the sign", "Скрий логото", "Скрыть логотип"), null, (o, e) => Away());
        menu = m;
    }
    readonly ContextMenuStrip menu;

    static string Say(string en, string bg, string ru)
    {
        var l = System.Globalization.CultureInfo.CurrentUICulture.TwoLetterISOLanguageName;
        return l == "bg" ? bg : l == "ru" ? ru : en;
    }

    protected override bool ShowWithoutActivation { get { return true; } }
    protected override CreateParams CreateParams { get { var c = base.CreateParams; c.ExStyle |= 0x80000 | 0x80 | 0x8 | 0x8000000; return c; } }   // layered, no taskbar button, on top, never takes the keyboard
    protected override void WndProc(ref Message m) { if (m.Msg == 0x21) { m.Result = (IntPtr)3; return; } base.WndProc(ref m); }
    protected override void OnShown(EventArgs e) { base.OnShown(e); Step(); }

    public void Set(string state, float v)
    {
        if (state != State) { State = state; calm = 0; }
        Goal = Math.Max(0, Math.Min(1, v)); Peak = Math.Max(Peak, Goal);
        if (!beat.Enabled && Visible) beat.Start();
    }

    void Step()
    {
        if (IsDisposed) return;
        Level += (Goal - Level) * (Goal > Level ? .5f : .16f);
        if (State == "") { Goal = 0; if (Level < .01f) calm += 1; if (calm > 3) { Level = 0; beat.Stop(); } }
        using (var b = Frame()) Put(b);
        Frames++;
    }

    public Bitmap Frame()
    {
        var b = new Bitmap(wide, size, PixelFormat.Format32bppPArgb); double t = clock.Elapsed.TotalSeconds;
        bool think = State == "think", speak = State == "speak", listen = State == "listen";
        float s = speak ? Level : listen ? Level * .35f : 0, c = size / 2f, mid = wide / 2f, r = size * .42f, w = size * .74f, x0 = mid - w / 2, y0 = c - w / 2;
        float sway = State == "" ? 0 : think ? (float)Math.Sin(t * 2.6) * 4 : (float)Math.Sin(t * 1.3) * 1.2f;
        using (var g = Graphics.FromImage(b))
        {
            g.SmoothingMode = SmoothingMode.AntiAlias; g.InterpolationMode = InterpolationMode.HighQualityBilinear; g.PixelOffsetMode = PixelOffsetMode.HighQuality;
            using (var f = new SolidBrush(Color.FromArgb(1, 0, 0, 0))) g.FillEllipse(f, mid - r, c - r, 2 * r, 2 * r);   // nobody sees it, but the mouse can grab the sign anywhere inside
            if (speak || listen)
                for (int side = -1; side <= 1; side += 2)   // the voice, as a line on both sides that fades out
                {
                    const int n = 40; float a0 = mid + side * w * .46f, len = wide / 2f - w * .46f - 2; var q = new PointF[n + 1];
                    for (int i = 0; i <= n; i++)
                    {
                        double u = i / (double)n, y = (Math.Sin(u * 17 - t * 15) + .6 * Math.Sin(u * 31 - t * 23)) * Level * size * .17 * Math.Pow(1 - u, 1.2) * Math.Min(1, u * 6);
                        q[i] = new PointF(a0 + side * (float)u * len, c + size * .02f + (float)y);
                    }
                    var ink = speak ? Color.FromArgb(224, 35, 63) : Color.FromArgb(205, 196, 196);
                    using (var f = new LinearGradientBrush(new PointF(a0 - side, 0), new PointF(a0 + side * (len + 1), 0), ink, Color.FromArgb(0, ink)))
                    using (var edge = new LinearGradientBrush(new PointF(a0 - side, 0), new PointF(a0 + side * (len + 1), 0), Color.FromArgb(110, 20, 4, 8), Color.FromArgb(0, 20, 4, 8)))
                    using (var under = new Pen(edge, size * (.03f + .012f * Level)) { LineJoin = LineJoin.Round }) using (var pen = new Pen(f, size * (.014f + .012f * Level)) { LineJoin = LineJoin.Round }) { g.DrawCurve(under, q); g.DrawCurve(pen, q); }
                }
            for (int i = 0; i < 4; i++)
            {
                float px = x0 + Pivot[i].X * w, py = y0 + Pivot[i].Y * w, z = i == 0 ? 1 + s * .07f : i == 3 ? 1 + s * .75f + (think ? .11f * (1 + (float)Math.Sin(t * 5.2)) : 0) : 1;
                var old = g.Save();
                g.TranslateTransform(px, py + (i == 3 ? s * w * .03f : i == 0 ? 0 : -s * w * .035f));
                if (i == 1) g.RotateTransform(-s * 20 + sway); if (i == 2) g.RotateTransform(s * 20 - sway);
                g.ScaleTransform(z, z); g.TranslateTransform(-px, -py);
                g.DrawImage(part[i], x0, y0, w, w); g.Restore(old);
            }
        }
        return b;
    }

    void Put(Bitmap b)
    {
        IntPtr screen = GetDC(IntPtr.Zero), dc = CreateCompatibleDC(screen), h = b.GetHbitmap(Color.FromArgb(0)), old = SelectObject(dc, h);
        try
        {
            var pos = new P(Left, Top); var sz = new P(wide, size); var zero = new P(0, 0); var f = new Blend { Op = 0, Flags = 0, Alpha = 255, Format = 1 };
            UpdateLayeredWindow(Handle, screen, ref pos, ref sz, dc, ref zero, 0, ref f, 2);
        }
        finally { SelectObject(dc, old); DeleteObject(h); DeleteDC(dc); ReleaseDC(IntPtr.Zero, screen); }
    }

    protected override void OnMouseDown(MouseEventArgs e) { if (e.Button == MouseButtons.Left) { held = true; moved = false; grip = Cursor.Position; from = Location; Capture = true; } }
    protected override void OnMouseMove(MouseEventArgs e)
    {
        if (!held) return;
        var p = Cursor.Position; int x = p.X - grip.X, y = p.Y - grip.Y;
        if (!moved && Math.Abs(x) + Math.Abs(y) < 6) return;
        moved = true; Location = new Point(from.X + x, from.Y + y);
    }
    protected override void OnMouseUp(MouseEventArgs e)
    {
        if (e.Button == MouseButtons.Right) { menu.Show(Cursor.Position); return; }
        if (!held) return;
        held = false; Capture = false;
        if (!moved) { if (once.Enabled) { once.Stop(); Talk(); } else once.Start(); return; }
        var a = Screen.FromPoint(Cursor.Position).WorkingArea; int q = size / 6;   // never lost behind an edge
        Location = new Point(Math.Max(a.X - wide / 4, Math.Min(a.Right - wide + wide / 4, Left)), Math.Max(a.Y - q, Math.Min(a.Bottom - size + q, Location.Y)));
        try { File.WriteAllText(file, Left + " " + Location.Y); } catch (Exception) { }
    }
    protected override void Dispose(bool d) { if (d) { beat.Dispose(); once.Dispose(); menu.Dispose(); foreach (var p in part) if (p != null) p.Dispose(); } base.Dispose(d); }
}
