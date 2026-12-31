"""Generador del instalador único autoextraíble Windows x64 (.exe) sin permisos UAC.

Empaqueta la salida compilada de PyInstaller (``dist/ControlTiempos``) junto con un
desinstalador gráfico nativo dentro de un único archivo ejecutable descargable:

    Control_de_Tiempos_Gente_Util_PC_x64_Setup.exe

Características (cumple sección 6.2 y RNF-11):
- 1 solo archivo ``.exe`` listo para subir a GitHub Releases y ejecutar con doble clic.
- Manifiesto ``requestedExecutionLevel level="asInvoker"`` (cero permisos de administrador).
- Asistente gráfico corporativo Gente Útil con barra de progreso real, elección de carpeta
  (por defecto ``%LOCALAPPDATA%\\Programs\\ControlTiempos``), accesos directos en Escritorio
  y Menú Inicio, inicio automático opcional en ``HKCU\\...\\Run`` y registro en
  *Aplicaciones instaladas* de Windows (``HKCU\\...\\Uninstall\\ControlTiempos``).
- Soporta modo desatendido ``--silent`` y ``--dir=<ruta>`` para pruebas automatizadas.
"""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ / "src") not in sys.path:
    sys.path.insert(0, str(RAIZ / "src"))

from config import rutas  # noqa: E402

MAGIC_TRAILER = b"CTSETUP1"

MANIFIESTO_AS_INVOKER = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<assembly xmlns="urn:schemas-microsoft-com:asm.v1" manifestVersion="1.0">
  <assemblyIdentity version="1.3.0.0" processorArchitecture="amd64" name="GenteUtil.ControlTiempos.Setup" type="win32"/>
  <description>Instalador Control de Tiempos - Gente Util (x64)</description>
  <trustInfo xmlns="urn:schemas-microsoft-com:asm.v3">
    <security>
      <requestedPrivileges>
        <requestedExecutionLevel level="asInvoker" uiAccess="false"/>
      </requestedPrivileges>
    </security>
  </trustInfo>
  <compatibility xmlns="urn:schemas-microsoft-com:compatibility.v1">
    <application>
      <supportedOS Id="{8e0f7a12-bfb3-4fe8-b9a5-48fd50a15a9a}"/>
      <supportedOS Id="{1f676c76-80e1-4239-95bb-83d0f6d0da78}"/>
      <supportedOS Id="{4a2f28e3-53b9-4441-ba9c-d69d4a4a6e38}"/>
      <supportedOS Id="{35138b9a-5d96-4fbd-8e2d-a2440225f93a}"/>
    </application>
  </compatibility>
</assembly>
"""

CS_UNINSTALLER = r"""
using System;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Windows.Forms;
using Microsoft.Win32;

internal static class DesinstaladorProgram
{
    [DllImport("user32.dll")]
    private static extern bool SetProcessDPIAware();

    [STAThread]
    private static int Main(string[] args)
    {
        try { SetProcessDPIAware(); } catch { }
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);

        bool silent = false;
        foreach (string a in args)
        {
            if (string.Equals(a, "--silent", StringComparison.OrdinalIgnoreCase) ||
                string.Equals(a, "/S", StringComparison.OrdinalIgnoreCase))
            {
                silent = true;
            }
        }

        if (!silent)
        {
            DialogResult r = MessageBox.Show(
                "¿Deseas desinstalar Control de Tiempos — Gente Útil de este equipo?\n\n" +
                "Tus registros históricos, copias de seguridad y reportes PDF en tu carpeta personal se conservarán intactos.",
                "Desinstalar Control de Tiempos",
                MessageBoxButtons.YesNo,
                MessageBoxIcon.Question
            );
            if (r != DialogResult.Yes) return 0;
        }

        try
        {
            foreach (Process p in Process.GetProcessesByName("ControlTiempos"))
            {
                try { p.Kill(); p.WaitForExit(3000); } catch { }
            }
        }
        catch { }

