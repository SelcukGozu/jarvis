"""Kurulum programını (tek exe) üretir. Önce kaynak\\derle.bat çalışmış olmalı.
    .venv\\Scripts\\python paket\\paketle.py <taşınabilir python zip'i>

Zip: https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip
Çıktı: paket/cikti/Jarvis-Kurulum-<sürüm>.exe (git'e girmez). Hiçbir şey internete gönderilmez.
"""
import hashlib
import os
import re
import subprocess
import sys
import tempfile
import zipfile
from importlib.metadata import distribution
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
PYTHON_SHA = "4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3"
PROGRAM = ("jarvis.py", "ayar.py", "beyin.py", "dosya.py", "komutlar.py", "kontrol.py", "ses.py", "kurulum.py", "gereksinimler.txt",
           "ayarlar.varsayilan.json", "README.md", "JarvisKulak.exe", "muzik/OKU.txt", "sesler/tr_TR-dfki-medium.bilgi.txt")
KALDIR = '@echo off\r\nchcp 65001 >nul\r\ncd /d "%~dp0"\r\n"python\\python.exe" -X utf8 kurulum.py --kaldir\r\npause\r\n'


def dosyalar() -> dict[str, bytes]:
    out = {ad: (KOK / ad).read_bytes() for ad in PROGRAM}
    with zipfile.ZipFile(sys.argv[1]) as z:
        for u in z.infolist():
            out["python/" + u.filename] = z.read(u)
    out["python/python312._pth"] = b"python312.zip\n.\nkitaplik\npip\n..\n"
    for f in distribution("pip").files or ():
        if ".." not in f.parts and "__pycache__" not in f.parts and f.name not in ("RECORD", "direct_url.json"):
            out["python/pip/" + f.as_posix()] = Path(f.locate()).read_bytes()
    out["kaldir.bat"] = KALDIR.encode()
    return out


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    if hashlib.sha256(Path(sys.argv[1]).read_bytes()).hexdigest() != PYTHON_SHA:
        sys.exit("Python zip'i beklenen dosya değil.")
    surum = re.search(r'AssemblyVersion\("(\d+\.\d+\.\d+)', (KOK / "kaynak" / "JarvisKulak.cs").read_text("utf-8-sig"))[1]
    icerik = dosyalar()
    ev = str(Path.home()).lower()
    for ad, veri in icerik.items():
        if any(e.encode(k) in veri.lower() for e in (ev, ev.replace("\\", "/")) for k in ("utf-8", "utf-16-le")):
            sys.exit(f"Dosyanın içinde kişisel klasör yolu var: {ad}")
    cikti = KOK / "paket" / "cikti" / f"Jarvis-Kurulum-{surum}.exe"
    cikti.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as g:
        zip_yolu, cs = Path(g) / "paket.zip", Path(g) / "acici.cs"
        with zipfile.ZipFile(zip_yolu, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            for ad, veri in sorted(icerik.items()):
                z.writestr(ad, veri)
        cs.write_text((KOK / "paket" / "acici.cs").read_text("utf-8").replace("@SURUM@", surum), "utf-8")
        csc = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
        s = subprocess.run([str(csc), "-nologo", "-optimize+", "-target:winexe", "-platform:x64", "-codepage:65001", f"-out:{cikti}",
                            f"-win32icon:{KOK / 'kaynak' / 'simge.ico'}", "-r:System.Drawing.dll", "-r:System.Windows.Forms.dll",
                            "-r:System.IO.Compression.dll", f"-resource:{zip_yolu},paket.zip", str(cs)], capture_output=True)
        if s.returncode:
            sys.exit("acici.cs derlenemedi:\n" + s.stdout.decode("utf-8", "replace"))
    print(f"{cikti}\n  {len(icerik)} dosya, {cikti.stat().st_size / 1e6:.1f} MB, SHA256 {hashlib.sha256(cikti.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    main()
