// Jarvis'in küçük dinleyicisi: görev çubuğunda bekler, "Jarvis" denince sözleri asıl programa (jarvis.py) aktarır.
// Ek kurulum istemez (Windows'un kendi .NET Framework'ü). Ses diske yazılmaz, bilgisayardan çıkmaz.
// Kulak, Ayirici ve Mikrofon sınıfları sesle-ac projesinden uyarlandı.   Derleme: derle.bat
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.Media;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Win32;

[assembly: AssemblyTitle("Jarvis")]
[assembly: AssemblyProduct("Jarvis")]
[assembly: AssemblyVersion("1.0.0.0")]

static class Program
{
    [STAThread]
    static int Main(string[] a)
    {
        // --deneme <ham ses> <ses özeti dosyası> <günlük>: mikrofon yerine dosyadan dinler (sınama için)
        bool deneme = a.Length >= 4 && a[0] == "--deneme";
        bool yeni;
        using (new Mutex(true, deneme ? "Jarvis-deneme" : "Jarvis-tek-kopya", out yeni))
        {
            if (!yeni) return 0;
            Application.EnableVisualStyles();
            Application.Run(new Uygulama(a.Length > 0 && (a[0] == "--acilis" || (deneme && a.Length > 4 && a[4] == "giris")), deneme ? a : null));
        }
        return 0;
    }
}

// ---------------------------------------------------------------- ses modeli ("kulak")
// openWakeWord'ün iki küçük modeli (mel çevirici + Google ses modeli) burada elle hesaplanır;
// ağırlıklar exe'nin içine gömülü model.bin'den okunur.
static unsafe class Kulak
{
    public const int HIZ = 16000, OZ = 96;
    const int NFFT = 512, ATLA = 160, MEL = 32, PENCERE = 76, ADIM = 2, BOSLUK = 6400;

    class Kat { public bool havuz, etkin; public int co, ci, kh, kw; public float[] w, b; }

    static double[] pen, melW;
    static Kat[] katlar;
    static double[] fftCos, fftSin;
    static int[] fftSira;
    static float[] gurultu;

    public static void Yukle()
    {
        if (katlar != null) return;
        using (Stream s = Assembly.GetExecutingAssembly().GetManifestResourceStream("model.bin"))
        using (BinaryReader r = new BinaryReader(s))
        {
            if (r.ReadInt32() != 0x53414331) throw new InvalidDataException("model bozuk");
            pen = Oku(r, NFFT, true);
            melW = Oku(r, 257 * MEL, true);
            Kat[] k = new Kat[r.ReadInt32()];
            for (int i = 0; i < k.Length; i++)
            {
                Kat x = new Kat();
                if (r.ReadInt32() == 1)
                {
                    x.havuz = true; x.kh = r.ReadInt32(); x.kw = r.ReadInt32(); r.ReadInt32(); r.ReadInt32();
                }
                else
                {
                    x.co = r.ReadInt32(); x.ci = r.ReadInt32(); x.kh = r.ReadInt32(); x.kw = r.ReadInt32();
                    r.ReadInt32();
                    bool sapma = r.ReadInt32() == 1; x.etkin = r.ReadInt32() == 1;
                    x.w = OkuF(r, x.co * x.ci * x.kh * x.kw);
                    if (sapma) x.b = OkuF(r, x.co);
                }
                k[i] = x;
            }
            // FFT tabloları
            fftCos = new double[NFFT / 2]; fftSin = new double[NFFT / 2]; fftSira = new int[NFFT];
            for (int i = 0; i < NFFT / 2; i++) { fftCos[i] = Math.Cos(2 * Math.PI * i / NFFT); fftSin[i] = Math.Sin(2 * Math.PI * i / NFFT); }
            for (int i = 0; i < NFFT; i++) { int t = 0; for (int b = 0; b < 9; b++) if ((i & (1 << b)) != 0) t |= 1 << (8 - b); fftSira[i] = t; }
            // Sözün iki yanına konan hafif hışırtı (her seferinde aynı)
            gurultu = new float[BOSLUK];
            uint x0 = 12345;
            for (int i = 0; i < BOSLUK; i++)
            {
                double u = 0;
                for (int j = 0; j < 4; j++) { x0 = unchecked(x0 * 1664525u + 1013904223u); u += x0 / 4294967296.0; }
                gurultu[i] = (float)((u - 2.0) * Math.Sqrt(3.0) * 15.0);
            }
            katlar = k;
        }
    }

    static double[] Oku(BinaryReader r, int n, bool cift) { float[] f = OkuF(r, n); double[] d = new double[n]; for (int i = 0; i < n; i++) d[i] = f[i]; return d; }
    static float[] OkuF(BinaryReader r, int n) { float[] f = new float[n]; byte[] b = r.ReadBytes(n * 4); Buffer.BlockCopy(b, 0, f, 0, n * 4); return f; }

    /// Sözün sayısal özeti: satır başına OZ sayı, her satır birim uzunlukta. Söz boşsa null.
    public static float[] Ozet(float[] s)
    {
        Yukle();
        int n = s.Length;
        if (n < 480) return null;
        // Sözün başını sonunu bul: 30 ms'lik güç ortalaması, tepenin %8'i üstü
        double[] on = new double[n + 1];
        for (int i = 0; i < n; i++) { float p = s[i] * s[i]; on[i + 1] = on[i] + p; }
        double[] guc = new double[n];
        double enb = 0;
        for (int i = 0; i < n; i++)
        {
            int a = Math.Max(0, i - 240), b = Math.Min(n - 1, i + 239);
            double g = Math.Sqrt((on[b + 1] - on[a]) / 480.0);
            guc[i] = g; if (g > enb) enb = g;
        }
        if (enb <= 0) return null;
        int ilk = -1, son = -1;
        for (int i = 0; i < n; i++) if (guc[i] > 0.08 * enb) { if (ilk < 0) ilk = i; son = i; }
        int a0 = Math.Max(0, ilk - 800), m = Math.Min(n, son + 800) - a0;
        float tepe = 0;
        for (int i = 0; i < m; i++) { float v = Math.Abs(s[a0 + i]); if (v > tepe) tepe = v; }
        if (tepe <= 0) return null;
        float[] x = new float[m + 2 * BOSLUK];
        for (int i = 0; i < BOSLUK; i++) x[i] = x[BOSLUK + m + i] = gurultu[i];
        for (int i = 0; i < m; i++) x[BOSLUK + i] = s[a0 + i] / tepe * 0.7f * 32767f;

        int F;
        float[] mel = Mel(x, out F);
        int adet = (F - PENCERE) / ADIM + 1;
        if (adet < 1) return null;
        float[] oz = new float[adet * OZ];
        // Ağ zamanda 8'er kare atlar; 2'şer karelik adım için 4 kaydırmayla çalıştırılır (4 çekirdek, kısa süre)
        Parallel.For(0, 8 / ADIM, k =>
        {
            int kay = k * ADIM;
            if (F - kay < PENCERE) return;
            int adetK;
            float[] c = Ileri(mel, kay, F - kay, out adetK);
            for (int i = 0; i < adetK; i++)
            {
                int hedef = (8 * i + kay) / ADIM;
                if (hedef >= adet) break;
                double t = 0;
                for (int j = 0; j < OZ; j++) t += (double)c[i * OZ + j] * c[i * OZ + j];
                float bol = (float)Math.Sqrt(t);
                if (bol <= 0) bol = 1;
                for (int j = 0; j < OZ; j++) oz[hedef * OZ + j] = c[i * OZ + j] / bol;
            }
        });
        return oz;
    }