        string nombreLnk = "Control de Tiempos - Gente Util.lnk";
        EliminarArchivoSeguro(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory), nombreLnk));
        EliminarArchivoSeguro(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Programs), nombreLnk));
        string carpetaMenu = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Programs), "Control de Tiempos — Gente Util");
        try { if (Directory.Exists(carpetaMenu)) Directory.Delete(carpetaMenu, true); } catch { }

        try
        {
            using (RegistryKey rk = Registry.CurrentUser.OpenSubKey(@"Software\Microsoft\Windows\CurrentVersion\Run", true))
            {
                if (rk != null) rk.DeleteValue("ControlTiempos", false);
            }
        }
        catch { }

        try
        {
            Registry.CurrentUser.DeleteSubKeyTree(@"Software\Microsoft\Windows\CurrentVersion\Uninstall\ControlTiempos", false);
        }
        catch { }

        string installDir = Path.GetDirectoryName(Application.ExecutablePath);
        if (!string.IsNullOrEmpty(installDir) && Directory.Exists(installDir))
        {
            ProcessStartInfo psi = new ProcessStartInfo("cmd.exe",
                "/C ping 127.0.0.1 -n 2 >nul & rmdir /s /q \"" + installDir + "\"");
            psi.CreateNoWindow = true;
            psi.UseShellExecute = false;
            psi.WindowStyle = ProcessWindowStyle.Hidden;
            try { Process.Start(psi); } catch { }
        }

        if (!silent)
        {
            MessageBox.Show(
                "Control de Tiempos — Gente Útil se desinstaló correctamente.",
                "Desinstalación completada",
                MessageBoxButtons.OK,
                MessageBoxIcon.Information
            );
        }
        return 0;
    }

    private static void EliminarArchivoSeguro(string ruta)
    {
        try { if (File.Exists(ruta)) File.Delete(ruta); } catch { }
    }
}
"""

CS_SETUP = r"""
using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Windows.Forms;
using Microsoft.Win32;

internal sealed class SliceStream : Stream
{
    private readonly Stream _baseStream;
    private readonly long _offset;
    private readonly long _length;
    private long _pos;

    public SliceStream(Stream baseStream, long offset, long length)
    {
        _baseStream = baseStream;
        _offset = offset;
        _length = length;
        _pos = 0;
        _baseStream.Position = _offset;
    }

    public override bool CanRead { get { return true; } }
    public override bool CanSeek { get { return true; } }
    public override bool CanWrite { get { return false; } }
    public override long Length { get { return _length; } }

    public override long Position
    {
        get { return _pos; }
        set { Seek(value, SeekOrigin.Begin); }
    }

    public override void Flush() { }

    public override int Read(byte[] buffer, int offset, int count)
    {
        long remaining = _length - _pos;
        if (remaining <= 0) return 0;
        if (count > remaining) count = (int)remaining;
        _baseStream.Position = _offset + _pos;
        int read = _baseStream.Read(buffer, offset, count);
        _pos += read;
        return read;
    }

    public override long Seek(long offset, SeekOrigin origin)
    {
        long target = _pos;
        if (origin == SeekOrigin.Begin) target = offset;
        else if (origin == SeekOrigin.Current) target = _pos + offset;
        else if (origin == SeekOrigin.End) target = _length + offset;

        if (target < 0) target = 0;
        if (target > _length) target = _length;
        _pos = target;
        _baseStream.Position = _offset + _pos;
        return _pos;
    }

    public override void SetLength(long value) { throw new NotSupportedException(); }
    public override void Write(byte[] buffer, int offset, int count) { throw new NotSupportedException(); }
}

internal static class SetupEngine
{
    public const string AppVersion = "__APP_VERSION__";
    public const string AppDisplayName = "Control de Tiempos — Gente Útil";
    public const string ExeName = "ControlTiempos.exe";

    public static string DefaultInstallDir()
    {
        string local = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
        return Path.Combine(local, "Programs", "ControlTiempos");
    }

