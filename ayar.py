"""Ayarlar ve ortak küçük yardımcılar."""
from __future__ import annotations

import json
import os
import re
import threading
from pathlib import Path

KOK = Path(__file__).resolve().parent
VERI = KOK / "veri"
DOSYA = KOK / "ayarlar.json"

VARSAYILAN = {
    "hitap": "efendim",
    "ses": "edge:tr-TR-AhmetNeural",
    "ozel_sesler": [],
    "karsilama": {"muzik_suresi_sn": 20, "muzik_yuksekligi": 0.6, "kisik_yukseklik": 0.12, "konusma_gecikmesi_sn": 1.5},
    "uyanik_saniye": 120,
    "bosaltma_saniye": 300,
    "hizmet_acik_kalsin": True,
    "onay_saniye": 20,
    "model": "google/gemma-4-12b-qat",
    "programlar": {},
    "oyunlar": ["cs2.exe", "gta5.exe", "gta5_enhanced.exe", "gta6.exe"],
    "oyun_sayilmayan": ["losslessscaling.exe", "wallpaper32.exe", "wallpaper64.exe"],
    "oyun_klasorleri": ["\\steamapps\\common\\", "\\epic games\\", "\\ea games\\", "\\rockstar games\\", "\\xboxgames\\"],
    "magaza_programlari": ["steam.exe", "steamwebhelper.exe", "eadesktop.exe", "ealauncher.exe", "epicgameslauncher.exe"],
}
_kilit = threading.Lock()


def oku() -> dict:
    """ayarlar.json + eksikler için varsayılanlar. Dosya bozuksa varsayılanla çalışır (dosyaya dokunmaz)."""
    a = json.loads(json.dumps(VARSAYILAN))
    try:
        veri = json.loads(DOSYA.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return a
    if isinstance(veri, dict):
        for k, v in veri.items():
            if isinstance(v, dict) and isinstance(a.get(k), dict):
                a[k].update(v)
            else:
                a[k] = v
    return a


def yaz(**degisen) -> bool:
    """Yalnızca verilen ayarları değiştirir. Dosya bozuksa üzerine yazmaz."""
    with _kilit:
        try:
            veri = json.loads(DOSYA.read_text(encoding="utf-8-sig")) if DOSYA.exists() else {}
            if not isinstance(veri, dict):
                return False
            veri.update(degisen)
            gecici = DOSYA.with_suffix(".yeni")
            gecici.write_text(json.dumps(veri, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(gecici, DOSYA)
            return True
        except (OSError, ValueError):
            return False


def sade(metin: str) -> str:
    """Karşılaştırma için: Türkçe küçük harf, noktalama yok, tek boşluk. Kesme işareti silinir (Chrome'u -> chromeu)."""
    m = metin.replace("İ", "i").replace("I", "ı").lower().replace("\u0307", "")
    m = re.sub(r"[’'`´]", "", m)
    return " ".join(re.sub(r"[^\w\s]|_", " ", m).split())


_ASCII = str.maketrans("çğıöşüâîû", "cgiosuaiu")


def duz(metin: str) -> str:
    """sade + Türkçe harfler düz karşılığına (yanlış duyulan ı/i farkı önemsizleşir)."""
    return sade(metin).translate(_ASCII)


def cumleler(metin: str) -> list[str]:
    """Söylenecek metni cümlelere ayırır; çok kısa cümle sonrakine eklenir."""
    l: list[str] = []
    for c in re.split(r"(?<=[.!?…])\s+(?=[A-ZÇĞİÖŞÜ\"“])", metin.strip()):
        if l and len(l[-1]) < 12:
            l[-1] += " " + c
        else:
            l.append(c)
    return l


def gunluk(metin: str) -> None:
    """veri/gunluk.txt'ye hata satırı. Söylenen sözler yazılmaz."""
    import time
    try:
        VERI.mkdir(exist_ok=True)
        yol = VERI / "gunluk.txt"
        if yol.exists() and yol.stat().st_size > 200_000:
            os.replace(yol, VERI / "gunluk-eski.txt")
        with yol.open("a", encoding="utf-8") as f:
            f.write(time.strftime("%d.%m.%Y %H:%M:%S ") + metin.replace("\n", " ")[:500] + "\n")
    except OSError:
        pass