    static float[] Mel(float[] x, out int F)
    {
        F = (x.Length - NFFT) / ATLA + 1;
        float[] mel = new float[F * MEL];
        double[] re = new double[NFFT], im = new double[NFFT], g = new double[257];
        double enb = double.NegativeInfinity;
        for (int t = 0; t < F; t++)
        {
            for (int i = 0; i < NFFT; i++) { re[fftSira[i]] = x[t * ATLA + i] * pen[i]; im[fftSira[i]] = 0; }
            for (int boy = 2; boy <= NFFT; boy <<= 1)
            {
                int yari = boy >> 1, ad = NFFT / boy;
                for (int i = 0; i < NFFT; i += boy)
                    for (int j = 0; j < yari; j++)
                    {
                        double c = fftCos[j * ad], sn = -fftSin[j * ad];
                        int p = i + j, q = p + yari;
                        double tr = re[q] * c - im[q] * sn, ti = re[q] * sn + im[q] * c;
                        re[q] = re[p] - tr; im[q] = im[p] - ti; re[p] += tr; im[p] += ti;
                    }
            }
            for (int k = 0; k < 257; k++) g[k] = re[k] * re[k] + im[k] * im[k];
            for (int j = 0; j < MEL; j++)
            {
                double v = 0;
                for (int k = 0; k < 257; k++) v += g[k] * melW[k * MEL + j];
                v = 10.0 * Math.Log10(Math.Max(v, 1e-10));
                if (v > enb) enb = v;
                mel[t * MEL + j] = (float)v;
            }
        }
        float taban = (float)(enb - 80.0);
        for (int i = 0; i < mel.Length; i++) mel[i] = Math.Max(mel[i], taban) / 10f + 2f;
        return mel;
    }

    // Etkinlikler [H][W+2][C] düzeninde tutulur; W'nun iki yanındaki sıfır sütunları dolgu görevi görür.
    static float[] Ileri(float[] mel, int t0, int T, out int adet)
    {
        int H = T, W = MEL, C = 1;
        float[] a = new float[H * (W + 2)];
        for (int h = 0; h < H; h++) Buffer.BlockCopy(mel, (t0 + h) * MEL * 4, a, (h * (W + 2) + 1) * 4, MEL * 4);
        foreach (Kat k in katlar)
        {
            float[] o;
            if (k.havuz)
            {
                int Ho = H / k.kh, Wo = W / k.kw;
                o = new float[Ho * (Wo + 2) * C];
                fixed (float* pa = a, po = o)
                    for (int h = 0; h < Ho; h++)
                        for (int w = 0; w < Wo; w++)
                        {
                            float* c = po + (h * (Wo + 2) + w + 1) * C;
                            for (int i = 0; i < k.kh; i++)
                                for (int j = 0; j < k.kw; j++)
                                {
                                    float* g = pa + ((h * k.kh + i) * (W + 2) + w * k.kw + j + 1) * C;
                                    if (i == 0 && j == 0) for (int q = 0; q < C; q++) c[q] = g[q];
                                    else for (int q = 0; q < C; q++) if (g[q] > c[q]) c[q] = g[q];
                                }
                        }
                H = Ho; W = Wo;
            }
            else
            {
                int Ho = H - (k.kh - 1), satir = (W + 2) * C, uz = k.kw * C, kay = k.kw == 1 ? C : 0, co = k.co, kh = k.kh;
                o = new float[Ho * (W + 2) * co];
                fixed (float* pa = a, po = o, pw = k.w, pb = k.b)
                    for (int h = 0; h < Ho; h++)
                        for (int w = 0; w < W; w++)
                        {
                            float* g = pa + h * satir + w * C + kay;
                            float* c = po + (h * (W + 2) + w + 1) * co;
                            float* ag = pw;
                            for (int q = 0; q < co; q++)
                            {
                                float t = pb != null ? pb[q] : 0f;
                                for (int i = 0; i < kh; i++) { t += Carp(g + i * satir, ag, uz); ag += uz; }
                                if (k.etkin && t < 0) { t *= 0.2f; if (t < -0.4f) t = -0.4f; }
                                c[q] = t;
                            }
                        }
                H = Ho; C = co;
            }
            a = o;
        }
        adet = H;
        float[] sonuc = new float[H * OZ];
        for (int h = 0; h < H; h++) Buffer.BlockCopy(a, (h * (W + 2) + 1) * OZ * 4, sonuc, h * OZ * 4, OZ * 4);
        return sonuc;
    }

    static float Carp(float* a, float* b, int n)
    {
        float t0 = 0, t1 = 0, t2 = 0, t3 = 0;
        int i = 0;
        for (; i <= n - 8; i += 8)
        {
            t0 += a[i] * b[i] + a[i + 4] * b[i + 4];
            t1 += a[i + 1] * b[i + 1] + a[i + 5] * b[i + 5];
            t2 += a[i + 2] * b[i + 2] + a[i + 6] * b[i + 6];
            t3 += a[i + 3] * b[i + 3] + a[i + 7] * b[i + 7];
        }
        for (; i < n; i++) t0 += a[i] * b[i];
        return t0 + t1 + t2 + t3;
    }

    /// İki özetin benzemezliği; söyleyiş hızı farkını hoş görür. 0 = aynı.
    public static float Uzaklik(float[] a, float[] b)
    {
        int na = a.Length / OZ, nb = b.Length / OZ;
        double[] ust = new double[nb + 1], yeni = new double[nb + 1];
        for (int j = 1; j <= nb; j++) ust[j] = 1e9;
        for (int i = 0; i < na; i++)
        {
            yeni[0] = 1e9;
            for (int j = 0; j < nb; j++)
            {
                float t = 0;
                for (int q = 0; q < OZ; q++) t += a[i * OZ + q] * b[j * OZ + q];
                yeni[j + 1] = (1.0 - t) + Math.Min(Math.Min(ust[j], ust[j + 1]), yeni[j]);
            }
            double[] g = ust; ust = yeni; yeni = g;
        }
        return (float)(ust[nb] / (na + nb));
    }

    public const int ORNEK_SAYISI = 5;

    /// Örneklerden tanıma sınırını çıkarır; örnekler birbirine benzemiyorsa false.
    public static bool Ogren(List<float[]> o, out float sinir)
    {
        float[] yakin = new float[o.Count];
        for (int i = 0; i < o.Count; i++)
        {
            float e = float.MaxValue;
            for (int j = 0; j < o.Count; j++) if (j != i) e = Math.Min(e, Uzaklik(o[i], o[j]));
            yakin[i] = e;
        }
        Array.Sort(yakin);
        sinir = Math.Min(0.05f, Math.Max(0.015f, 2f * yakin[yakin.Length / 2]));
        return yakin[yakin.Length - 2] <= 0.05f; // tek bozuk örnek hoş görülür
    }
}
// ---------------------------------------------------------------- söz ayırıcı
/// Ses akışından sözleri ayırır. Kısa kip: "Jarvis" gibi sözler, uzunu atar. Uzun kip: komut cümleleri, en çok 15 saniye.
class Ayirici
{
    public const int KARE = 480; // 30 ms
    readonly int enCok, bitis;
    readonly bool kes;
    double taban = 100.0, duzey, tepe;
    readonly short[] son = new short[10 * KARE];
    int sonAdet;
    readonly short[] parca;
    int kareler, sessiz, sesli;
    bool uzun;