    public static bool LocateEmbeddedZip(string exePath, out long offset, out long length)
    {
        offset = 0;
        length = 0;
        using (FileStream fs = new FileStream(exePath, FileMode.Open, FileAccess.Read, FileShare.Read))
        {
            if (fs.Length < 32) return false;
            fs.Position = fs.Length - 24;
            byte[] trailer = new byte[24];
            int n = fs.Read(trailer, 0, 24);
            if (n != 24) return false;
            string magic = Encoding.ASCII.GetString(trailer, 16, 8);
            if (magic != "CTSETUP1") return false;
            offset = BitConverter.ToInt64(trailer, 0);
            length = BitConverter.ToInt64(trailer, 8);
            return offset > 0 && length > 0 && (offset + length + 24 <= fs.Length);
        }
    }

    public static void RunInstall(
        string exePath,
        string targetDir,
        bool createShortcuts,
        bool enableAutostart,
        Action<int, string> onProgress)
    {
        long zipOffset, zipLength;
        if (!LocateEmbeddedZip(exePath, out zipOffset, out zipLength))
        {
            throw new InvalidOperationException("No se encontró el paquete comprimido dentro del instalador.");
        }

        if (onProgress != null) onProgress(3, "Cerrando instancias activas...");
        try
        {
            foreach (Process p in Process.GetProcessesByName("ControlTiempos"))
            {
                try { p.Kill(); p.WaitForExit(4000); } catch { }
            }
        }
        catch { }

        Directory.CreateDirectory(targetDir);

        long totalBytesExtracted = 0;
        using (FileStream fs = new FileStream(exePath, FileMode.Open, FileAccess.Read, FileShare.Read))
        using (SliceStream slice = new SliceStream(fs, zipOffset, zipLength))
        using (ZipArchive archive = new ZipArchive(slice, ZipArchiveMode.Read))
        {
            int totalEntries = Math.Max(1, archive.Entries.Count);
            int idx = 0;
            string fullTargetRoot = Path.GetFullPath(targetDir);
            if (!fullTargetRoot.EndsWith(Path.DirectorySeparatorChar.ToString()))
            {
                fullTargetRoot += Path.DirectorySeparatorChar;
            }

            foreach (ZipArchiveEntry entry in archive.Entries)
            {
                idx++;
                string rel = entry.FullName.Replace('/', Path.DirectorySeparatorChar);
                if (string.IsNullOrEmpty(rel)) continue;

                string destPath = Path.GetFullPath(Path.Combine(targetDir, rel));
                if (!destPath.StartsWith(fullTargetRoot, StringComparison.OrdinalIgnoreCase))
                {
                    continue;
                }

                if (string.IsNullOrEmpty(entry.Name))
                {
                    Directory.CreateDirectory(destPath);
                    continue;
                }

                string parent = Path.GetDirectoryName(destPath);
                if (!string.IsNullOrEmpty(parent)) Directory.CreateDirectory(parent);

                using (Stream inStream = entry.Open())
                using (FileStream outStream = new FileStream(destPath, FileMode.Create, FileAccess.Write, FileShare.None))
                {
                    inStream.CopyTo(outStream);
                }
                totalBytesExtracted += entry.Length;

                int pct = 5 + (int)((idx * 85L) / totalEntries);
                if (onProgress != null && (idx % 7 == 0 || idx == totalEntries))
                {
                    onProgress(pct, "Instalando: " + entry.Name);
                }
            }
        }

        string installedExe = Path.Combine(targetDir, ExeName);
        string uninstallerExe = Path.Combine(targetDir, "Desinstalar_ControlTiempos.exe");

        if (createShortcuts)
        {
            if (onProgress != null) onProgress(92, "Creando accesos directos...");
            string lnkName = "Control de Tiempos - Gente Util.lnk";
            CreateShortcut(
                Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory), lnkName),
                installedExe,
                targetDir,
                installedExe
            );
            string programsFolder = Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.Programs),
                "Control de Tiempos — Gente Util"
            );
            Directory.CreateDirectory(programsFolder);
            CreateShortcut(
                Path.Combine(programsFolder, lnkName),
                installedExe,
                targetDir,
                installedExe
            );
        }

        if (onProgress != null) onProgress(96, "Registrando aplicación en Windows...");
        try
        {
            using (RegistryKey rk = Registry.CurrentUser.CreateSubKey(@"Software\Microsoft\Windows\CurrentVersion\Run"))
            {
                if (rk != null)
                {
                    if (enableAutostart)
                        rk.SetValue("ControlTiempos", "\"" + installedExe + "\" --bandeja", RegistryValueKind.String);
                    else
                        rk.DeleteValue("ControlTiempos", false);
                }
            }
        }
        catch { }

        try
        {
            using (RegistryKey uk = Registry.CurrentUser.CreateSubKey(@"Software\Microsoft\Windows\CurrentVersion\Uninstall\ControlTiempos"))
            {
                if (uk != null)
                {
                    uk.SetValue("DisplayName", AppDisplayName, RegistryValueKind.String);
                    uk.SetValue("DisplayVersion", AppVersion, RegistryValueKind.String);
                    uk.SetValue("Publisher", "Gente Útil", RegistryValueKind.String);
                    uk.SetValue("InstallLocation", targetDir, RegistryValueKind.String);
                    uk.SetValue("DisplayIcon", installedExe, RegistryValueKind.String);
                    uk.SetValue("UninstallString", "\"" + uninstallerExe + "\"", RegistryValueKind.String);
                    uk.SetValue("QuietUninstallString", "\"" + uninstallerExe + "\" --silent", RegistryValueKind.String);
                    uk.SetValue("NoModify", 1, RegistryValueKind.DWord);
                    uk.SetValue("NoRepair", 1, RegistryValueKind.DWord);
                    uk.SetValue("EstimatedSize", (int)Math.Max(1024L, totalBytesExtracted / 1024L), RegistryValueKind.DWord);
                }
            }
        }
        catch { }

        if (onProgress != null) onProgress(100, "¡Instalación completada!");
    }

    private static void CreateShortcut(string lnkPath, string targetExe, string workDir, string iconExe)
    {
        try
        {
            Type shellType = Type.GetTypeFromProgID("WScript.Shell");
            if (shellType == null) return;
            object shell = Activator.CreateInstance(shellType);
            object shortcut = shellType.InvokeMember("CreateShortcut", BindingFlags.InvokeMethod, null, shell, new object[] { lnkPath });
            Type scType = shortcut.GetType();
            scType.InvokeMember("TargetPath", BindingFlags.SetProperty, null, shortcut, new object[] { targetExe });
            scType.InvokeMember("WorkingDirectory", BindingFlags.SetProperty, null, shortcut, new object[] { workDir });
            scType.InvokeMember("IconLocation", BindingFlags.SetProperty, null, shortcut, new object[] { iconExe + ",0" });
            scType.InvokeMember("Description", BindingFlags.SetProperty, null, shortcut, new object[] { AppDisplayName });
            scType.InvokeMember("Save", BindingFlags.InvokeMethod, null, shortcut, null);
        }
        catch { }
    }
}

