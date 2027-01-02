"""Kurulum paketinin ikinci adımı: `paket/acici.cs` dosyaları açar, buradaki yazıları penceresinde gösterir.

Kitaplıkları ve modelleri resmî adreslerinden indirir, dener, kısayol ve açılış kaydını yapar. Yeniden çalıştırılabilir:
inmiş dosya yeniden inmez, yarım kalan kaldığı yerden sürer.   Kaldırma: kurulum.py --kaldir
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

KOK = Path(__file__).resolve().parent
KITAPLIK = KOK / "python" / "kitaplik"
LMS = Path.home() / ".lmstudio" / "bin" / "lms.exe"
HF = "https://huggingface.co/"
KUCUK = HF + "Systran/faster-whisper-small/resolve/536b0662742c02347bc0e980a01041f333bce120/"
GUCLU = HF + "dropbox-dash/faster-whisper-large-v3-turbo/resolve/0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf/"
PIPER = HF + "rhasspy/piper-voices/resolve/8d2c956a41f53fda9e69322732b123196795ab29/tr/tr_TR/dfki/medium/"
PENCERESIZ = getattr(subprocess, "CREATE_NO_WINDOW", 0)
ACILIS = r"Software\Microsoft\Windows\CurrentVersion\Run"


@dataclass(frozen=True)
class Dosya:
    yol: str
    adres: str
    boy: int
    sha: str


DOSYALAR = (
    Dosya("modeller/whisper-small/config.json", KUCUK, 2370, "b55496ac7940a7ae47d2c01eab40edfd8701feec1229d9cce3b40014383fb828"),
    Dosya("modeller/whisper-small/tokenizer.json", KUCUK, 2203239, "fb7b63191e9bb045082c79fd742a3106a12c99513ab30df4a0d47fa6cb6fd0ab"),
    Dosya("modeller/whisper-small/vocabulary.txt", KUCUK, 459861, "34ce3fe1c5041027b3f8d42912270993f986dbc4bb34cf27f951e34a1e453913"),
    Dosya("modeller/whisper-small/model.bin", KUCUK, 483546902, "3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671"),
    Dosya("modeller/whisper-turbo/config.json", GUCLU, 2263, "b0253ea6c0d3bea6b1e19e91a02acfd3b53f4467362efcb5a3e6b16c9b3a9b7e"),
    Dosya("modeller/whisper-turbo/preprocessor_config.json", GUCLU, 340, "7ccc62c6f2765af1f3b46c00c9b5894426835a05021c8b9c01eecb6dfb542711"),
    Dosya("modeller/whisper-turbo/tokenizer.json", GUCLU, 2710337, "297b13372ac43916285644fb9687add3cc62ee2a1adb60da3dc25cc94c1871fd"),
    Dosya("modeller/whisper-turbo/vocabulary.json", GUCLU, 1068114, "c69260f2ab26d659b7c398f9a2b2b48ed0df16c3b47d7326782fd9cba71690c1"),
    Dosya("modeller/whisper-turbo/model.bin", GUCLU, 1617884929, "e76620f83d5f5b69efd3d87e3dc180c1bd21df9fbebacfd4335e5e1efcc018da"),
    Dosya("sesler/tr_TR-dfki-medium.onnx.json", PIPER, 6240, "78a1d043af1f005527a76cccdde27bd628264db66069f179631288cfc7c92094"),
    Dosya("sesler/tr_TR-dfki-medium.onnx", PIPER, 63221984, "2a1eeca0c95bbd0b941544c78f2e70403c12498f6f19a6b61c3f95aa2fed8e25"),
)


STUDYO = Dosya("indirilen/LM-Studio-0.4.32-3-x64.exe", "https://installers.lmstudio.ai/win32/x64/0.4.32-3/", 674773008,
               "5c6a1f4f3e0eb59f00665c698f6d981c7048a304c0c2940a93c2d8dbbcdfc05a")


class Olmadi(RuntimeError):
    """Kullanıcıya gösterilecek açıklama."""


def sor(soru: str, bir: str, iki: str, sessiz: bool) -> bool:
    if sessiz:
        return False
    print(f"SORU|{soru}|{bir}|{iki}", flush=True)  # kurulum penceresi iki düğme gösterir
    return sys.stdin.readline().strip() == "1"


def indir(d: Dosya) -> None:
    hedef, ad = KOK / d.yol, Path(d.yol).parent.name + "/" + Path(d.yol).name
    if hedef.is_file() and hedef.stat().st_size == d.boy:
        return
    hedef.parent.mkdir(parents=True, exist_ok=True)
    yarim = hedef.with_name(hedef.name + ".part")
    for deneme in range(6):
        try:
            _cek(d, yarim, ad)
            break
        except (OSError, urllib.error.URLError) as e:
            if deneme == 5:
                raise Olmadi(f"{ad} indirilemedi ({type(e).__name__}). İnternete bakıp kurulumu yeniden aç; kaldığı yerden sürer.") from e
            print("  Bağlantı koptu, yeniden deneniyor...")
            time.sleep(3)
    with yarim.open("rb") as f:
        tamam = yarim.stat().st_size == d.boy and hashlib.file_digest(f, "sha256").hexdigest() == d.sha
    if not tamam:
        yarim.unlink()
        raise Olmadi(f"{ad} bozuk indi ve silindi. Kurulumu yeniden aç.")
    yarim.replace(hedef)
    print(f"  {ad}: indi")


def _cek(d: Dosya, yarim: Path, ad: str) -> None:
    var = yarim.stat().st_size if yarim.exists() else 0
    if var >= d.boy:
        return
    istek = urllib.request.Request(d.adres + Path(d.yol).name, headers={"User-Agent": "Jarvis-Kurulum", **({"Range": f"bytes={var}-"} if var else {})})
    with urllib.request.urlopen(istek, timeout=30) as y:
        if y.status != 206:
            var = 0  # sunucu baştan yolluyor
        son = 0.0
        with yarim.open("ab" if var else "wb") as f:
            while parca := y.read(1 << 20):
                f.write(parca)
                var += len(parca)
                if d.boy > 20e6 and time.monotonic() - son > 0.5:
                    son = time.monotonic()
                    print(f"  {ad}: %{100 * var // d.boy}  ({var / 1e9:.2f} / {d.boy / 1e9:.2f} GB)", flush=True)
    if var < d.boy:
        raise OSError("bağlantı erken kapandı")


def nvidia_var() -> bool:
    try:
        return subprocess.run(["nvidia-smi", "-L"], capture_output=True, timeout=20, creationflags=PENCERESIZ).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def bilgisayara_bak(kart: bool) -> None:
    print("  NVIDIA ekran kartı var, komutlar hızlı anlaşılacak." if kart else
          "  NVIDIA ekran kartı yok: Jarvis çalışır ama sözü anlaması birkaç saniye sürer.")
    eksik = sum(d.boy for d in DOSYALAR if not (KOK / d.yol).exists()) + (0 if KITAPLIK.exists() else 3.5e9 if kart else 1e9)
    if shutil.disk_usage(KOK).free < eksik + 1e9:
        raise Olmadi(f"Diskte yer yetmiyor: {eksik / 1e9 + 1:.0f} GB boş yer gerekiyor.")
    if not (Path(os.environ["SystemRoot"]) / "System32" / "msvcp140.dll").exists():
        raise Olmadi("Microsoft Visual C++ paketi eksik. https://aka.ms/vs/17/release/vc_redist.x64.exe adresinden kurup kurulumu yeniden aç.")


def kitapliklar(kart: bool) -> None:
    l = [s for s in (KOK / "gereksinimler.txt").read_text("utf-8").split() if kart or not s.startswith("nvidia-")]
    isaret, ozet = KITAPLIK / "kurulu.txt", hashlib.sha256("\n".join(l).encode()).hexdigest()
    if isaret.exists() and isaret.read_text() == ozet:
        print("  Kitaplıklar: hazır")
        return
    shutil.rmtree(KITAPLIK, ignore_errors=True)
    p = subprocess.Popen([sys.executable, "-X", "utf8", "-m", "pip", "install", "--target", str(KITAPLIK), "--only-binary", ":all:", "--no-deps",
                          "--disable-pip-version-check", "--no-warn-script-location", "--progress-bar", "off", *l],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", creationflags=PENCERESIZ)
    son: list[str] = []
    for s in p.stdout:
        son = [*son[-5:], s.strip()]
        if s.strip().startswith("Downloading ") and "MB" in s:
            print("  iniyor: " + s.strip()[12:].rsplit("/", 1)[-1], flush=True)
    if p.wait():
        raise Olmadi("Kitaplıklar kurulamadı. İnternete bakıp kurulumu yeniden aç.\n  " + "\n  ".join(son))
    isaret.write_text(ozet)
    print("  Kitaplıklar: kuruldu")


def dene() -> None:
    """Kurulan kitaplıklarla ayrı bir süreçte: bütün modüller açılır, yazıya çevirme modeli yüklenir, bir ses üretilir."""
    kod = ("import jarvis, beyin, kontrol, ses, numpy, edge_tts, uiautomation, pycaw.pycaw\n"
           "import winrt.windows.media.control, winrt.windows.media.speechsynthesis\n"
           "y = jarvis.Yazici(); y.cevir(numpy.zeros(16000, 'float32')); print('kart' if 'kart' in y._m else 'islemci')\n"
           "d, h = ses.uret('piper:tr_TR-dfki-medium.onnx', 'Merhaba.'); assert len(d) > 1000\n")
    s = subprocess.run([sys.executable, "-X", "utf8", "-c", kod], cwd=KOK, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=300, creationflags=PENCERESIZ)
    if not s.stdout.strip():
        raise Olmadi("Program denemede çalışmadı:\n  " + s.stderr.strip()[-600:])
    if s.returncode and "Error" in s.stderr:
        raise Olmadi("Ses denemesi olmadı:\n  " + s.stderr.strip()[-600:])
    print("  Söz tanıma " + ("ekran kartında" if "kart" in s.stdout else "işlemcide") + " çalışıyor.")


def _lms(*a: str, sure: int = 60, ilerleme: str = "") -> str:
    """Çıktı boruya değil dosyaya: lms'in açtığı arka plan hizmeti boruyu elinde tutup bizi bekletebiliyor."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as g:
        yol = Path(g) / "cikti.txt"
        with yol.open("wb") as f:
            p = subprocess.Popen([str(LMS), *a], stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT, creationflags=PENCERESIZ)
        bitis, son = time.monotonic() + sure, ""
        while p.poll() is None:
            if time.monotonic() > bitis:
                p.kill()
                raise subprocess.TimeoutExpired("lms", sure)
            time.sleep(0.5)
            if ilerleme and (l := re.findall(r"(\d{1,3})(?:[.,]\d+)?\s?%", yol.read_text("utf-8", "replace")[-4000:])) and l[-1] != son:
                son = l[-1]
                print(f"  {ilerleme}: %{son}  (7 GB)", flush=True)
        return yol.read_text("utf-8", "replace")