    public Ayirici(bool komut)
    {
        enCok = komut ? 500 : 100; bitis = komut ? 20 : 17; kes = komut;
        parca = new short[enCok * KARE];
    }

    public bool Konusuluyor { get { return kareler > 0; } }

    /// Bir kare (KARE örnek) verir; söz bittiyse onu döndürür, yoksa null.
    public float[] Ver(short[] k, int bas)
    {
        double t = 0;
        for (int i = 0; i < KARE; i++) { double v = k[bas + i]; t += v * v; }
        double guc = Math.Sqrt(t / KARE);
        bool sesVar = guc > Math.Max(taban * 3, 100);
        bool atladi = !kes && sesVar && kareler > 17 && guc > 4 * duzey; // üstüne daha yüksek sesle konuşuldu
        duzey = 0.9 * duzey + 0.1 * guc;
        if (sonAdet == 10) Array.Copy(son, KARE, son, 0, 9 * KARE); else sonAdet++;
        Array.Copy(k, bas, son, (sonAdet - 1) * KARE, KARE);
        if (kareler == 0 || atladi)
        {
            if (sesVar)
            {
                int al = atladi ? Math.Min(4, sonAdet) : sonAdet;
                Array.Copy(son, (sonAdet - al) * KARE, parca, 0, al * KARE);
                kareler = al; sessiz = 0; sesli = 1; uzun = false; tepe = guc;
            }
            else taban = 0.97 * taban + 0.03 * guc;
            return null;
        }
        if (guc > tepe) tepe = guc;
        sesVar = sesVar && guc > (kes ? 0.05 : 0.12) * tepe;
        sessiz = sesVar ? 0 : sessiz + 1;
        if (sesVar) sesli++;
        if (kareler < enCok) { Array.Copy(k, bas, parca, kareler * KARE, KARE); kareler++; }
        else { uzun = true; taban = 0.99 * taban + 0.01 * guc; }
        if (sessiz < bitis) return null;
        int n = (kareler - (uzun ? 0 : bitis - 6)) * KARE;
        bool uygun = !uzun && sesli >= 5 && n > 0; // 15 saniyeyi aşan kesintisiz ses komut değildir
        kareler = 0;
        if (!uygun) return null;
        float[] s = new float[n];
        for (int i = 0; i < n; i++) s[i] = parca[i] / 32768f;
        return s;
    }
}

// ---------------------------------------------------------------- mikrofon (winmm)
class Mikrofon : NativeWindow
{
    [StructLayout(LayoutKind.Sequential)]
    struct WAVEFORMATEX { public ushort tag, kanal; public uint hiz, baytHiz; public ushort blok, bit, ek; }
    [StructLayout(LayoutKind.Sequential)]
    struct WAVEHDR { public IntPtr veri; public uint boy, kaydedilen; public IntPtr kullanici; public uint bayrak, dongu; public IntPtr sonraki, ayrilmis; }
    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    struct WAVEINCAPS { public ushort mid, pid; public uint surum; [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 32)] public string ad; public uint bicimler; public ushort kanal, ayrilmis; }

    [DllImport("winmm.dll")] static extern uint waveInGetNumDevs();
    [DllImport("winmm.dll", CharSet = CharSet.Unicode)] static extern int waveInGetDevCaps(UIntPtr id, out WAVEINCAPS c, int boy);
    [DllImport("winmm.dll")] static extern int waveInOpen(out IntPtr h, uint id, ref WAVEFORMATEX f, IntPtr geri, IntPtr veri, uint bayrak);
    [DllImport("winmm.dll")] static extern int waveInPrepareHeader(IntPtr h, IntPtr hdr, int boy);
    [DllImport("winmm.dll")] static extern int waveInUnprepareHeader(IntPtr h, IntPtr hdr, int boy);
    [DllImport("winmm.dll")] static extern int waveInAddBuffer(IntPtr h, IntPtr hdr, int boy);
    [DllImport("winmm.dll")] static extern int waveInStart(IntPtr h);
    [DllImport("winmm.dll")] static extern int waveInReset(IntPtr h);
    [DllImport("winmm.dll")] static extern int waveInClose(IntPtr h);

    const int TAMPON = 4, ORNEK = 1600; // 4 x 100 ms
    static readonly int HDR = Marshal.SizeOf(typeof(WAVEHDR));
    readonly IntPtr bellek; // başlıklar + veri; program boyunca yaşar, geç gelen iletiler geçersiz belleğe dokunmaz
    IntPtr h;
    int kusak;
    readonly short[] gelen = new short[ORNEK];
    public Action<short[], int> Veri;

    public Mikrofon()
    {
        CreateHandle(new CreateParams());
        bellek = Marshal.AllocHGlobal(TAMPON * (HDR + ORNEK * 2));
    }

    public bool Acik { get { return h != IntPtr.Zero; } }

    public static List<string> Cihazlar()
    {
        List<string> l = new List<string>();
        uint n = waveInGetNumDevs();
        for (uint i = 0; i < n; i++)
        {
            WAVEINCAPS c;
            l.Add(waveInGetDevCaps((UIntPtr)i, out c, Marshal.SizeOf(typeof(WAVEINCAPS))) == 0 ? c.ad : "?");
        }
        return l;
    }

    /// ad null ise Windows varsayılanı. Açılan cihazın adını (varsayılansa "") döndürür; açılamazsa null.
    public string Ac(string ad)
    {
        Kapat();
        uint id = 0xFFFFFFFF;
        string acilan = "";
        if (ad != null) { int i = Cihazlar().IndexOf(ad); if (i >= 0) { id = (uint)i; acilan = ad; } }
        WAVEFORMATEX f = new WAVEFORMATEX();
        f.tag = 1; f.kanal = 1; f.hiz = Kulak.HIZ; f.bit = 16; f.blok = 2; f.baytHiz = Kulak.HIZ * 2;
        const uint PENCERE = 0x10000, ESLE = 4;
        IntPtr y;
        if (waveInOpen(out y, id, ref f, Handle, IntPtr.Zero, PENCERE) != 0 &&
            (id == 0xFFFFFFFF || waveInOpen(out y, id, ref f, Handle, IntPtr.Zero, PENCERE | ESLE) != 0))
            return null;
        h = y; kusak++;
        for (int i = 0; i < TAMPON; i++)
        {
            IntPtr p = bellek + i * (HDR + ORNEK * 2);
            WAVEHDR w = new WAVEHDR();
            w.veri = p + HDR; w.boy = ORNEK * 2; w.kullanici = (IntPtr)kusak;
            Marshal.StructureToPtr(w, p, false);
            waveInPrepareHeader(h, p, HDR);
            waveInAddBuffer(h, p, HDR);
        }
        if (waveInStart(h) != 0) { Kapat(); return null; }
        return acilan;
    }

    public void Kapat()
    {
        if (h == IntPtr.Zero) return;
        IntPtr e = h;
        h = IntPtr.Zero; kusak++;
        waveInReset(e);
        for (int i = 0; i < TAMPON; i++) waveInUnprepareHeader(e, bellek + i * (HDR + ORNEK * 2), HDR);
        waveInClose(e);
    }

    protected override void WndProc(ref Message m)
    {
        const int MM_WIM_DATA = 0x3C0;
        if (m.Msg == MM_WIM_DATA)
        {
            if (h == IntPtr.Zero || m.WParam != h) return;
            WAVEHDR w = (WAVEHDR)Marshal.PtrToStructure(m.LParam, typeof(WAVEHDR));
            if ((int)w.kullanici != kusak) return; // kapatılmış eski oturumdan kalma
            int n = Math.Min((int)w.kaydedilen / 2, ORNEK);
            if (n > 0) { Marshal.Copy(w.veri, gelen, 0, n); if (Veri != null) Veri(gelen, n); }
            if (h != IntPtr.Zero && (int)w.kullanici == kusak) waveInAddBuffer(h, m.LParam, HDR);
            return;
        }
        base.WndProc(ref m);
    }
}