internal sealed class SetupForm : Form
{
    private readonly TextBox _txtDir;
    private readonly Button _btnBrowse;
    private readonly CheckBox _chkShortcuts;
    private readonly CheckBox _chkAutostart;
    private readonly CheckBox _chkLaunch;
    private readonly ProgressBar _bar;
    private readonly Label _lblStatus;
    private readonly Button _btnInstall;
    private readonly Button _btnCancel;
    private bool _installing;
    private bool _finished;

    public SetupForm(string initialDir)
    {
        Text = "Instalador · Control de Tiempos — Gente Útil (x64)";
        ClientSize = new Size(560, 415);
        FormBorderStyle = FormBorderStyle.FixedDialog;
        MaximizeBox = false;
        StartPosition = FormStartPosition.CenterScreen;
        BackColor = Color.FromArgb(248, 250, 252);
        Font = new Font("Segoe UI", 9.5f, FontStyle.Regular);
        try { Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); } catch { }

        Panel header = new Panel();
        header.Dock = DockStyle.Top;
        header.Height = 96;
        header.BackColor = Color.FromArgb(0, 45, 114);

        Label lblBrand = new Label();
        lblBrand.Text = "GENTE ÚTIL · WINDOWS x64";
        lblBrand.ForeColor = Color.FromArgb(147, 197, 253);
        lblBrand.Font = new Font("Segoe UI", 8.5f, FontStyle.Bold);
        lblBrand.Location = new Point(24, 16);
        lblBrand.AutoSize = true;

