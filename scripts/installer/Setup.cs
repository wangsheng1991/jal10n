// JaL10n Windows installer (compiled by scripts/build_installer.py with the C#
// compiler that ships with .NET Framework 4.x; keep this file C# 5 compatible).
// The source archive is embedded as a managed resource named "JaL10nPayload.zip".
// GUI: pick folder -> extracts -> shortcuts + uninstall registry entry -> optional
// first-time setup (creates .venv, installs deps, downloads models).
// Silent: JaL10n-vX.Y.Z-Setup.exe /S /DIR=C:\path
using System;
using System.ComponentModel;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Text;
using System.Threading;
using System.Windows.Forms;
using Microsoft.Win32;

namespace JaL10nSetup
{
    public class SetupForm : Form
    {
        private const string Version = "@@VERSION@@";
        private const string ResourceName = "JaL10nPayload.zip";
        private const string AppName = "JaL10n";

        private TextBox _dirBox;
        private Button _browseBtn;
        private Button _installBtn;
        private Button _cancelBtn;
        private CheckBox _runSetupBox;
        private ProgressBar _bar;
        private Label _status;
        private BackgroundWorker _worker;
        private bool _done;
        private string _dir;

        public SetupForm()
        {
            Text = AppName + " 安装程序 " + Version;
            ClientSize = new Size(580, 340);
            FormBorderStyle = FormBorderStyle.FixedDialog;
            MaximizeBox = false;
            MinimizeBox = false;
            StartPosition = FormStartPosition.CenterScreen;
            BackColor = Color.White;
            Font = new Font("Microsoft YaHei UI", 9F);

            Label title = new Label();
            title.Text = AppName + " 安装程序";
            title.Font = new Font("Microsoft YaHei UI", 16F, FontStyle.Bold);
            title.AutoSize = true;
            title.Location = new Point(22, 18);
            Controls.Add(title);

            Label sub = new Label();
            sub.Text = "版本 " + Version + " · 游戏原位汉化 + 中文配音 · 全离线 · 零 API Key";
            sub.ForeColor = Color.FromArgb(90, 98, 112);
            sub.AutoSize = true;
            sub.Location = new Point(25, 56);
            Controls.Add(sub);

            Label desc = new Label();
            desc.Text = "将把程序安装到下方目录，并创建桌面 / 开始菜单快捷方式。\r\n" +
                        "运行环境：Windows 10/11 x64、Python 3.10+（64 位）；首次设置需要联网。\r\n" +
                        "程序不会修改任何游戏文件，卸载只需删除安装目录或使用卸载项。";
            desc.AutoSize = true;
            desc.Location = new Point(25, 88);
            Controls.Add(desc);

            Label dirLbl = new Label();
            dirLbl.Text = "安装目录：";
            dirLbl.AutoSize = true;
            dirLbl.Location = new Point(25, 162);
            Controls.Add(dirLbl);

            _dirBox = new TextBox();
            _dirBox.Location = new Point(100, 158);
            _dirBox.Size = new Size(360, 24);
            _dirBox.Text = DefaultDir();
            Controls.Add(_dirBox);

            _browseBtn = new Button();
            _browseBtn.Text = "浏览…";
            _browseBtn.Location = new Point(468, 156);
            _browseBtn.Size = new Size(86, 28);
            _browseBtn.Click += delegate
            {
                using (FolderBrowserDialog dlg = new FolderBrowserDialog())
                {
                    dlg.Description = "选择 JaL10n 的安装目录";
                    try { dlg.SelectedPath = _dirBox.Text; } catch { }
                    if (dlg.ShowDialog(this) == DialogResult.OK) _dirBox.Text = dlg.SelectedPath;
                }
            };
            Controls.Add(_browseBtn);

            _runSetupBox = new CheckBox();
            _runSetupBox.Text = "安装完成后立即运行首次设置（创建 .venv、安装依赖并下载离线模型，约 440 MB）";
            _runSetupBox.AutoSize = true;
            _runSetupBox.Checked = true;
            _runSetupBox.Location = new Point(25, 198);
            Controls.Add(_runSetupBox);

            Label note = new Label();
            note.Text = "不勾选也可以：以后双击安装目录里的 setup_windows.cmd 即可。";
            note.ForeColor = Color.FromArgb(110, 118, 130);
            note.AutoSize = true;
            note.Location = new Point(43, 222);
            Controls.Add(note);

            _bar = new ProgressBar();
            _bar.Location = new Point(25, 254);
            _bar.Size = new Size(529, 18);
            _bar.Minimum = 0;
            _bar.Maximum = 100;
            Controls.Add(_bar);

            _status = new Label();
            _status.Text = "准备就绪。";
            _status.ForeColor = Color.FromArgb(70, 80, 95);
            _status.AutoSize = true;
            _status.Location = new Point(25, 278);
            Controls.Add(_status);

            _installBtn = new Button();
            _installBtn.Text = "开始安装";
            _installBtn.Location = new Point(430, 296);
            _installBtn.Size = new Size(124, 32);
            _installBtn.Click += OnInstallClick;
            Controls.Add(_installBtn);

            _cancelBtn = new Button();
            _cancelBtn.Text = "取消";
            _cancelBtn.Location = new Point(342, 296);
            _cancelBtn.Size = new Size(78, 32);
            _cancelBtn.Click += delegate { if (!_worker.IsBusy) Close(); };
            Controls.Add(_cancelBtn);

            _worker = new BackgroundWorker();
            _worker.WorkerReportsProgress = true;
            _worker.DoWork += OnWork;
            _worker.ProgressChanged += delegate(object s, ProgressChangedEventArgs e)
            {
                _bar.Value = Math.Max(0, Math.Min(100, e.ProgressPercentage));
                if (e.UserState != null) _status.Text = e.UserState.ToString();
            };
            _worker.RunWorkerCompleted += OnWorkDone;
            FormClosing += delegate(object s, FormClosingEventArgs e) { if (_worker.IsBusy) e.Cancel = true; };
        }