def _modeller() -> list[str] | None:
    """LM Studio'da kurulu modellerin adları; LM Studio yanıt vermiyorsa None (o zaman "model yok" sayılmaz)."""
    cikti = _lms("ls", "--json")
    try:
        return [str(m.get("modelKey", "")).lower() for m in json.loads(cikti[cikti.index("["):])]
    except (ValueError, AttributeError, TypeError):
        return None


def _studyo_yolu() -> Path | None:
    for d in ("LOCALAPPDATA", "ProgramFiles"):
        y = Path(os.environ.get(d, "C:/")) / ("Programs" if d == "LOCALAPPDATA" else "") / "LM Studio" / "LM Studio.exe"
        if y.exists():
            return y
    return None


def studyoyu_kur() -> None:
    """Resmî kurulum dosyası (özeti denetlenir) sessizce kurulur, sonra komut aracını hazırlaması için bir kez açılır."""
    if _studyo_yolu() is None:
        indir(STUDYO)
        print("  LM Studio kuruluyor...", flush=True)
        subprocess.run([str(KOK / STUDYO.yol), "/S"], timeout=900)
        if _studyo_yolu() is None:
            raise Olmadi("LM Studio kurulamadı")
        shutil.rmtree((KOK / STUDYO.yol).parent, ignore_errors=True)
    print("  LM Studio ilk kez açılıyor; penceresi açılırsa açık bırak...", flush=True)
    subprocess.Popen([str(_studyo_yolu())], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    bitis = time.monotonic() + 180
    while not LMS.exists():
        if time.monotonic() > bitis:
            raise Olmadi("LM Studio hazırlanamadı")
        time.sleep(2)


def yapay_zeka(sessiz: bool) -> None:
    model = json.loads((KOK / "ayarlar.json").read_text("utf-8-sig")).get("model", "google/gemma-4-12b-qat")
    try:
        var = _modeller() if LMS.exists() else []
        if var is None:
            raise Olmadi("LM Studio yanıt vermedi")
        print("  LM Studio: " + ("kurulu" if LMS.exists() or _studyo_yolu() else "kurulu değil"))
        if model.lower() in var:
            print("  Yapay zekâ modeli: zaten kurulu, yeniden indirilmeyecek")
            return
        print("  Yapay zekâ modeli: kurulu değil\n  Serbest soru sormak için gerekir, 16 GB bellekli ekran kartı önerilir. Basit komutlar onsuz da çalışır.")
        if not sor("Yapay zekâ da kurulsun mu? (LM Studio ve model, yaklaşık 8 GB)", "Kur", "Şimdi değil", sessiz):
            print("  Atlandı. Sonra istersen bu kurulumu yeniden aç.")
            return
        if shutil.disk_usage(Path.home()).free < 11e9:
            raise Olmadi("Diskte yer yetmiyor, 11 GB boş yer gerekiyor")
        if not LMS.exists():
            studyoyu_kur()
        for _ in range(12):  # yeni açılan LM Studio'nun hazır olması sürebilir
            if (var := _modeller()) is not None:
                break
            time.sleep(5)
        if var is None:
            raise Olmadi("LM Studio yanıt vermedi")
        if model.lower() not in var:
            print("  Model iniyor (7 GB), uzun sürebilir...", flush=True)
            _lms("get", model, "--yes", sure=6 * 3600, ilerleme="Yapay zekâ modeli")
            if model.lower() not in (_modeller() or []):
                raise Olmadi("Model inemedi")
        print("  Yapay zekâ modeli: kuruldu")
    except (Olmadi, OSError, subprocess.SubprocessError) as e:  # yapay zekâ olmasa da Jarvis basit komutlarla kurulmuş olur
        print(f"  Yapay zekâ kurulamadı: {e if isinstance(e, Olmadi) else type(e).__name__}.\n"
              f"  Basit komutlar yine çalışır. Bu kurulumu yeniden açabilir ya da modeli LM Studio'dan indirebilirsin: {model}")


def _kisayol() -> Path:
    return Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs/Jarvis.lnk"


def windowsa_ekle() -> None:
    import winreg
    exe = KOK / "JarvisKulak.exe"
    ps = "$k=(New-Object -ComObject WScript.Shell).CreateShortcut($env:J_KISAYOL);$k.TargetPath=$env:J_EXE;$k.WorkingDirectory=$env:J_KOK;$k.Save()"
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], creationflags=PENCERESIZ, timeout=60,
                   env={**os.environ, "J_KISAYOL": str(_kisayol()), "J_EXE": str(exe), "J_KOK": str(KOK)})
    if sor("Bilgisayar açılınca Jarvis başlasın mı?", "Başlasın", "Hayır", False):
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, ACILIS) as k:
            winreg.SetValueEx(k, "Jarvis", 0, winreg.REG_SZ, f'"{exe}" --acilis')
        print("  Açılışta başlayacak. “Uyan bakalım, baba eve geldi” deyince karşılar.")
    subprocess.Popen([str(exe)], cwd=KOK)


