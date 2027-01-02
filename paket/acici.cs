// Kurulum penceresi: içindeki dosyaları klasöre açar, gerisini Python'daki kuruluma bırakır (kurulum.py) ve
// onun yazdıklarını gösterir. @SURUM@ yerini paketle.py doldurur.   Deneme: Jarvis-Kurulum.exe <klasör> --sessiz
using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Reflection;
using System.Text;
using System.Windows.Forms;
using System.IO.Compression;
using System.Text.RegularExpressions;
using System.Threading;

[assembly: AssemblyTitle("Jarvis Kurulumu")]
[assembly: AssemblyProduct("Jarvis")]
[assembly: AssemblyVersion("@SURUM@.0")]

class Kurulum : Form
{
    readonly Label baslik = new Label();
    readonly TextBox yazi = new TextBox();
    readonly ProgressBar cubuk = new ProgressBar();
    readonly Button bir = new Button(), iki = new Button();
    readonly string hedef;
    readonly bool sessiz;
    readonly StringBuilder gunluk = new StringBuilder();
    Process p;
    bool soruluyor, bitti;
    int kod = 1;

    [STAThread]
    static int Main(string[] a)
    {
        Application.EnableVisualStyles();
        Kurulum k = new Kurulum(a);
        Application.Run(k);
        return k.kod;
    }