        private static string DefaultDir()
        {
            string local = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
            return Path.Combine(local, AppName);
        }

        private void OnInstallClick(object sender, EventArgs e)
        {
            if (_done)
            {
                Close();
                return;
            }
            if (_worker.IsBusy) return;
            string dir = _dirBox.Text.Trim().Trim('"');
            if (dir.Length == 0)
            {
                MessageBox.Show(this, "请填写安装目录。", AppName, MessageBoxButtons.OK, MessageBoxIcon.Warning);
                return;
            }
            try
            {
                dir = Path.GetFullPath(dir);
            }
            catch (Exception ex)
            {
                MessageBox.Show(this, "安装目录无效：" + ex.Message, AppName, MessageBoxButtons.OK, MessageBoxIcon.Warning);
                return;
            }
            _dir = dir;
            _dirBox.Text = dir;
            _dirBox.Enabled = false;
            _browseBtn.Enabled = false;
            _runSetupBox.Enabled = false;
            _installBtn.Enabled = false;
            _bar.Value = 0;
            _status.Text = "正在解压文件…";
            _worker.RunWorkerAsync(new object[] { dir, _runSetupBox.Checked });
        }

        private static void ExtractPayload(Stream zipStream, string destDir, Action<int, int, string> progress)
        {
            Directory.CreateDirectory(destDir);
            using (ZipArchive zip = new ZipArchive(zipStream, ZipArchiveMode.Read))
            {
                int total = 0;
                foreach (ZipArchiveEntry e in zip.Entries) total++;
                int index = 0;
                foreach (ZipArchiveEntry entry in zip.Entries)
                {
                    index++;
                    string name = entry.FullName.Replace('\\', '/');
                    if (name.EndsWith("/")) continue;
                    // the archive wraps everything in one top-level folder (JaL10n-vX.Y.Z/…)
                    int slash = name.IndexOf('/');
                    if (slash > 0) name = name.Substring(slash + 1);
                    if (name.Length == 0) continue;
                    string[] parts = name.Split('/');
                    bool bad = false;
                    foreach (string part in parts)
                    {
                        if (part.Length == 0 || part == "." || part == "..") bad = true;
                    }
                    if (bad) continue;
                    string full = Path.Combine(destDir, string.Join(Path.DirectorySeparatorChar.ToString(), parts));
                    string parent = Path.GetDirectoryName(full);
                    if (!string.IsNullOrEmpty(parent)) Directory.CreateDirectory(parent);
                    using (Stream input = entry.Open())
                    using (FileStream output = File.Create(full))
                    {
                        input.CopyTo(output);
                    }
                    if (progress != null)
                    {
                        int pct = total > 0 ? (int)(index * 90L / total) : 0;
                        progress(pct, index, Path.GetFileName(name));
                    }
                }
            }
        }