        Label lblTitle = new Label();
        lblTitle.Text = "Control de Tiempos v" + SetupEngine.AppVersion;
        lblTitle.ForeColor = Color.White;
        lblTitle.Font = new Font("Segoe UI", 16f, FontStyle.Bold);
        lblTitle.Location = new Point(22, 34);
        lblTitle.AutoSize = true;

        Label lblSub = new Label();
        lblSub.Text = "Instalación completa en 1 clic (no requiere permisos de administrador)";
        lblSub.ForeColor = Color.FromArgb(219, 234, 254);
        lblSub.Font = new Font("Segoe UI", 9f, FontStyle.Regular);
        lblSub.Location = new Point(24, 67);
        lblSub.AutoSize = true;

        header.Controls.Add(lblBrand);
        header.Controls.Add(lblTitle);
        header.Controls.Add(lblSub);
        Controls.Add(header);

        Label lblDirTitle = new Label();
        lblDirTitle.Text = "Carpeta de instalación:";
        lblDirTitle.Font = new Font("Segoe UI", 9.5f, FontStyle.Bold);
        lblDirTitle.ForeColor = Color.FromArgb(15, 23, 42);
        lblDirTitle.Location = new Point(24, 114);
        lblDirTitle.AutoSize = true;
        Controls.Add(lblDirTitle);

        _txtDir = new TextBox();
        _txtDir.Text = initialDir;
        _txtDir.Location = new Point(24, 138);
        _txtDir.Size = new Size(412, 27);
        Controls.Add(_txtDir);

        _btnBrowse = new Button();
        _btnBrowse.Text = "Cambiar...";
        _btnBrowse.Location = new Point(444, 136);
        _btnBrowse.Size = new Size(92, 29);
        _btnBrowse.FlatStyle = FlatStyle.System;
        _btnBrowse.Click += OnBrowse;
        Controls.Add(_btnBrowse);

        _chkShortcuts = new CheckBox();
        _chkShortcuts.Text = "Crear accesos directos en el Escritorio y en el Menú Inicio";
        _chkShortcuts.Checked = true;
        _chkShortcuts.Location = new Point(26, 182);
        _chkShortcuts.AutoSize = true;
        Controls.Add(_chkShortcuts);

        _chkAutostart = new CheckBox();
        _chkAutostart.Text = "Iniciar automáticamente con Windows (en la bandeja del sistema)";
        _chkAutostart.Checked = true;
        _chkAutostart.Location = new Point(26, 212);
        _chkAutostart.AutoSize = true;
        Controls.Add(_chkAutostart);

        _chkLaunch = new CheckBox();
        _chkLaunch.Text = "Abrir Control de Tiempos al finalizar la instalación";
        _chkLaunch.Checked = true;
        _chkLaunch.Location = new Point(26, 242);
        _chkLaunch.AutoSize = true;
        Controls.Add(_chkLaunch);

        _lblStatus = new Label();
        _lblStatus.Text = "Listo para instalar en este equipo (Windows 64 bits).";
        _lblStatus.ForeColor = Color.FromArgb(71, 85, 105);
        _lblStatus.Location = new Point(24, 284);
        _lblStatus.Size = new Size(512, 20);
        Controls.Add(_lblStatus);

        _bar = new ProgressBar();
        _bar.Location = new Point(24, 308);
        _bar.Size = new Size(512, 22);
        _bar.Minimum = 0;
        _bar.Maximum = 100;
        _bar.Value = 0;
        Controls.Add(_bar);

        Panel footerLine = new Panel();
        footerLine.BackColor = Color.FromArgb(226, 232, 240);
        footerLine.Location = new Point(0, 350);
        footerLine.Size = new Size(560, 1);
        Controls.Add(footerLine);