    Kurulum(string[] a)
    {
        sessiz = Array.IndexOf(a, "--sessiz") >= 0;
        hedef = Path.GetFullPath(a.Length > 0 && !a[0].StartsWith("--") ? a[0]
            : Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Jarvis")).TrimEnd('\\') + "\\";
        Font = new Font("Segoe UI", 9.75f);
        AutoScaleDimensions = new SizeF(96, 96); AutoScaleMode = AutoScaleMode.Dpi;
        Text = "Jarvis Kurulumu @SURUM@"; ClientSize = new Size(480, 330); BackColor = Color.White;
        FormBorderStyle = FormBorderStyle.FixedSingle; MaximizeBox = false; StartPosition = FormStartPosition.CenterScreen;
        baslik.Font = new Font("Segoe UI Semibold", 12f); baslik.SetBounds(16, 12, 448, 26); baslik.Text = "Jarvis kurulsun mu?";
        cubuk.SetBounds(16, 44, 448, 10); cubuk.Maximum = 100;
        yazi.SetBounds(16, 66, 448, 212); yazi.Multiline = true; yazi.ReadOnly = true; yazi.BorderStyle = BorderStyle.None;
        yazi.BackColor = Color.White; yazi.ScrollBars = ScrollBars.Vertical; yazi.TabStop = false;
        Yaz("İlk kurulumda internetten yaklaşık 4 GB iner.");
        Yaz("İstersen yapay zekâyı da (LM Studio ve model) kurar, 8 GB daha iner. Kurulu olanı yeniden indirmez.");
        Yaz("Gerekenler: mikrofon ve 7 GB boş disk, yapay zekâyla 18 GB. NVIDIA ekran kartı varsa çok daha hızlı çalışır.");
        Yaz("Klasör: " + hedef);
        bir.SetBounds(228, 288, 114, 30); bir.Text = "Kur"; bir.Click += delegate { if (soruluyor) Yanitla("1"); else Basla(); };
        iki.SetBounds(350, 288, 114, 30); iki.Text = "Vazgeç"; iki.Click += delegate { if (soruluyor) Yanitla("2"); else Close(); };
        Controls.AddRange(new Control[] { baslik, cubuk, yazi, bir, iki });
        AcceptButton = bir;
        Shown += delegate { bir.Focus(); if (sessiz) Basla(); };
        FormClosing += Kapaniyor;
    }

    void Kapaniyor(object g, FormClosingEventArgs e)
    {
        if (p == null || bitti) return;
        if (!sessiz && MessageBox.Show(this, "Kurulum durdurulsun mu? Yeniden açınca kaldığı yerden sürer.", Text, MessageBoxButtons.YesNo) != DialogResult.Yes) { e.Cancel = true; return; }
        try { p.Kill(); } catch (InvalidOperationException) { } catch (System.ComponentModel.Win32Exception) { }
    }

    void Yaz(string s) { gunluk.Append(s).Append("\r\n"); yazi.Text = gunluk.ToString(); yazi.SelectionStart = yazi.TextLength; yazi.ScrollToCaret(); }

    void Basla()
    {
        bir.Visible = false;
        gunluk.Length = 0; yazi.Text = "";
        baslik.Text = "Dosyalar açılıyor";
        Thread t = new Thread(Calis); t.IsBackground = true; t.Start();
    }

    void Arayuz(MethodInvoker is_) { try { Invoke(is_); } catch (InvalidOperationException) { } }

    void Calis()
    {
        string sorun = null;
        try
        {
            Durdur();
            Ac();
            ProcessStartInfo b = new ProcessStartInfo(hedef + "python\\python.exe", "-u -X utf8 kurulum.py" + (sessiz ? " --sessiz" : ""));
            b.WorkingDirectory = hedef; b.UseShellExecute = false; b.CreateNoWindow = true;
            b.RedirectStandardOutput = true; b.RedirectStandardInput = true; b.StandardOutputEncoding = new UTF8Encoding(false);
            p = Process.Start(b);
            for (string s; (s = p.StandardOutput.ReadLine()) != null; ) { string satir = s; Arayuz(delegate { Satir(satir); }); }
            p.WaitForExit();
            kod = p.ExitCode;
        }
        catch (IOException h) { sorun = "Dosyalar açılamadı. Jarvis açıksa simgesinden Çıkış'a basıp yeniden dene.\r\n" + h.Message; }
        catch (Exception h) { sorun = "Kurulum başlatılamadı: " + h.Message; }
        bitti = true;
        Arayuz(delegate
        {
            if (sorun != null) Yaz(sorun);
            baslik.Text = kod == 0 ? "Kurulum bitti" : "Kurulum tamamlanamadı";
            cubuk.Value = kod == 0 ? 100 : 0;
            iki.Visible = true; iki.Text = "Kapat";
            if (sessiz) { File.WriteAllText(hedef + "kurulum.log", gunluk.ToString()); Close(); }
        });
    }

    void Satir(string s)
    {
        Match m = Regex.Match(s, "^\\[\\d/\\d\\] (.+)$"), y = Regex.Match(s, "^  (.+): %(\\d+) +(.+)$");
        if (s.StartsWith("SORU|"))
        {
            string[] k = s.Split('|');
            soruluyor = true; baslik.Text = k[1];
            bir.Text = k[2]; iki.Text = k[3]; bir.Visible = iki.Visible = true;
        }
        else if (y.Success) { baslik.Text = y.Groups[1].Value + " iniyor  " + y.Groups[3].Value.Trim(); cubuk.Value = Math.Min(100, int.Parse(y.Groups[2].Value)); }
        else if (m.Success) { baslik.Text = m.Groups[1].Value; cubuk.Value = 0; Yaz(s); }
        else if (s.Trim() != "") Yaz(s.TrimEnd());
    }

    void Yanitla(string n)
    {
        soruluyor = false; bir.Visible = iki.Visible = false;
        try { p.StandardInput.WriteLine(n); p.StandardInput.Flush(); } catch (IOException) { }
    }

    /// Bu klasörden çalışan eski Jarvis'i kapatır; yoksa dosyalar değiştirilemez.
    void Durdur()
    {
        foreach (string ad in new string[] { "JarvisKulak", "python" })
            foreach (Process x in Process.GetProcessesByName(ad))
                try { if (x.MainModule.FileName.StartsWith(hedef, StringComparison.OrdinalIgnoreCase)) { x.Kill(); x.WaitForExit(5000); } }
                catch (InvalidOperationException) { } catch (System.ComponentModel.Win32Exception) { }
    }

    void Ac()
    {
        using (Stream s = Assembly.GetExecutingAssembly().GetManifestResourceStream("paket.zip"))
        using (ZipArchive z = new ZipArchive(s, ZipArchiveMode.Read))
            foreach (ZipArchiveEntry g in z.Entries)
            {
                string yol = Path.GetFullPath(hedef + g.FullName.Replace('/', '\\'));
                if (!yol.StartsWith(hedef, StringComparison.OrdinalIgnoreCase)) throw new InvalidDataException("Paket bozuk.");
                Directory.CreateDirectory(Path.GetDirectoryName(yol));
                using (Stream o = g.Open())
                using (FileStream y = new FileStream(yol, FileMode.Create, FileAccess.Write)) o.CopyTo(y);
            }
    }
}