        private static void WriteShortcut(string linkPath, string target, string workingDir, string description)
        {
            try
            {
                string dir = Path.GetDirectoryName(linkPath);
                if (!Directory.Exists(dir)) Directory.CreateDirectory(dir);
                Type shellType = Type.GetTypeFromProgID("WScript.Shell");
                if (shellType == null) return;
                object shell = Activator.CreateInstance(shellType);
                object shortcut = shellType.InvokeMember("CreateShortcut", BindingFlags.InvokeMethod, null, shell, new object[] { linkPath });
                Type scType = shortcut.GetType();
                scType.InvokeMember("TargetPath", BindingFlags.SetProperty, null, shortcut, new object[] { target });
                scType.InvokeMember("WorkingDirectory", BindingFlags.SetProperty, null, shortcut, new object[] { workingDir });
                scType.InvokeMember("Description", BindingFlags.SetProperty, null, shortcut, new object[] { description });
                scType.InvokeMember("Save", BindingFlags.InvokeMethod, null, shortcut, null);
            }
            catch
            {
                // shortcuts are a convenience; never fail the install over them
            }
        }

        private static void WriteUninstaller(string dir)
        {
            // The directory cannot delete itself while cmd.exe is still reading this
            // script, so a tiny helper batch is written to %TEMP%, started minimized,
            // waits a moment and then removes the install directory (and itself).
            string cmd =
                "@echo off\r\n" +
                "setlocal\r\n" +
                "set \"DIR=%~dp0\"\r\n" +
                "if \"%DIR:~-1%\"==\"\\\" set \"DIR=%DIR:~0,-1%\"\r\n" +
                "del \"%USERPROFILE%\\Desktop\\JaL10n.lnk\" >nul 2>nul\r\n" +
                "del \"%APPDATA%\\Microsoft\\Windows\\Start Menu\\Programs\\JaL10n.lnk\" >nul 2>nul\r\n" +
                "reg delete \"HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\JaL10n\" /f >nul 2>nul\r\n" +
                "set \"HELPER=%TEMP%\\JaL10n-uninstall.cmd\"\r\n" +
                "> \"%HELPER%\" echo @echo off\r\n" +
                ">> \"%HELPER%\" echo timeout /t 2 /nobreak ^>nul\r\n" +
                ">> \"%HELPER%\" echo rmdir /s /q \"%DIR%\"\r\n" +
                ">> \"%HELPER%\" echo (goto^) 2^>nul ^& del \"%%~f0\" ^>nul 2^>nul\r\n" +
                "cd /d \"%TEMP%\"\r\n" +
                "start \"\" /min cmd /c \"%HELPER%\"\r\n";
            File.WriteAllText(Path.Combine(dir, "uninstall.cmd"), cmd, Encoding.ASCII);
        }