def kaldir() -> None:
    import winreg
    subprocess.run(["taskkill", "/im", "JarvisKulak.exe"], capture_output=True)
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, ACILIS, 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as k:
            if str(KOK).lower() in str(winreg.QueryValueEx(k, "Jarvis")[0]).lower():  # başka klasördeki Jarvis'in kaydına dokunma
                winreg.DeleteValue(k, "Jarvis")
    except OSError:
        pass
    _kisayol().unlink(missing_ok=True)
    print(f"Jarvis açılıştan ve Başlat menüsünden kaldırıldı. Bu klasörü silebilirsin:\n{KOK}")


def main() -> int:
    for akis in (sys.stdout, sys.stderr):
        akis.reconfigure(encoding="utf-8", errors="replace")
    if "--kaldir" in sys.argv:
        kaldir()
        return 0
    sessiz = "--sessiz" in sys.argv  # deneme: Windows kaydına ve kısayola dokunmaz, programı açmaz
    try:
        print("[1/5] Bilgisayara bakılıyor", flush=True)
        kart = nvidia_var()
        bilgisayara_bak(kart)
        if not (KOK / "ayarlar.json").exists():
            shutil.copy(KOK / "ayarlar.varsayilan.json", KOK / "ayarlar.json")
        print("[2/5] Kitaplıklar hazırlanıyor", flush=True)
        kitapliklar(kart)
        print("[3/5] Söz tanıma ve ses dosyaları hazırlanıyor", flush=True)
        for d in DOSYALAR:
            indir(d)
        print("[4/5] Deneniyor", flush=True)
        dene()
        print("[5/5] Yapay zekâ ve Windows", flush=True)
        yapay_zeka(sessiz)
        if not sessiz:
            windowsa_ekle()
        print("\n  Jarvis hazır. Görev çubuğundaki simgesine sağ tıkla, “Sesimi öğret”i seç ve 5 kez “Jarvis” de.\n"
              "  Karşılama müziği için simge menüsünden “Müzik klasörünü aç”ı seçip bir şarkı koy.")
        return 0
    except Olmadi as e:
        print(f"\nKurulum tamamlanamadı: {e}")
    except (OSError, subprocess.SubprocessError) as e:
        print(f"\nKurulum tamamlanamadı: {type(e).__name__}: {e}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
