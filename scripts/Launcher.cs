using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Net;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Windows.Forms;

[assembly: AssemblyTitle("Nano-Code2video Studio")]
[assembly: AssemblyCompany("T8star-Aix")]
[assembly: AssemblyVersion("1.3.6.0")]
[assembly: AssemblyFileVersion("1.3.6.0")]

internal static class Launcher
{
    internal static readonly string Root = AppDomain.CurrentDomain.BaseDirectory;
    internal const string Title = "Nano-Code2video Studio";
    private static bool Complete(string directory, params string[] files)
    {
        foreach (string name in files) {
            var info = new FileInfo(Path.Combine(directory, name));
            if (!info.Exists || info.Length == 0) return false;
        }
        return true;
    }
    private static bool RuntimeReady()
    {
        return Complete(Path.Combine(Root, "runtime"),
            "python.exe", "python3.dll", "python312.dll", "python312.zip", "python312._pth",
            "_socket.pyd", "_ssl.pyd", "libcrypto-3.dll", "libssl-3.dll",
            "Lib/site-packages/PySide6/__init__.py", "Lib/site-packages/PySide6/pyside6.abi3.dll",
            "Lib/site-packages/PySide6/QtWebEngineProcess.exe",
            "Lib/site-packages/PySide6/plugins/platforms/qwindows.dll",
            "Lib/site-packages/PySide6/resources/icudtl.dat",
            "Lib/site-packages/PySide6/resources/qtwebengine_resources.pak",
            "Lib/site-packages/PySide6/resources/v8_context_snapshot.bin",
            "Lib/site-packages/PySide6/QtCore.pyd", "Lib/site-packages/PySide6/Qt6Core.dll",
            "Lib/site-packages/PySide6/QtGui.pyd", "Lib/site-packages/PySide6/Qt6Gui.dll",
            "Lib/site-packages/PySide6/QtWidgets.pyd", "Lib/site-packages/PySide6/Qt6Widgets.dll",
            "Lib/site-packages/PySide6/QtWebEngineCore.pyd",
            "Lib/site-packages/PySide6/Qt6WebEngineCore.dll",
            "Lib/site-packages/PySide6/QtWebEngineWidgets.pyd",
            "Lib/site-packages/PySide6/Qt6WebEngineWidgets.dll",
            "Lib/site-packages/PySide6/QtWebChannel.pyd",
            "Lib/site-packages/PySide6/Qt6WebChannel.dll", "Lib/site-packages/PySide6/QtNetwork.pyd",
            "Lib/site-packages/PySide6/Qt6Network.dll", "Lib/site-packages/shiboken6/__init__.py",
            "Lib/site-packages/shiboken6/Shiboken.pyd",
            "Lib/site-packages/shiboken6/shiboken6.abi3.dll", "Lib/site-packages/numpy/__init__.py",
            "Lib/site-packages/numpy/_core/_multiarray_umath.cp312-win_amd64.pyd",
            "Lib/site-packages/PIL/Image.py", "Lib/site-packages/PIL/_imaging.cp312-win_amd64.pyd");
    }
    private static bool ToolsReady()
    {
        return Complete(Root,
            "tools/blender/blender.exe", "tools/blender/blender_cpu_check.dll",
            "tools/ffmpeg/bin/ffmpeg.exe", "tools/ffmpeg/bin/ffprobe.exe",
            "tools/llama/llama-completion.exe", "tools/llama/llama.dll", "tools/llama/ggml.dll",
            "tools/llama/ggml-base.dll");
    }
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern uint GetFinalPathNameByHandle(
        Microsoft.Win32.SafeHandles.SafeFileHandle file, StringBuilder path, uint length, uint flags);