        private static void RegisterUninstall(string dir)
        {
            try
            {
                using (RegistryKey key = Registry.CurrentUser.CreateSubKey(@"Software\Microsoft\Windows\CurrentVersion\Uninstall\" + AppName))
                {
                    key.SetValue("DisplayName", AppName + " " + Version + " — 游戏原位汉化 + 中文配音");
                    key.SetValue("DisplayVersion", Version);
                    key.SetValue("Publisher", "JaL10n");
                    key.SetValue("InstallLocation", dir);
                    key.SetValue("UninstallString", "\"" + Path.Combine(dir, "uninstall.cmd") + "\"");
                    key.SetValue("NoModify", 1, RegistryValueKind.DWord);
                    key.SetValue("NoRepair", 1, RegistryValueKind.DWord);
                }
            }
            catch { }
        }

        private void OnWork(object sender, DoWorkEventArgs e)
        {
            object[] args = (object[])e.Argument;
            string dir = (string)args[0];
            bool runSetup = (bool)args[1];
            try
            {
                Assembly asm = Assembly.GetExecutingAssembly();
                using (Stream res = asm.GetManifestResourceStream(ResourceName))
                {
                    if (res == null) throw new InvalidOperationException("安装包损坏：找不到内嵌资源 " + ResourceName);
                    ExtractPayload(res, dir, delegate(int pct, int n, string name)
                    {
                        _worker.ReportProgress(pct, "正在解压 (" + n + ")… " + name);
                    });
                }
                _worker.ReportProgress(92, "正在创建卸载入口与快捷方式…");
                WriteUninstaller(dir);
                string target = Path.Combine(dir, "run_launcher.cmd");
                string desktop = Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory);
                string programs = Environment.GetFolderPath(Environment.SpecialFolder.Programs);
                WriteShortcut(Path.Combine(desktop, AppName + ".lnk"), target, dir, "JaL10n 游戏原位汉化与配音");
                WriteShortcut(Path.Combine(programs, AppName + ".lnk"), target, dir, "JaL10n 游戏原位汉化与配音");
                RegisterUninstall(dir);
                _worker.ReportProgress(96, "安装完成。");
                if (runSetup)
                {
                    ProcessStartInfo psi = new ProcessStartInfo();
                    psi.FileName = "cmd.exe";
                    psi.Arguments = "/c \"\"" + Path.Combine(dir, "setup_windows.cmd") + "\"\"";
                    psi.WorkingDirectory = dir;
                    psi.UseShellExecute = true;
                    Process.Start(psi);
                }
                e.Result = dir;
            }
            catch (Exception ex)
            {
                e.Result = ex;
            }
        }

        private void OnWorkDone(object sender, RunWorkerCompletedEventArgs e)
        {
            _installBtn.Enabled = true;
            if (e.Result is Exception)
            {
                Exception ex = (Exception)e.Result;
                _status.Text = "安装失败：" + ex.Message;
                _dirBox.Enabled = true;
                _browseBtn.Enabled = true;
                _runSetupBox.Enabled = true;
                MessageBox.Show(this, "安装失败：\r\n" + ex.Message, AppName, MessageBoxButtons.OK, MessageBoxIcon.Error);
                return;
            }
            _done = true;
            _bar.Value = 100;
            _status.Text = "安装完成。";
            _installBtn.Text = "完成";
            _cancelBtn.Visible = false;
            MessageBox.Show(this, "JaL10n " + Version + " 已安装到：\r\n" + _dir +
                (_runSetupBox.Checked ? "\r\n\r\n已启动首次设置窗口，请按提示完成依赖与模型下载。" : "\r\n\r\n请先运行安装目录里的 setup_windows.cmd 完成首次设置，再双击 run_launcher.cmd 启动。"),
                AppName, MessageBoxButtons.OK, MessageBoxIcon.Information);
        }

        [STAThread]
        public static int Main(string[] args)
        {
            bool silent = false;
            string dirArg = null;
            foreach (string a in args)
            {
                if (a == "/S" || a == "/s" || a == "--silent") silent = true;
                else if (a.StartsWith("/DIR=", StringComparison.OrdinalIgnoreCase)) dirArg = a.Substring(5).Trim('"');
                else if (a.StartsWith("/dir=", StringComparison.OrdinalIgnoreCase)) dirArg = a.Substring(5).Trim('"');
            }
            if (silent)
            {
                string dir = string.IsNullOrEmpty(dirArg) ? DefaultDir() : Path.GetFullPath(dirArg);
                try
                {
                    Assembly asm = Assembly.GetExecutingAssembly();
                    using (Stream res = asm.GetManifestResourceStream(ResourceName))
                    {
                        if (res == null) throw new InvalidOperationException("missing payload resource");
                        ExtractPayload(res, dir, null);
                    }
                    WriteUninstaller(dir);
                    return 0;
                }
                catch (Exception ex)
                {
                    try { File.WriteAllText(Path.Combine(Path.GetTempPath(), "JaL10n-setup-error.txt"), ex.ToString()); } catch { }
                    return 1;
                }
            }
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Application.Run(new SetupForm());
            return 0;
        }
    }
}