        _btnInstall = new Button();
        _btnInstall.Text = "Instalar ahora";
        _btnInstall.Font = new Font("Segoe UI", 9.5f, FontStyle.Bold);
        _btnInstall.BackColor = Color.FromArgb(0, 61, 149);
        _btnInstall.ForeColor = Color.White;
        _btnInstall.FlatStyle = FlatStyle.Flat;
        _btnInstall.FlatAppearance.BorderSize = 0;
        _btnInstall.Location = new Point(386, 365);
        _btnInstall.Size = new Size(150, 36);
        _btnInstall.Cursor = Cursors.Hand;
        _btnInstall.Click += OnInstallClick;
        Controls.Add(_btnInstall);

        _btnCancel = new Button();
        _btnCancel.Text = "Cancelar";
        _btnCancel.Location = new Point(282, 365);
        _btnCancel.Size = new Size(94, 36);
        _btnCancel.FlatStyle = FlatStyle.System;
        _btnCancel.Click += (s, e) => { if (!_installing) Close(); };
        Controls.Add(_btnCancel);
    }

    private void OnBrowse(object sender, EventArgs e)
    {
        using (FolderBrowserDialog dlg = new FolderBrowserDialog())
        {
            dlg.Description = "Selecciona la carpeta donde se instalará Control de Tiempos:";
            dlg.SelectedPath = _txtDir.Text;
            if (dlg.ShowDialog(this) == DialogResult.OK)
            {
                _txtDir.Text = dlg.SelectedPath;
            }
        }
    }

    private void OnInstallClick(object sender, EventArgs e)
    {
        if (_finished)
        {
            if (_chkLaunch.Checked)
            {
                string installedExe = Path.Combine(_txtDir.Text.Trim(), SetupEngine.ExeName);
                if (File.Exists(installedExe))
                {
                    ProcessStartInfo psi = new ProcessStartInfo(installedExe);
                    psi.WorkingDirectory = _txtDir.Text.Trim();
                    psi.UseShellExecute = true;
                    try { Process.Start(psi); } catch { }
                }
            }
            Close();
            return;
        }

        string targetDir = _txtDir.Text.Trim();
        if (string.IsNullOrEmpty(targetDir))
        {
            MessageBox.Show(this, "Indica una carpeta de instalación válida.", "Carpeta requerida", MessageBoxButtons.OK, MessageBoxIcon.Warning);
            return;
        }

        _installing = true;
        _txtDir.Enabled = false;
        _btnBrowse.Enabled = false;
        _chkShortcuts.Enabled = false;
        _chkAutostart.Enabled = false;
        _btnInstall.Enabled = false;
        _btnCancel.Enabled = false;

        bool doShortcuts = _chkShortcuts.Checked;
        bool doAutostart = _chkAutostart.Checked;
        string selfExe = Application.ExecutablePath;

        Thread worker = new Thread(() =>
        {
            try
            {
                SetupEngine.RunInstall(selfExe, targetDir, doShortcuts, doAutostart, (pct, msg) =>
                {
                    try
                    {
                        BeginInvoke((Action)(() =>
                        {
                            _bar.Value = Math.Max(0, Math.Min(100, pct));
                            _lblStatus.Text = msg;
                        }));
                    }
                    catch { }
                });

                BeginInvoke((Action)(() =>
                {
                    _installing = false;
                    _finished = true;
                    _bar.Value = 100;
                    _lblStatus.ForeColor = Color.FromArgb(21, 128, 61);
                    _lblStatus.Font = new Font("Segoe UI", 9.5f, FontStyle.Bold);
                    _lblStatus.Text = "¡Instalación completada correctamente!";
                    _btnInstall.Enabled = true;
                    _btnInstall.BackColor = Color.FromArgb(21, 128, 61);
                    _btnInstall.Text = "Finalizar";
                }));
            }
            catch (Exception ex)
            {
                BeginInvoke((Action)(() =>
                {
                    _installing = false;
                    _txtDir.Enabled = true;
                    _btnBrowse.Enabled = true;
                    _chkShortcuts.Enabled = true;
                    _chkAutostart.Enabled = true;
                    _btnInstall.Enabled = true;
                    _btnCancel.Enabled = true;
                    _lblStatus.ForeColor = Color.FromArgb(185, 28, 28);
                    _lblStatus.Text = "Error durante la instalación.";
                    MessageBox.Show(this, "No se pudo completar la instalación:\n\n" + ex.Message, "Error", MessageBoxButtons.OK, MessageBoxIcon.Error);
                }));
            }
        });
        worker.IsBackground = true;
        worker.Start();
    }

    protected override void OnFormClosing(FormClosingEventArgs e)
    {
        if (_installing) e.Cancel = true;
        base.OnFormClosing(e);
    }
}