    private static string InstanceName()
    {
        string path = Path.GetFullPath(Root).TrimEnd('\\').ToUpperInvariant();
        // An old install path may be a directory junction after a rename. Both
        // entry points must activate and stop the same instance and library.
        try {
            using (var file = File.Open(Assembly.GetExecutingAssembly().Location, FileMode.Open,
                                         FileAccess.Read, FileShare.ReadWrite | FileShare.Delete)) {
                var final = new StringBuilder(32768);
                uint count = GetFinalPathNameByHandle(file.SafeFileHandle, final, (uint)final.Capacity, 0);
                if (count > 0 && count < final.Capacity) {
                    string p = final.ToString();
                    if (p.StartsWith(@"\\?\UNC\", StringComparison.OrdinalIgnoreCase)) p = @"\\" + p.Substring(8);
                    else if (p.StartsWith(@"\\?\", StringComparison.Ordinal)) p = p.Substring(4);
                    path = Path.GetDirectoryName(p).TrimEnd('\\').ToUpperInvariant();
                }
            }
        } catch (IOException) { }
          catch (UnauthorizedAccessException) { }
        // Preserve the mutex namespace shared with pre-rename launchers.
        using (var hash = SHA256.Create())
            return @"Local\T8.Nanolize." + BitConverter.ToString(hash.ComputeHash(Encoding.UTF8.GetBytes(path))).Replace("-", "");
    }

    internal static ProcessStartInfo Command(bool test, bool software)
    {
        string runtime = Path.Combine(Root, "runtime");
        string exe = Path.Combine(runtime, "python.exe");
        string entry = Path.Combine(Root, "app", "start.py");
        foreach (string item in new[] { exe, entry, Path.Combine(runtime, "python312.dll"),
                Path.Combine(runtime, "python312._pth"), Path.Combine(runtime, "python312.zip"),
                Path.Combine(Root, "app", "studio", "index.html"),
                Path.Combine(Root, "app", "studio", "app.js"),
                Path.Combine(runtime, "Lib", "site-packages", "PySide6", "QtWebEngineProcess.exe") })
            if (!File.Exists(item))
                throw new FileNotFoundException("缺少 " + Path.GetFileName(item) + "。请完整解压安装包后再启动。");
        var info = new ProcessStartInfo(exe, "-I -B -u -X utf8 \"" + entry + "\"" + (test ? " --self-test" : ""));
        info.UseShellExecute = false;
        info.CreateNoWindow = true;
        info.WorkingDirectory = Root;
        info.RedirectStandardOutput = !test;
        info.RedirectStandardError = !test;
        foreach (string variable in new[] { "PYTHONHOME", "PYTHONPATH", "PYTHONSTARTUP", "PYTHONUSERBASE",
                "VIRTUAL_ENV", "QT_PLUGIN_PATH", "QT_QPA_PLATFORM_PLUGIN_PATH", "QTWEBENGINEPROCESS_PATH",
                "QTWEBENGINE_RESOURCES_PATH", "QTWEBENGINE_LOCALES_PATH", "QTWEBENGINE_REMOTE_DEBUGGING",
                "QTWEBENGINE_DISABLE_SANDBOX", "QTWEBENGINE_CHROMIUM_FLAGS", "QML_IMPORT_PATH", "QML2_IMPORT_PATH",
                "QT_OPENGL", "QSG_RHI_BACKEND", "NANOLIZE_BOOT" })
            info.EnvironmentVariables.Remove(variable);
        if (!test) {
            info.EnvironmentVariables.Remove("QT_QPA_PLATFORM");
            info.EnvironmentVariables["NANOLIZE_BOOT"] = "1";
        }
        info.EnvironmentVariables["PYTHONNOUSERSITE"] = "1";
        info.EnvironmentVariables["PATH"] = runtime + ";" + Path.Combine(runtime, "Lib", "site-packages", "PySide6")
            + ";" + Environment.SystemDirectory + ";" + Environment.GetFolderPath(Environment.SpecialFolder.Windows);
        // Let Qt choose its compositor unless the first frame failed or diagnostics requested it.
        // These flags only affect the editor, not Blender's render device.
        if (software) {
            info.EnvironmentVariables["QT_QUICK_BACKEND"] = "software";
            info.EnvironmentVariables["QT_OPENGL"] = "software";
        }
        info.EnvironmentVariables["QTWEBENGINE_CHROMIUM_FLAGS"] =
            (software ? "--disable-gpu --disable-gpu-compositing --disable-gpu-early-init " +
                        "--disable-gpu-rasterization --disable-webgl --disable-accelerated-video-decode " +
                        "--disable-accelerated-video-encode " : "") + "--autoplay-policy=no-user-gesture-required";
        return info;
    }

    [DllImport("kernel32.dll")] static extern bool AllocConsole();
    [DllImport("kernel32.dll")] static extern bool FreeConsole();

    static bool Matches(string path, string digest)
    {
        if (!File.Exists(path)) return false;
        using (var hash = SHA256.Create())
        using (var input = File.OpenRead(path))
            return BitConverter.ToString(hash.ComputeHash(input)).Replace("-", "").ToLowerInvariant() == digest;
    }

    static void Install()
    {
        if (RuntimeReady() && ToolsReady()) return;
        const string archive = "python-3.12.10-embed-amd64.zip";
        const string digest = "4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3";
        var cache = Directory.CreateDirectory(Path.Combine(Root, ".setup")).FullName;
        string zip = Path.Combine(cache, archive);
        string stage = Path.Combine(cache, Guid.NewGuid().ToString("N"));
        if (!Matches(zip, digest)) {
            ServicePointManager.SecurityProtocol = SecurityProtocolType.Tls12;
            using (var client = new WebClient())
                client.DownloadFile("https://www.python.org/ftp/python/3.12.10/" + archive, zip);
        }
        if (!Matches(zip, digest)) throw new InvalidDataException("Python 下载校验失败，请重试。");
        ZipFile.ExtractToDirectory(zip, stage);
        try {
            var info = new ProcessStartInfo(Path.Combine(stage, "python.exe"),
                "-I -B -u -X utf8 \"" + Path.Combine(Root, "setup_runtime.py") + "\"");
            info.UseShellExecute = false;
            info.WorkingDirectory = Root;
            using (var proc = Process.Start(info)) {
                proc.WaitForExit();
                if (proc.ExitCode != 0) throw new IOException("安装未完成。检查网络和磁盘空间，再次双击可重试。详见 .setup/install.log");
            }
        } finally {
            // Only the fresh, private bootstrap interpreter, never the installed runtime.
            try { Directory.Delete(stage, true); } catch (IOException) { }
        }
    }

    [STAThread]
    static int Main(string[] args)
    {
        bool test = args.Length == 1 && args[0] == "--self-test";
        bool stop = args.Length == 1 && args[0] == "--stop";
        bool install = args.Length == 1 && args[0] == "--install-only";
        try {
            if (test) {
                using (var child = Process.Start(Command(true, true))) {
                    child.WaitForExit();
                    return child.ExitCode;
                }
            }
            if (!install) {
                Application.EnableVisualStyles();
                Application.SetCompatibleTextRenderingDefault(false);
            }
            string id = InstanceName();
            using (var instance = new Mutex(false, id))
            using (var activate = new EventWaitHandle(false, EventResetMode.AutoReset, id + ".show"))
            using (var requestStop = new EventWaitHandle(false, EventResetMode.AutoReset, id + ".stop")) {
                bool acquired;
                try { acquired = instance.WaitOne(0); }
                catch (AbandonedMutexException) { acquired = true; }
                if (!acquired) {
                    if (install) return 2;
                    (stop ? requestStop : activate).Set();
                    return 0;
                }
                try {
                    if (install) { Install(); return 0; }
                    if (stop) {
                        MessageBox.Show("此目录没有正在运行的工作台。", Title, MessageBoxButtons.OK, MessageBoxIcon.Information);
                        return 0;
                    }
                    if (!RuntimeReady() && File.Exists(Path.Combine(Root, "setup_runtime.py"))) {
                        if (MessageBox.Show("首次安装或运行环境不完整。需要联网下载 Python、界面组件和缺失的工具，完整安装约 800 MB。\n安装在当前目录，建议预留 5 GB。不会下载模型。原有残缺目录会留在 .setup 下。继续安装？",
                            Title, MessageBoxButtons.YesNo, MessageBoxIcon.Information) != DialogResult.Yes) return 0;
                        AllocConsole();
                        try {
                            Console.Title = "Nano-Code2video Studio  /  Installing Python 3.12.10 ...";
                            Install();
                        } finally { FreeConsole(); }
                    }
                    using (var boot = new Startup(activate, requestStop, args.Length == 1 && args[0] == "--software")) {
                        Application.Run(boot);
                        return boot.ExitStatus;
                    }
                }
                finally { instance.ReleaseMutex(); }
            }
        }
        catch (Exception ex) {
            if (!test && !install) MessageBox.Show(ex.Message, Title, MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
    }
}

internal sealed class Startup : Form
{
    [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr h);
    [DllImport("user32.dll")] static extern bool ShowWindowAsync(IntPtr h, int mode);
    [DllImport("user32.dll")] static extern bool IsIconic(IntPtr h);
    private static readonly string[] Stages = { "正在检查整合包", "正在启动内置 Python", "正在加载界面组件",
        "正在准备剪辑工具", "正在打开本地资料库", "正在载入分镜与时间线", "正在读取项目", "工作台已就绪" };
    private static readonly string[] Codes = { "files", "python", "qt", "tools", "library", "page", "project", "ready" };
    private readonly Label status = new Label(), detail = new Label(), elapsed = new Label();
    private readonly Panel progress = new Panel(), fill = new Panel();
    private readonly Button end = new Button(), back = new Button();
    private readonly System.Windows.Forms.Timer timer = new System.Windows.Forms.Timer();
    private readonly Stopwatch watch = Stopwatch.StartNew();
    private readonly EventWaitHandle activate, requestStop;
    private readonly StringBuilder trace = new StringBuilder();
    private volatile Process child;
    private volatile bool starting = true, cancelled;
    private volatile string error;
    private volatile int nextStage;
    private int currentStage = -1;
    private bool ready, failed, closing, stopMode, software;
    private long stopAt = -1;
    internal int ExitStatus { get; private set; }

    public Startup(EventWaitHandle activate, EventWaitHandle requestStop, bool software)
    {
        this.software = software;
        this.activate = activate;
        this.requestStop = requestStop;
        SuspendLayout();
        AutoScaleDimensions = new SizeF(96F, 96F);
        AutoScaleMode = AutoScaleMode.Dpi;
        Text = Launcher.Title + "  ·  启动";
        Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        Font = new Font("Microsoft YaHei UI", 9F);
        BackColor = Color.White;
        ForeColor = Color.FromArgb(40, 50, 74);
        FormBorderStyle = FormBorderStyle.FixedSingle;
        MaximizeBox = false;
        StartPosition = FormStartPosition.CenterScreen;
        ClientSize = new Size(478, 238);
        var brand = new Label { Text = Launcher.Title, Font = new Font("Segoe UI", 16F, FontStyle.Bold),
            ForeColor = Color.FromArgb(43, 49, 76), TextAlign = ContentAlignment.MiddleLeft };
        var badge = new PictureBox { Image = new Icon(Icon, 48, 48).ToBitmap(), SizeMode = PictureBoxSizeMode.Zoom };
        var version = new Label { Text = "T8STAR-AIX", Font = new Font("Segoe UI", 8.5F, FontStyle.Bold),
            TextAlign = ContentAlignment.MiddleRight, ForeColor = Color.FromArgb(198, 54, 104) };
        var banner = new Panel { BackColor = Color.FromArgb(255, 243, 248) };
        banner.SetBounds(0,0,478,76);
        banner.Controls.AddRange(new Control[] { badge, brand, version });
        badge.SetBounds(24,16,44,44); brand.SetBounds(79,13,284,50); version.SetBounds(365,22,89,32);
        status.Font = new Font(Font, FontStyle.Bold);
        status.TextAlign = ContentAlignment.MiddleLeft;
        status.SetBounds(24,88,357,25);
        elapsed.SetBounds(374,88,80,25);
        elapsed.TextAlign = ContentAlignment.MiddleRight;
        elapsed.ForeColor = detail.ForeColor = Color.FromArgb(99, 111, 139);
        progress.SetBounds(24,121,430,5);
        progress.BackColor = Color.FromArgb(249, 232, 240);
        fill.BackColor = Color.FromArgb(242, 92, 140);
        progress.Controls.Add(fill);
        detail.SetBounds(24,137,430,45);
        end.SetBounds(345,184,109,35);
        end.Text = "终止启动";
        end.ForeColor = Color.FromArgb(184, 40, 88);
        end.BackColor = Color.FromArgb(255, 239, 245);
        back.SetBounds(217,184,119,35);
        back.Text = "返回工作台";
        back.Visible = false;
        foreach (var b in new[] {end, back}) {
            b.FlatStyle = FlatStyle.Flat;
            b.FlatAppearance.BorderSize = 0;
            b.Cursor = Cursors.Hand;
        }
        Controls.AddRange(new Control[] {banner, status, elapsed, progress, detail, back, end});
        end.Click += delegate { Stop(); };
        back.Click += delegate { ResumeEditor(); };
        timer.Interval = 120;
        timer.Tick += delegate { Tick(); };
        ResumeLayout();
        Stage(0);
    }

    protected override void OnShown(EventArgs e)
    {
        base.OnShown(e);
        timer.Start();
        StartEditor();
    }

    private void StartEditor()
    {
        starting = true;
        nextStage = 0;
        trace.AppendLine(watch.ElapsedMilliseconds + " ms  " + (software ? "graphics software" : "graphics auto"));
        ThreadPool.QueueUserWorkItem(delegate {
            try {
                var options = Launcher.Command(false, software);
                if (cancelled) return;
                nextStage = 1;
                var p = new Process { StartInfo = options };
                p.OutputDataReceived += delegate(object sender, DataReceivedEventArgs line) {
                    if (line.Data == null || !line.Data.StartsWith("NANO1:", StringComparison.Ordinal)) return;
                    int n = Array.IndexOf(Codes, line.Data.Substring(6));
                    if (n > nextStage) nextStage = n;
                };
                // Only fixed phase names and exit codes may enter our local diagnostic record.
                p.ErrorDataReceived += delegate { };
                p.Start();
                child = p;
                p.BeginOutputReadLine();
                p.BeginErrorReadLine();
            }
            catch (Exception ex) { error = ex is FileNotFoundException ? ex.Message : "无法启动内置 Python，请运行 Diagnose.cmd。"; }
            finally { starting = false; }
        });
    }

    private void Stage(int n)
    {
        currentStage = n;
        status.Text = Stages[n];
        fill.SetBounds(0, 0, progress.Width * (n + 1) / Codes.Length, progress.Height);
        trace.AppendLine(watch.ElapsedMilliseconds + " ms  " + Codes[n]);
        detail.Text = software ? "正在使用兼容显示模式，Blender 的渲染设备设置不变。"
            : "内置运行环境，无需另装 Python。首次从移动硬盘读取可能较慢。";
    }

    private void Log(string note)
    {
        trace.AppendLine(watch.ElapsedMilliseconds + " ms  " + note);
        try {
            string home = Environment.GetEnvironmentVariable("NANOFILM_HOME");
            if (String.IsNullOrEmpty(home)) home = Path.Combine(Launcher.Root, "Library");
            string dir = Path.Combine(home, "logs");
            if (!Directory.Exists(dir)) Directory.CreateDirectory(dir);
            File.WriteAllText(Path.Combine(dir, "studio-start.log"), "Nano-Code2video Studio\r\n" + trace.ToString());
        }
        catch (Exception) { /* A diagnostics location must never block startup. */ }
    }

    private static void ActivateHandle(IntPtr handle)
    {
        if (handle == IntPtr.Zero) return;
        if (IsIconic(handle)) ShowWindowAsync(handle, 9);
        SetForegroundWindow(handle);
    }

    private void Reveal()
    {
        if (!Visible) Show();
        if (WindowState == FormWindowState.Minimized) WindowState = FormWindowState.Normal;
        // A secondary launch from Explorer owns foreground permission, not this hidden form.
        // Raise the panel for this request, then return to normal stacking.
        TopMost = true;
        try { BringToFront(); Activate(); ActivateHandle(Handle); }
        finally { TopMost = false; }
    }

    private void ResumeEditor()
    {
        if (!ready || child == null || child.HasExited) return;
        stopMode = false;
        stopAt = -1;
        Hide();
        timer.Interval = 400;
        child.Refresh();
        ActivateHandle(child.MainWindowHandle);
    }

    private void PresentStop()
    {
        if (failed || !ready) { Reveal(); return; }
        stopAt = -1;
        stopMode = true;
        timer.Interval = 160;
        Text = Launcher.Title + "  ·  终止";
        status.Text = "工作台正在运行";
        detail.Text = "仅关闭这份工作台。已生成的帧会保留，提交到云端的任务可能继续计费。";
        end.Enabled = true;
        end.Text = "终止工作台";
        back.Visible = true;
        Reveal();
    }

    private void Stop()
    {
        if (failed) { Finish(1); return; }
        if (!ready && nextStage >= Codes.Length - 1) { Tick(); PresentStop(); return; }
        if (!ready) {
            cancelled = true;
            end.Enabled = false;
            status.Text = "正在终止启动";
            detail.Text = "正在关闭本次启动的工作进程…";
            return;
        }
        if (child == null || child.HasExited) return;
        child.Refresh();
        if (stopAt >= 0 && watch.ElapsedMilliseconds - stopAt >= 10000 && !child.Responding) {
            if (MessageBox.Show(this, "工作台未响应，强制终止可能丢失未保存的修改。确认只终止本次启动的工作台？",
                    Launcher.Title, MessageBoxButtons.YesNo, MessageBoxIcon.Warning,
                    MessageBoxDefaultButton.Button2) == DialogResult.Yes) {
                if (!child.HasExited && !child.Responding) {
                    cancelled = true;
                    child.Kill();
                }
            }
            return;
        }
        if (!child.CloseMainWindow()) {
            detail.Text = "请先在工作台中处理打开的对话框。";
        } else {
            status.Text = "已请求退出工作台";
            detail.Text = "如有未保存的修改或任务，请在工作台确认。";
            ActivateHandle(child.MainWindowHandle);
        }
        stopAt = watch.ElapsedMilliseconds;
        end.Enabled = false;
    }

    private void Fail(string message, int code)
    {
        failed = true;
        timer.Interval = 500;
        Text = Launcher.Title + "  ·  启动检查";
        status.Text = "工作台未能正常打开";
        elapsed.Text = "代码 " + code;
        detail.Text = message;
        end.Text = "关闭";
        end.Enabled = true;
        back.Visible = false;
        Reveal();
        Log("failure " + code);
    }

    private void Finish(int code)
    {
        ExitStatus = code;
        closing = true;
        timer.Stop();
        Close();
    }

    private void Tick()
    {
        try {
            if (activate.WaitOne(0)) {
                if (ready && !failed) ResumeEditor(); else Reveal();
            }
            if (requestStop.WaitOne(0)) PresentStop();
            if (failed) return;
            if (Visible) elapsed.Text = ((int)watch.Elapsed.TotalSeconds) + " 秒";
            if (cancelled && !starting) {
                if (child != null && !child.HasExited) {
                    child.Refresh();
                    if (nextStage == Codes.Length - 1 || child.MainWindowHandle != IntPtr.Zero) {
                        cancelled = false;
                        end.Enabled = true;
                        if (!ready) { ready = true; Stage(Codes.Length-1); }
                        PresentStop();
                        return;
                    }
                    child.Kill();
                    return;
                }
                Log("cancelled");
                Finish(0);
                return;
            }
            if (error != null) { Fail(error, 1); return; }
            if (child != null && child.HasExited) {
                int code = child.ExitCode;
                if (ready && code == 0) { Finish(0); return; }
                // Retry once, only before the editor is handed to the user. Never
                // restart an active session, a cancelled launch or an invalid project.
                if (!starting && !software && !cancelled && !ready && nextStage < Codes.Length-1 &&
                        (code == 3 || code < 0)) {
                    child.WaitForExit();
                    if (nextStage < Codes.Length-1) {
                        child.Dispose();
                        child = null;
                        software = true;
                        trace.AppendLine(watch.ElapsedMilliseconds + " ms  graphics retry " + code);
                        Stage(0);
                        StartEditor();
                        return;
                    }
                }
                string reason = code == 3 ? "页面载入失败，请检查 app 文件夹是否完整并运行 Diagnose.cmd。"
                    : code == 4 ? "项目加载失败。请检查资料库的写入权限和可用空间，运行 Diagnose.cmd 排查。"
                    : "请确认已解压全部文件，运行 Diagnose.cmd 检查内置环境。";
                Fail(reason, code);
                return;
            }
            if (!ready && !cancelled) {
                int n = nextStage;
                if (n != currentStage) Stage(n);
                if (n == Codes.Length - 1) {
                    ready = true;
                    ResumeEditor();
                    Log("window shown");
                } else if (watch.Elapsed.TotalSeconds >= 15) {
                    detail.Text = "正在读取本地文件，已等待 " + ((int)watch.Elapsed.TotalSeconds) + " 秒。无需重复启动，移动硬盘可将整包解压至固态硬盘。";
                }
            }
            if (stopMode && stopAt >= 0 && watch.ElapsedMilliseconds - stopAt >= 10000) {
                child.Refresh();
                end.Enabled = true;
                end.Text = child.Responding ? "终止工作台" : "强制终止";
            }
        }
        catch (InvalidOperationException) {
            if (child != null && child.HasExited) { Finish(child.ExitCode); return; }
            if (!starting) {
                cancelled = false;
                end.Enabled = true;
                detail.Text = "暂时无法完成操作，请稍后重试。";
            }
        }
        catch (System.ComponentModel.Win32Exception) {
            if (child != null && child.HasExited) { Finish(child.ExitCode); return; }
            cancelled = false;
            end.Enabled = true;
            detail.Text = "Windows 拒绝了此操作，请在工作台中确认退出。";
        }
    }

    protected override void OnFormClosing(FormClosingEventArgs e)
    {
        if (!closing && e.CloseReason == CloseReason.UserClosing && !failed) {
            e.Cancel = true;
            if (ready) ResumeEditor(); else Stop();
            return;
        }
        if (failed) ExitStatus = 1;
        base.OnFormClosing(e);
    }

    protected override void Dispose(bool disposing)
    {
        if (disposing) {
            timer.Dispose();
            if (child != null) child.Dispose();
        }
        base.Dispose(disposing);
    }
}