// ---------------------------------------------------------------- bilgisayardan çıkan ses (WASAPI, yalnızca ayar açıksa)
class PcSesi
{
    [ComImport, Guid("BCDE0395-E52F-467C-8E3D-C4579291692E")] class Sayici { }
    [ComImport, Guid("A95664D2-9614-4F35-A746-DE8DB63617E6"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface ISayici
    {
        int EnumAudioEndpoints(int yon, int durum, out IntPtr l);
        [PreserveSig] int GetDefaultAudioEndpoint(int yon, int rol, out ICihaz c);
    }
    [ComImport, Guid("D666063F-1587-4E43-81F1-B948E807363F"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface ICihaz
    {
        [PreserveSig] int Activate(ref Guid iid, int ctx, IntPtr p, [MarshalAs(UnmanagedType.IUnknown)] out object o);
        int OpenPropertyStore(int e, out IntPtr p);
        [PreserveSig] int GetId([MarshalAs(UnmanagedType.LPWStr)] out string id);
    }
    [ComImport, Guid("1CB9AD4C-DBFA-4C32-B178-C2F568A703B2"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IIstemci
    {
        [PreserveSig] int Initialize(int paylasim, uint bayrak, long sure, long donem, ref BICIM f, IntPtr oturum);
        [PreserveSig] int GetBufferSize(out uint n);
        [PreserveSig] int GetStreamLatency(out long n);
        [PreserveSig] int GetCurrentPadding(out uint n);
        [PreserveSig] int IsFormatSupported(int p, IntPtr f, out IntPtr y);
        [PreserveSig] int GetMixFormat(out IntPtr f);
        [PreserveSig] int GetDevicePeriod(out long a, out long b);
        [PreserveSig] int Start();
        [PreserveSig] int Stop();
        [PreserveSig] int Reset();
        [PreserveSig] int SetEventHandle(IntPtr h);
        [PreserveSig] int GetService(ref Guid iid, [MarshalAs(UnmanagedType.IUnknown)] out object o);
    }
    [ComImport, Guid("C8ADBD64-E71E-48A0-A4DE-185C395CD317"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IYakala
    {
        [PreserveSig] int GetBuffer(out IntPtr veri, out uint n, out uint bayrak, out ulong a, out ulong b);
        [PreserveSig] int ReleaseBuffer(uint n);
        [PreserveSig] int GetNextPacketSize(out uint n);
    }
    [StructLayout(LayoutKind.Sequential, Pack = 2)]
    struct BICIM { public ushort tag, kanal; public uint hiz, baytHiz; public ushort blok, bit, ek; }

    readonly Action<short[], int> veri;
    volatile bool acik;
    public PcSesi(Action<short[], int> v) { veri = v; }

    public void Ayarla(bool a)
    {
        if (a == acik) return;
        acik = a;
        if (a) { Thread t = new Thread(Dongu); t.IsBackground = true; t.SetApartmentState(ApartmentState.MTA); t.Start(); }
    }

    void Dongu()
    {
        while (acik) { try { Dinle(); } catch { } for (int i = 0; i < 20 && acik; i++) Thread.Sleep(100); }
    }

    static string Kimlik(ISayici s) { ICihaz c; string id; if (s.GetDefaultAudioEndpoint(0, 0, out c) != 0) return null; c.GetId(out id); return id; }

    void Dinle()
    {
        ISayici s = (ISayici)new Sayici();
        ICihaz c; object o;
        if (s.GetDefaultAudioEndpoint(0, 0, out c) != 0) return;
        string id; c.GetId(out id);
        Guid g = typeof(IIstemci).GUID;
        if (c.Activate(ref g, 23, IntPtr.Zero, out o) != 0) return;
        IIstemci i = (IIstemci)o;
        BICIM f = new BICIM();
        f.tag = 1; f.kanal = 1; f.hiz = Kulak.HIZ; f.bit = 16; f.blok = 2; f.baytHiz = Kulak.HIZ * 2;
        // geri dinleme + 16 kHz tek kanala kendiliğinden çevirme
        if (i.Initialize(0, 0x00020000u | 0x80000000u | 0x08000000u, 5000000, 0, ref f, IntPtr.Zero) != 0) return;
        g = typeof(IYakala).GUID;
        if (i.GetService(ref g, out o) != 0) return;
        IYakala y = (IYakala)o;
        if (i.Start() != 0) return;
        try
        {
            short[] b = new short[16000], sifir = new short[800];
            DateTime denet = DateTime.UtcNow, sonVeri = DateTime.UtcNow;
            while (acik)
            {
                Thread.Sleep(50);
                uint n;
                if (y.GetNextPacketSize(out n) != 0) return;
                bool geldi = false;
                while (n > 0)
                {
                    IntPtr p; uint ad, bayrak; ulong x, z;
                    if (y.GetBuffer(out p, out ad, out bayrak, out x, out z) != 0) return;
                    int al = Math.Min((int)ad, b.Length);
                    if ((bayrak & 2) != 0) Array.Clear(b, 0, al); else Marshal.Copy(p, b, 0, al);
                    y.ReleaseBuffer(ad);
                    if (al > 0) { veri(b, al); geldi = true; }
                    if (y.GetNextPacketSize(out n) != 0) return;
                }
                DateTime simdi = DateTime.UtcNow;
                if (geldi) sonVeri = simdi;
                else if ((simdi - sonVeri).TotalMilliseconds > 200) veri(sifir, 800); // hiçbir şey çalmıyorken paket gelmez: söz bitebilsin
                if ((simdi - denet).TotalSeconds > 3) { denet = simdi; if (Kimlik(s) != id) return; } // çıkış cihazı değişti
            }
        }
        finally { i.Stop(); Marshal.ReleaseComObject(y); Marshal.ReleaseComObject(i); }
    }
}

// ---------------------------------------------------------------- asıl program (jarvis.py) ile bağlantı
class Asil
{
    class Hat { public Process p; public readonly Queue<byte[]> q = new Queue<byte[]>(); public bool bitti; }
    Hat hat;
    readonly string klasor;
    readonly Action<string> satir;
    readonly Action<int> kapandi; // çıkış kodu; 0 değilse beklenmedik biçimde kapandı
    public Asil(string k, Action<string> s, Action<int> b) { klasor = k; satir = s; kapandi = b; }

    public bool Acik { get { lock (this) return hat != null; } }

    /// Program kapalıysa açar ve iletiyi sıraya koyar; açılırken söylenenler kaybolmaz.
    public void Gonder(char tur, byte[] veri)
    {
        byte[] b = new byte[5 + veri.Length];
        b[0] = (byte)tur; BitConverter.GetBytes(veri.Length).CopyTo(b, 1); veri.CopyTo(b, 5);
        Hat h;
        lock (this) { if (hat == null) hat = Baslat(); h = hat; }
        lock (h.q) { h.q.Enqueue(b); Monitor.Pulse(h.q); }
    }
    public void Gonder(string s) { Gonder('S', Encoding.UTF8.GetBytes(s)); }

    Hat Baslat()
    {
        string py = Path.Combine(klasor, @"python\python.exe"); // kurulum paketi; yoksa geliştirme ortamı
        if (!File.Exists(py)) py = Path.Combine(klasor, @".venv\Scripts\python.exe");
        ProcessStartInfo b = new ProcessStartInfo(py, "\"" + Path.Combine(klasor, "jarvis.py") + "\"");
        b.WorkingDirectory = klasor; b.UseShellExecute = false; b.CreateNoWindow = true;
        b.RedirectStandardInput = b.RedirectStandardOutput = true; b.StandardOutputEncoding = Encoding.UTF8;
        Hat h = new Hat();
        h.p = Process.Start(b);
        Thread y = new Thread(delegate() { Yaz(h); }), o = new Thread(delegate() { Oku(h); });
        y.IsBackground = o.IsBackground = true; y.Start(); o.Start();
        return h;
    }

    void Yaz(Hat h)
    {
        try
        {
            Stream s = h.p.StandardInput.BaseStream;
            while (true)
            {
                byte[] b;
                lock (h.q) { while (h.q.Count == 0 && !h.bitti) Monitor.Wait(h.q); if (h.q.Count == 0) return; b = h.q.Dequeue(); }
                s.Write(b, 0, b.Length); s.Flush();
            }
        }
        catch { }
    }

    void Oku(Hat h)
    {
        try
        {
            string l;
            while ((l = h.p.StandardOutput.ReadLine()) != null)
            {
                bool eski;
                lock (this) { if (l == "KAPANIYOR" && hat == h) hat = null; eski = hat != null && hat != h; } // bundan sonraki söz yeni program açar
                if (!eski) satir(l);
            }
        }
        catch { }
        bool yenisiVar; int kod = 0;
        lock (this) { if (hat == h) hat = null; yenisiVar = hat != null; }
        lock (h.q) { h.bitti = true; Monitor.Pulse(h.q); }
        try { h.p.StandardInput.Close(); } catch { }
        try { if (h.p.WaitForExit(5000)) kod = h.p.ExitCode; } catch { }
        h.p.Dispose();
        if (!yenisiVar) kapandi(kod);
    }

    /// Girdi hattını kapatır; asıl program modeli boşaltıp kendi kapanır.
    public void Kapat()
    {
        Hat h; lock (this) h = hat;
        if (h == null) return;
        try { h.p.StandardInput.Close(); h.p.WaitForExit(4000); } catch { }
    }
}

// ---------------------------------------------------------------- görev çubuğu uygulaması
class Uygulama : ApplicationContext
{
    [DllImport("kernel32.dll")] static extern bool SetProcessWorkingSetSize(IntPtr h, IntPtr en_az, IntPtr en_cok);
    [DllImport("user32.dll")] static extern bool DestroyIcon(IntPtr h);

    static readonly string KLASOR = Path.GetDirectoryName(Application.ExecutablePath);
    static readonly string AYAR = Path.Combine(KLASOR, "dinleyici.txt");
    static string SES = Path.Combine(KLASOR, "sesim.bin"); // ses kaydı değil, "Jarvis" deyişinin sayısal özeti
    const string ACILIS_ANAHTAR = @"Software\Microsoft\Windows\CurrentVersion\Run";
    const int SES_IMZA = 0x53455331;

    class Soz { public float[] ses; public bool pc, komut, giris; } // komut: söz, uyanıkken başladı

    readonly NotifyIcon tepsi = new NotifyIcon();
    readonly MenuItem bilgi, dinle, mikMenu, sesMenu, ogret, pcMenu, acilis;
    readonly Icon gri, mavi, yesil, kirmizi;
    readonly Control arayuz = new Control();
    readonly Mikrofon mik = new Mikrofon();
    readonly PcSesi pc;
    readonly Asil asil;
    readonly System.Windows.Forms.Timer bekci = new System.Windows.Forms.Timer(), ogretSaati = new System.Windows.Forms.Timer();
    readonly Queue<Soz> isler = new Queue<Soz>();
    readonly SoundPlayer bip = new SoundPlayer(BipSesi());
    readonly string deneme, denemeGunluk;

    /// Bir ses kaynağının (mikrofon ya da bilgisayar) ayırma durumu
    class Kaynak { public readonly short[] artik = new short[Ayirici.KARE]; public int adet; public bool uyanik, giris; public Ayirici kisa = new Ayirici(false), uzun = new Ayirici(true); public void Sifirla() { adet = 0; uyanik = false; kisa = new Ayirici(false); uzun = new Ayirici(true); } }
    Kaynak kMik = new Kaynak(), kPc = new Kaynak();

    string mikAd, acikCihaz;
    bool hazir, mikHata, kirli;
    DateTime sonVeri = DateTime.UtcNow, sonIs = DateTime.UtcNow;
    long uyanikSon, susSon, girisSon; // UTC tick; Interlocked ile
    volatile bool sus, muzik; // muzik: Jarvis'in kendi müziği çalıyor; "Jarvis" demeden de durdurulabilsin
    volatile List<float[]> ornek, toplanan;
    float sinir;

    public Uygulama(bool karsila, string[] dene)
    {
        IntPtr zorla = arayuz.Handle; // BeginInvoke için pencere tutamacı
        if (dene != null) { deneme = dene[1]; SES = dene[2]; denemeGunluk = dene[3]; }
        gri = Simge(Color.FromArgb(0x88, 0x88, 0x88)); mavi = Simge(Color.FromArgb(0x1E, 0x88, 0xC8));
        yesil = Simge(Color.FromArgb(0x2E, 0xA0, 0x5A)); kirmizi = Simge(Color.FromArgb(0xC0, 0x39, 0x2B));
        bool pcAcik = false;
        try
        {
            foreach (string s in File.ReadAllLines(AYAR))
            {
                if (s.StartsWith("mikrofon=") && s.Length > 9) mikAd = s.Substring(9);
                if (s == "bilgisayarsesi=1") pcAcik = true;
            }
        }
        catch { }

        asil = new Asil(KLASOR, delegate(string s) { Ui(delegate { Satir(s); }); }, delegate(int c) { Ui(delegate { AsilKapandi(c); }); });
        pc = new PcSesi(delegate(short[] v, int n) { Oku(kPc, v, n, true); });

        bilgi = new MenuItem("Hazırlanıyor…"); bilgi.Enabled = false;
        dinle = new MenuItem("Dinle"); dinle.Checked = true;
        dinle.Click += delegate { dinle.Checked = !dinle.Checked; if (!dinle.Checked) Uyut(); if (hazir) Baslat(); };
        mikMenu = new MenuItem("Mikrofon"); mikMenu.MenuItems.Add("-"); mikMenu.Popup += delegate { MikDoldur(); };
        sesMenu = new MenuItem("Jarvis'in sesi"); sesMenu.MenuItems.Add("-"); sesMenu.Popup += delegate { SesDoldur(); };
        ogret = new MenuItem("Sesimi öğret"); ogret.Enabled = false; ogret.Click += delegate { OgretmeyeBasla(); };
        pcMenu = new MenuItem("Bilgisayar sesini de dinle"); pcMenu.Checked = pcAcik; pcMenu.Click += delegate { PcAyarla(!pcMenu.Checked); };
        acilis = new MenuItem("Bilgisayar açılınca başlat"); acilis.Click += delegate { AcilisAyarla(!acilis.Checked); };
        MenuItem uyandir = new MenuItem("Şimdi dinle (“Jarvis” demeden)"); uyandir.Click += delegate { Uyandir(); };
        MenuItem kars = new MenuItem("Karşılamayı şimdi başlat"); kars.Click += delegate { Gonder("KARSILA"); };
        MenuItem muzik = new MenuItem("Müzik klasörünü aç"); muzik.Click += delegate { KlasorAc("muzik"); };
        MenuItem ayarlar = new MenuItem("Ayarları aç"); ayarlar.Click += delegate { try { Process.Start("notepad.exe", "\"" + Path.Combine(KLASOR, "ayarlar.json") + "\""); } catch { } };
        MenuItem hakkinda = new MenuItem("Hakkında");
        hakkinda.Click += delegate
        {
            MessageBox.Show("Jarvis " + Application.ProductVersion + "\n\n“Jarvis” deyince uyanır ve sesli komutları yapar. Mikrofon sesi bilgisayardan çıkmaz ve kaydedilmez.\n\n" +
                "Uyanma modeli openWakeWord projesindendir (github.com/dscripka/openWakeWord), dönüştürülmüştür. Lisansı CC BY-NC-SA 4.0: ticari kullanım yasak, kaynak belirtilmeli.", "Jarvis");
        };
        MenuItem cikis = new MenuItem("Çıkış"); cikis.Click += delegate { ExitThread(); };
        MenuItem sustur = new MenuItem("Müziği durdur"); sustur.Click += delegate { Sustur(); };
        tepsi.MouseClick += delegate(object g, MouseEventArgs e) { if (e.Button == MouseButtons.Left) Sustur(); };
        ContextMenu menu = new ContextMenu(new MenuItem[] { bilgi, new MenuItem("-"), sustur, dinle, uyandir, kars, new MenuItem("-"), ogret, sesMenu, mikMenu, pcMenu,
            new MenuItem("-"), muzik, ayarlar, acilis, new MenuItem("-"), hakkinda, cikis });
        menu.Popup += delegate { acilis.Checked = AcilisAcik(); };
        tepsi.ContextMenu = menu;
        tepsi.Icon = gri; tepsi.Text = "Jarvis: hazırlanıyor"; tepsi.Visible = deneme == null;

        Application.ThreadException += delegate(object g, ThreadExceptionEventArgs e) { bilgi.Text = "Sorun: " + e.Exception.Message; Gunluk("SORUN " + e.Exception.Message); };
        mik.Veri = delegate(short[] v, int n) { sonVeri = DateTime.UtcNow; Oku(kMik, v, n, false); };
        bekci.Interval = 1000; bekci.Tick += delegate { Bekci(); }; bekci.Start();
        ogretSaati.Interval = 60000;
        ogretSaati.Tick += delegate { ogretSaati.Stop(); if (toplanan != null) { toplanan = null; Ogretim("Öğretme yarım kaldı, eski ayar sürüyor. İstersen yeniden başlat."); } };

        // Açılışta "Uyan bakalım, baba eve geldi" sözü beklenir ("Jarvis" demeden); başka söz işlenmez
        if (karsila) { Interlocked.Exchange(ref girisSon, DateTime.UtcNow.AddMinutes(10).Ticks); Gonder("BEKLE"); }
        Thread isci = new Thread(Isci); isci.IsBackground = true; isci.Priority = ThreadPriority.BelowNormal; isci.Start();
    }

    protected override void ExitThreadCore()
    {
        pc.Ayarla(false); mik.Kapat(); tepsi.Visible = false; asil.Kapat();
        base.ExitThreadCore();
    }

    static Icon Simge(Color renk)
    {
        using (Bitmap b = new Bitmap(32, 32))
        {
            using (Graphics g = Graphics.FromImage(b))
            using (Pen dis = new Pen(renk, 4))
            using (SolidBrush ic = new SolidBrush(renk))
            {
                g.SmoothingMode = SmoothingMode.AntiAlias;
                g.DrawEllipse(dis, 3, 3, 26, 26); g.FillEllipse(ic, 10, 10, 12, 12);
            }
            IntPtr h = b.GetHicon();
            Icon i = (Icon)Icon.FromHandle(h).Clone();
            DestroyIcon(h);
            return i;
        }
    }

    /// Uyandığını belli eden iki notalı kısa ses (0,16 sn)
    static Stream BipSesi()
    {
        const int HZ = 22050; int n = HZ * 16 / 100;
        MemoryStream m = new MemoryStream(); BinaryWriter w = new BinaryWriter(m);
        w.Write(Encoding.ASCII.GetBytes("RIFF")); w.Write(36 + n * 2); w.Write(Encoding.ASCII.GetBytes("WAVEfmt "));
        w.Write(16); w.Write((short)1); w.Write((short)1); w.Write(HZ); w.Write(HZ * 2); w.Write((short)2); w.Write((short)16);
        w.Write(Encoding.ASCII.GetBytes("data")); w.Write(n * 2);
        for (int i = 0; i < n; i++)
        {
            double z = Math.Min(1, Math.Min(i, n - i) / (HZ * 0.02)), f = i < n / 2 ? 880 : 1320;
            w.Write((short)(Math.Sin(2 * Math.PI * f * i / HZ) * 5000 * z));
        }
        m.Position = 0; return m;
    }

    void Ui(MethodInvoker m) { try { arayuz.BeginInvoke(m); } catch { } }
    void Bildir(string metin) { Gunluk("BILDIRIM " + metin); if (deneme == null) tepsi.ShowBalloonTip(4000, "Jarvis", metin, ToolTipIcon.None); }
    void Ogretim(string metin) { bilgi.Text = metin; Bildir(metin); }
    void Durum(Icon simge, string metin) { tepsi.Icon = simge; tepsi.Text = metin; }
    void Gunluk(string s) { if (denemeGunluk != null) lock (this) File.AppendAllText(denemeGunluk, DateTime.Now.ToString("HH:mm:ss.fff ") + s + "\r\n"); }
    static void KlasorAc(string ad) { try { string k = Path.Combine(KLASOR, ad); Directory.CreateDirectory(k); Process.Start("explorer.exe", "\"" + k + "\""); } catch { } }

    // ---- uyanık kalma süresi ve asıl program
    bool GirisBekliyor { get { return DateTime.UtcNow.Ticks < Interlocked.Read(ref girisSon); } }
    bool Uyanik { get { return DateTime.UtcNow.Ticks < Interlocked.Read(ref uyanikSon); } }

    static int Sure()
    {
        try { Match m = Regex.Match(File.ReadAllText(Path.Combine(KLASOR, "ayarlar.json")), "\"uyanik_saniye\"\\s*:\\s*(\\d{1,5})"); if (m.Success) return Math.Max(5, int.Parse(m.Groups[1].Value)); }
        catch { }
        return 120;
    }

    void SureUzat() { Interlocked.Exchange(ref uyanikSon, DateTime.UtcNow.AddSeconds(Sure()).Ticks); }
    void Uyut() { Interlocked.Exchange(ref uyanikSon, 0); DurumYaz(); }

    void Gonder(string s)
    {
        try { asil.Gonder(s); }
        catch (Exception e) { bilgi.Text = "Sorun: " + e.Message; Durum(kirmizi, "Jarvis: çalışmıyor"); Bildir("Asıl program açılamadı: " + e.Message); }
    }

    void Sustur() { if (asil.Acik) Gonder("SUSTUR"); }

    void Uyandir()
    {
        Gunluk("UYANDI");
        Interlocked.Exchange(ref susSon, DateTime.UtcNow.AddMilliseconds(200).Ticks); // kendi bipini dinlemesin
        if (deneme == null) try { bip.Play(); } catch { }
        kMik.Sifirla(); // "Jarvis" sözünün kalanı komuta karışmasın
        SureUzat(); Gonder("UYANDI"); DurumYaz();
    }

    /// Asıl programdan gelen satır
    void Satir(string s)
    {
        Gunluk("< " + s);
        if (s == "SUS 1") sus = true;
        else if (s == "SUS 0") { sus = false; Interlocked.Exchange(ref susSon, DateTime.UtcNow.AddMilliseconds(250).Ticks); }
        else if (s == "KOMUT") { SureUzat(); DurumYaz(); }
        else if (s == "UYU") Uyut();
        else if (s == "MUZIK 1" || s == "MUZIK 0") { muzik = s == "MUZIK 1"; DurumYaz(); }
        else if (s == "KARSILANDI") { Interlocked.Exchange(ref girisSon, 0); DurumYaz(); }
        else if (s == "PCSES 1" || s == "PCSES 0") PcAyarla(s == "PCSES 1");
    }

    void AsilKapandi(int kod)
    {
        Gunluk("ASIL KAPANDI " + kod); sus = muzik = false; Uyut(); kirli = true; sonIs = DateTime.UtcNow;
        if (kod != 0) { bilgi.Text = "Sorun: asıl program beklenmedik biçimde kapandı"; Bildir("Bir sorun çıktı ve komut yapılamadı. “Jarvis” deyip yeniden dene."); }
    }

    void DurumYaz()
    {
        if (!hazir) return;
        if (!dinle.Checked) Durum(gri, "Jarvis: duraklatıldı");
        else if (!mik.Acik && deneme == null) Durum(kirmizi, "Jarvis: mikrofon açılamadı");
        else if (Uyanik) Durum(yesil, "Jarvis: dinliyorum, komut ver");
        else if (muzik) Durum(mavi, "Jarvis: susturmak için tıkla ya da “dur” de");
        else if (GirisBekliyor) Durum(mavi, "Jarvis: “Uyan bakalım” demeni bekliyor");
        else Durum(mavi, ornek == null ? "Jarvis: önce sesini öğret" : "Jarvis: “Jarvis” demeni bekliyor");
    }

    // ---- ses tanıma (arka plan)
    void Isci()
    {
        try
        {
            Kulak.Yukle();
            ornek = SesYukle();
            if (ornek != null) { float s; Kulak.Ogren(ornek, out s); sinir = s; }
            float[] isinma = new float[Kulak.HIZ / 2];
            for (int i = 0; i < isinma.Length; i++) isinma[i] = ((i * 7919) % 200 - 100) / 1000f;
            Kulak.Ozet(isinma);
        }
        catch (Exception e) { string m = e.Message; Ui(delegate { bilgi.Text = "Sorun: " + m; Durum(kirmizi, "Jarvis: çalışmıyor"); Bildir("Ses tanıma çalışmadı: " + m); }); return; }
        Ui(Hazir);
        while (true)
        {
            Soz soz;
            lock (isler) { while (isler.Count == 0) Monitor.Wait(isler); soz = isler.Dequeue(); }
            try { Isle(soz); }
            catch (Exception e) { string m = e.Message; Ui(delegate { bilgi.Text = "Son duyulan: anlaşılamadı (" + m + ")"; }); }
            finally { soz = null; GC.Collect(); }
        }
    }

    void Isle(Soz soz)
    {
        List<float[]> t = toplanan, o = ornek;
        bool uyanik = soz.komut;
        if (t == null && o == null && !uyanik) return;
        if (t != null && soz.pc) return;
        float[] oz = soz.ses.Length <= 3 * Kulak.HIZ ? Kulak.Ozet(soz.ses) : null;
        sonIs = DateTime.UtcNow; kirli = true;
        if (t != null)
        {
            if (oz == null) return;
            t.Add(oz);
            if (t.Count < Kulak.ORNEK_SAYISI) { string m = t.Count + "/" + Kulak.ORNEK_SAYISI + " alındı, tekrar “Jarvis” de."; Ui(delegate { Ogretim(m); }); return; }
            toplanan = null;
            float s;
            if (!Kulak.Ogren(t, out s)) { Ui(delegate { ogretSaati.Stop(); Ogretim("Sözler birbirine benzemedi. Sessiz bir anda yeniden dene."); }); return; }
            SesKaydet(t);
            sinir = s; ornek = t;
            Ui(delegate { ogretSaati.Stop(); Ogretim("Sesini öğrendim. Artık “Jarvis” diyebilirsin."); DurumYaz(); });
            return;
        }
        float fark = float.MaxValue;
        if (oz != null && o != null) foreach (float[] x in o) fark = Math.Min(fark, Kulak.Uzaklik(oz, x));
        bool jarvis = fark <= sinir;
        string yazi = "Son duyulan: " + (jarvis ? "Jarvis" : uyanik && !soz.giris ? "komut" : "başka bir söz") + (fark < 9 ? " (" + fark.ToString("0.000") + ", sınır " + sinir.ToString("0.000") + ")" : "");
        Ui(delegate { bilgi.Text = yazi; }); Gunluk(yazi + (soz.pc ? " [pc]" : ""));
        if (jarvis) { Ui(Uyandir); return; }
        if (!uyanik) return;
        byte[] b = new byte[soz.ses.Length * 2];
        for (int i = 0; i < soz.ses.Length; i++) { short v = (short)(soz.ses[i] * 32767f); b[2 * i] = (byte)v; b[2 * i + 1] = (byte)(v >> 8); }
        asil.Gonder(soz.giris ? 'K' : soz.pc ? 'P' : 'M', b);
    }

    static List<float[]> SesYukle()
    {
        try
        {
            using (BinaryReader r = new BinaryReader(File.OpenRead(SES)))
            {
                if (r.ReadInt32() != SES_IMZA || r.ReadInt32() != Kulak.ORNEK_SAYISI) return null;
                List<float[]> l = new List<float[]>();
                for (int i = 0; i < Kulak.ORNEK_SAYISI; i++)
                {
                    int k = r.ReadInt32();
                    if (k < 1 || k > 1000) return null;
                    byte[] b = r.ReadBytes(k * Kulak.OZ * 4);
                    if (b.Length != k * Kulak.OZ * 4) return null;
                    float[] f = new float[k * Kulak.OZ]; Buffer.BlockCopy(b, 0, f, 0, b.Length); l.Add(f);
                }
                return l;
            }
        }
        catch { return null; } // dosya yok ya da bozuk: öğretilmemiş say
    }

    static void SesKaydet(List<float[]> l)
    {
        using (BinaryWriter w = new BinaryWriter(File.Create(SES)))
        {
            w.Write(SES_IMZA); w.Write(l.Count);
            foreach (float[] f in l) { w.Write(f.Length / Kulak.OZ); byte[] b = new byte[f.Length * 4]; Buffer.BlockCopy(f, 0, b, 0, b.Length); w.Write(b); }
        }
    }

    // ---- gelen ses (mikrofon: arayüz iş parçacığı, bilgisayar sesi: kendi iş parçacığı)
    void Oku(Kaynak k, short[] v, int n, bool pcden)
    {
        if (sus || DateTime.UtcNow.Ticks < Interlocked.Read(ref susSon)) { k.Sifirla(); return; } // Jarvis konuşurken kendini dinlemez
        int i = 0;
        while (i < n)
        {
            int al = Math.Min(Ayirici.KARE - k.adet, n - i);
            Array.Copy(v, i, k.artik, k.adet, al);
            k.adet += al; i += al;
            if (k.adet < Ayirici.KARE) break;
            k.adet = 0;
            if (!k.uzun.Konusuluyor) { k.uyanik = Uyanik || (!pcden && (GirisBekliyor || muzik)); k.giris = !Uyanik; } // süre dolarken başlanmış söz yarım kalmaz ama süreyi uzatmaz
            bool komut = k.uyanik && toplanan == null;
            float[] kisa = k.kisa.Ver(k.artik, 0), uzun = k.uzun.Ver(k.artik, 0);
            float[] s = komut ? uzun : kisa;
            if (s == null) continue;
            Soz z = new Soz(); z.ses = s; z.pc = pcden; z.komut = komut; z.giris = komut && k.giris;
            lock (isler) { if (isler.Count < 3) { isler.Enqueue(z); Monitor.Pulse(isler); } }
        }
    }

    void Baslat()
    {
        mik.Kapat();
        pc.Ayarla(dinle.Checked && pcMenu.Checked && deneme == null);
        if (!dinle.Checked || deneme != null) { DurumYaz(); return; }
        kMik.Sifirla(); sonVeri = DateTime.UtcNow;
        acikCihaz = mik.Ac(mikAd);
        if (acikCihaz == null)
        {
            if (!mikHata) { mikHata = true; Bildir("Mikrofon açılamadı. Takılı mı? Sağ tıklayıp başka mikrofon da seçebilirsin."); }
        }
        else mikHata = false;
        DurumYaz();
    }

    void Hazir()
    {
        hazir = true; ogret.Enabled = true; kirli = true;
        bilgi.Text = ornek == null ? "Sağ tık > Sesimi öğret" : "“Jarvis” demeni bekliyor";
        Baslat();
        if (deneme != null) { if (ornek == null) OgretmeyeBasla(); Thread t = new Thread(DenemeAkisi); t.IsBackground = true; t.Start(); }
        else if (ornek == null) Bildir("Seni tanıyabilmem için simgeye sağ tıklayıp “Sesimi öğret”i seç.");
    }

    void DenemeAkisi()
    {
        byte[] b = File.ReadAllBytes(deneme);
        short[] v = new short[1600];
        Stopwatch s = Stopwatch.StartNew();
        for (int i = 0; i + 3200 <= b.Length; i += 3200)
        {
            Buffer.BlockCopy(b, i, v, 0, 3200);
            Oku(kMik, v, 1600, false);
            long bekle = (i / 3200 + 1) * 100 - s.ElapsedMilliseconds;
            if (bekle > 0) Thread.Sleep((int)bekle);
        }
        Gunluk("AKIS BITTI"); Ui(ExitThread);
    }

    /// Mikrofon çıkarılınca ya da uykudan dönünce dinlemeyi yeniden kurar; boştayken belleği bırakır.
    void Bekci()
    {
        DurumYaz();
        if (kirli && !Uyanik && (DateTime.UtcNow - sonIs).TotalSeconds > 5)
        {
            kirli = false; GC.Collect();
            using (Process p = Process.GetCurrentProcess()) SetProcessWorkingSetSize(p.Handle, (IntPtr)(-1), (IntPtr)(-1));
        }
        if (!hazir || !dinle.Checked || deneme != null) return;
        bool geriGeldi = mikAd != null && acikCihaz != mikAd && Mikrofon.Cihazlar().Contains(mikAd);
        if (geriGeldi || ((DateTime.UtcNow - sonVeri).TotalSeconds > 5)) Baslat();
    }

    // ---- menüler
    void AyarYaz()
    {
        if (deneme != null) return;
        try { File.WriteAllText(AYAR, "mikrofon=" + (mikAd ?? "") + "\r\nbilgisayarsesi=" + (pcMenu.Checked ? "1" : "0") + "\r\n", new UTF8Encoding(false)); } catch { }
    }

    void PcAyarla(bool a) { pcMenu.Checked = a; AyarYaz(); pc.Ayarla(a && dinle.Checked && deneme == null); }

    void MikDoldur()
    {
        mikMenu.MenuItems.Clear();
        List<string> adlar = new List<string>(); adlar.Add(null);
        foreach (string s in Mikrofon.Cihazlar()) if (!adlar.Contains(s)) adlar.Add(s);
        foreach (string ad in adlar)
        {
            string a = ad;
            MenuItem m = new MenuItem(a ?? "Windows varsayılanı");
            m.RadioCheck = true; m.Checked = mikAd == a;
            m.Click += delegate { mikAd = a; AyarYaz(); if (hazir) Baslat(); };
            mikMenu.MenuItems.Add(m);
        }
    }

    void SesDoldur()
    {
        sesMenu.MenuItems.Clear();
        string secili = "";
        try { secili = Regex.Match(File.ReadAllText(Path.Combine(KLASOR, "ayarlar.json")), "\"ses\"\\s*:\\s*\"([^\"]*)\"").Groups[1].Value; } catch { }
        try
        {
            foreach (string l in File.ReadAllLines(Path.Combine(KLASOR, @"veri\sesler.txt")))
            {
                string[] p = l.Split('\t');
                if (p.Length != 2) continue;
                string k = p[0];
                MenuItem m = new MenuItem(p[1]); m.RadioCheck = true; m.Checked = k == secili;
                m.Click += delegate { Gonder("SES " + k); };
                sesMenu.MenuItems.Add(m);
            }
        }
        catch { }
        if (sesMenu.MenuItems.Count > 0) sesMenu.MenuItems.Add("-");
        MenuItem ekle = new MenuItem("Ses dosyaları klasörünü aç"); ekle.Click += delegate { KlasorAc("sesler"); };
        MenuItem yenile = new MenuItem("Listeyi yenile"); yenile.Click += delegate { Gonder("SESLER"); };
        sesMenu.MenuItems.Add(ekle); sesMenu.MenuItems.Add(yenile);
    }

    void OgretmeyeBasla()
    {
        if (!dinle.Checked) { dinle.Checked = true; Baslat(); }
        Uyut();
        toplanan = new List<float[]>();
        ogretSaati.Stop(); ogretSaati.Start();
        Ogretim("Kısa aralıklarla " + Kulak.ORNEK_SAYISI + " kez “Jarvis” de.");
    }

    // ---- bilgisayar açılınca başlat
    static string AcilisKomutu { get { return "\"" + Application.ExecutablePath + "\" --acilis"; } }

    static bool AcilisAcik()
    {
        try { using (RegistryKey k = Registry.CurrentUser.OpenSubKey(ACILIS_ANAHTAR)) return k != null && string.Equals(k.GetValue("Jarvis") as string, AcilisKomutu, StringComparison.OrdinalIgnoreCase); }
        catch { return false; }
    }

    void AcilisAyarla(bool acik)
    {
        try { using (RegistryKey k = Registry.CurrentUser.CreateSubKey(ACILIS_ANAHTAR)) { if (acik) k.SetValue("Jarvis", AcilisKomutu); else k.DeleteValue("Jarvis", false); } }
        catch { }
        if (AcilisAcik() != acik) Bildir("Açılış ayarı değiştirilemedi.");
    }
}