internal static class SetupProgram
{
    [DllImport("user32.dll")]
    private static extern bool SetProcessDPIAware();

    [STAThread]
    private static int Main(string[] args)
    {
        try { SetProcessDPIAware(); } catch { }
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);

        bool silent = false;
        bool shortcuts = true;
        bool autostart = true;
        bool launch = false;
        string targetDir = SetupEngine.DefaultInstallDir();

        foreach (string a in args)
        {
            if (string.Equals(a, "--silent", StringComparison.OrdinalIgnoreCase) ||
                string.Equals(a, "/S", StringComparison.OrdinalIgnoreCase))
            {
                silent = true;
            }
            else if (a.StartsWith("--dir=", StringComparison.OrdinalIgnoreCase))
            {
                targetDir = a.Substring(6).Trim('"');
            }
            else if (string.Equals(a, "--no-shortcuts", StringComparison.OrdinalIgnoreCase))
            {
                shortcuts = false;
            }
            else if (string.Equals(a, "--no-autostart", StringComparison.OrdinalIgnoreCase))
            {
                autostart = false;
            }
            else if (string.Equals(a, "--launch", StringComparison.OrdinalIgnoreCase))
            {
                launch = true;
            }
        }

        if (silent)
        {
            try
            {
                SetupEngine.RunInstall(Application.ExecutablePath, targetDir, shortcuts, autostart, null);
                if (launch)
                {
                    string installedExe = Path.Combine(targetDir, SetupEngine.ExeName);
                    if (File.Exists(installedExe)) Process.Start(installedExe);
                }
                return 0;
            }
            catch (Exception ex)
            {
                Console.Error.WriteLine(ex.ToString());
                return 1;
            }
        }

        Application.Run(new SetupForm(targetDir));
        return 0;
    }
}
"""


def localizar_csc() -> Path:
    """Localiza el compilador C# de 64 bits integrado en Windows (.NET Framework 4)."""
    candidatos = [
        Path(os.environ.get("WINDIR", r"C:\Windows"))
        / "Microsoft.NET"
        / "Framework64"
        / "v4.0.30319"
        / "csc.exe",
        Path(os.environ.get("WINDIR", r"C:\Windows"))
        / "Microsoft.NET"
        / "Framework"
        / "v4.0.30319"
        / "csc.exe",
    ]
    for c in candidatos:
        if c.is_file():
            return c
    raise FileNotFoundError("No se encontró csc.exe de .NET Framework v4.0.30319 en Windows.")


def construir_instalador_unico_x64(
    carpeta_pyinstaller: Path | None = None,
    ruta_salida_exe: Path | None = None,
) -> Path:
    """Construye el instalador único ``Control_de_Tiempos_Gente_Util_PC_x64_Setup.exe``."""
    origen_app = carpeta_pyinstaller or (RAIZ / "dist" / rutas.NOMBRE_APP)
    exe_principal = origen_app / "ControlTiempos.exe"
    if not exe_principal.is_file():
        raise FileNotFoundError(
            f"No existe el binario compilado en {exe_principal}. "
            "Ejecuta primero PyInstaller con build/control_tiempos.spec."
        )

    destino_exe = ruta_salida_exe or (
        RAIZ / "dist" / "Control_de_Tiempos_Gente_Util_PC_x64_Setup.exe"
    )
    destino_exe.parent.mkdir(parents=True, exist_ok=True)

    csc = localizar_csc()
    icono = RAIZ / "src" / "assets" / "icono_app.ico"

    with tempfile.TemporaryDirectory(prefix="ct_setup_build_") as tmp_str:
        tmp = Path(tmp_str)
        manifest_path = tmp / "app.manifest"
        manifest_path.write_text(MANIFIESTO_AS_INVOKER, encoding="utf-8")

        # 1. Compilar Desinstalar_ControlTiempos.exe
        uninst_cs = tmp / "Uninstaller.cs"
        uninst_exe = tmp / "Desinstalar_ControlTiempos.exe"
        uninst_cs.write_text(CS_UNINSTALLER, encoding="utf-8-sig")

        cmd_uninst = [
            str(csc),
            "/nologo",
            "/optimize+",
            "/platform:x64",
            "/target:winexe",
            f"/out:{uninst_exe}",
            f"/win32manifest:{manifest_path}",
            f"/win32icon:{icono}",
            "/r:System.dll",
            "/r:System.Drawing.dll",
            "/r:System.Windows.Forms.dll",
            str(uninst_cs),
        ]
        subprocess.run(cmd_uninst, check=True)

        # 2. Empaquetar dist/ControlTiempos + Desinstalar_ControlTiempos.exe + manual en payload.zip
        payload_zip = tmp / "payload.zip"
        print("Comprimiendo binarios de PC x64 para el instalador único...")
        with zipfile.ZipFile(
            payload_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6
        ) as zf:
            for archivo in sorted(origen_app.rglob("*")):
                if archivo.is_file():
                    arcname = archivo.relative_to(origen_app).as_posix()
                    zf.write(archivo, arcname)
            zf.write(uninst_exe, "Desinstalar_ControlTiempos.exe")
            manual = RAIZ / "docs" / "manual_usuario.md"
            if manual.is_file():
                zf.write(manual, "docs/manual_usuario.md")

        # 3. Compilar stub gráfico SetupStub.exe
        setup_cs = tmp / "Setup.cs"
        stub_exe = tmp / "SetupStub.exe"
        codigo_setup = CS_SETUP.replace("__APP_VERSION__", rutas.VERSION)
        setup_cs.write_text(codigo_setup, encoding="utf-8-sig")

        cmd_setup = [
            str(csc),
            "/nologo",
            "/optimize+",
            "/platform:x64",
            "/target:winexe",
            f"/out:{stub_exe}",
            f"/win32manifest:{manifest_path}",
            f"/win32icon:{icono}",
            "/r:System.dll",
            "/r:System.Core.dll",
            "/r:System.Drawing.dll",
            "/r:System.Windows.Forms.dll",
            "/r:System.IO.Compression.dll",
            "/r:System.IO.Compression.FileSystem.dll",
            str(setup_cs),
        ]
        subprocess.run(cmd_setup, check=True)

        # 4. Ensamblar el único archivo .exe autoextraíble: [SetupStub.exe][payload.zip][offset:8][length:8][CTSETUP1:8]
        offset_zip = stub_exe.stat().st_size
        length_zip = payload_zip.stat().st_size
        trailer = struct.pack("<qq8s", offset_zip, length_zip, MAGIC_TRAILER)

        with destino_exe.open("wb") as out_f:
            with stub_exe.open("rb") as f_stub:
                shutil.copyfileobj(f_stub, out_f, length=1024 * 1024)
            with payload_zip.open("rb") as f_zip:
                shutil.copyfileobj(f_zip, out_f, length=1024 * 1024)
            out_f.write(trailer)

    tam_mb = destino_exe.stat().st_size / (1024 * 1024)
    print(f"Instalador único x64 listo: {destino_exe} ({tam_mb:.2f} MB)")
    return destino_exe


if __name__ == "__main__":
    salida = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else None
    construir_instalador_unico_x64(ruta_salida_exe=salida)
