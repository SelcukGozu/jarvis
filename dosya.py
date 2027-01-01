"""Klasör arama, taşıma, ad değiştirme, düzenleme ve geri alma. Silme yoktur, var olanın üstüne yazılmaz."""
from __future__ import annotations

import json
import os
import shutil
import stat
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import ayar

EV = Path.home()
KOKLER = {"masaüstü": EV / "Desktop", "belgeler": EV / "Documents", "indirilenler": EV / "Downloads",
          "resimler": EV / "Pictures", "müzik": EV / "Music", "videolar": EV / "Videos"}
KORUNAN = [EV / "Desktop" / "projeler"]
GECMIS = ayar.VERI / "gecmis.json"
_ES = {"masaustu": "masaüstü", "belgeler": "belgeler", "belgelerim": "belgeler", "dokumanlar": "belgeler",
       "indirilenler": "indirilenler", "indirilen": "indirilenler", "indirmeler": "indirilenler", "resimler": "resimler",
       "resimlerim": "resimler", "fotograflar": "resimler", "muzik": "müzik", "muzikler": "müzik", "muziklerim": "müzik",
       "videolar": "videolar", "videolarim": "videolar"}
TURLER = {
    "resim": {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".heic", ".svg", ".tif", ".tiff"},
    "video": {".mp4", ".mkv", ".avi", ".mov", ".webm", ".wmv", ".m4v"},
    "müzik": {".mp3", ".wav", ".flac", ".ogg", ".m4a", ".aac", ".wma"},
    "belge": {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".txt", ".rtf", ".odt", ".csv"},
    "arşiv": {".zip", ".rar", ".7z", ".tar", ".gz"},
    "program": {".exe", ".msi"},
}
TUR_KLASORU = {"resim": "Resimler", "video": "Videolar", "müzik": "Müzikler", "belge": "Belgeler",
               "arşiv": "Arşivler", "program": "Programlar"}
_ATLA_UZANTI = {".lnk", ".url", ".ini", ".crdownload", ".part", ".partial", ".tmp"}
_ATLA_KLASOR = {"node_modules", "__pycache__", "$recycle.bin", "site-packages"}


class DosyaHatasi(RuntimeError):
    """İletisi kullanıcıya sesli söylenir."""


@dataclass
class Plan:
    ozet: str                                     # "3 resim dosyasını ... taşıyacağım"
    isler: list[tuple[str, str]] = field(default_factory=list)  # (eski yol, yeni yol)


def _gercek(p: Path) -> Path:
    return Path(os.path.realpath(p))


def _icinde(p: Path, k: Path) -> bool:
    p, k = _gercek(p), _gercek(k)
    return p == k or k in p.parents


def izinli(p: Path) -> bool:
    return any(_icinde(p, k) for k in KOKLER.values())


def _degistirilebilir(p: Path) -> None:
    """Kök klasörlerin kendisi, korunan klasörler ve onları içeren klasörler değiştirilemez."""
    if not izinli(p):
        raise DosyaHatasi("Orada değişiklik yapma iznim yok.")
    if any(_icinde(p, k) or _icinde(k, p) for k in KORUNAN):
        raise DosyaHatasi("Projeler klasöründe değişiklik yapmıyorum.")
    if any(_gercek(p) == _gercek(k) for k in KOKLER.values()):
        raise DosyaHatasi("Ana klasörlerin kendisini değiştiremem.")


def _hedef_uygun(k: Path) -> None:
    if not izinli(k):
        raise DosyaHatasi("Orada değişiklik yapma iznim yok.")
    if any(_icinde(k, x) for x in KORUNAN):
        raise DosyaHatasi("Projeler klasöründe değişiklik yapmıyorum.")


def _gizli(p: Path) -> bool:
    try:
        b = os.lstat(p).st_file_attributes
    except (OSError, AttributeError):
        return p.name.startswith(".")
    return p.name.startswith(".") or bool(b & (stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_SYSTEM | stat.FILE_ATTRIBUTE_REPARSE_POINT))


def ara(ad: str, klasor: Optional[bool] = True, sure: float = 6.0, en_cok: int = 20) -> list[Path]:
    """Adı benzeyenler; tam eşleşen ve yukarıda duran önce. klasor: True klasör, False dosya, None ikisi."""
    aranan = ayar.duz(ad)
    if not aranan:
        return []
    son = time.monotonic() + sure
    bulunan: list[tuple[int, int, Path]] = []
    for kok in KOKLER.values():
        for yer, klasorler, dosyalar in os.walk(kok):
            if time.monotonic() > son:
                break
            klasorler[:] = [k for k in klasorler if k.lower() not in _ATLA_KLASOR and not _gizli(Path(yer, k))]
            adaylar = (klasorler if klasor in (True, None) else []) + (dosyalar if klasor in (False, None) else [])
            for a in adaylar:
                d = ayar.duz(a)
                dk = ayar.duz(Path(a).stem)
                puan = 0 if aranan in (d, dk) else 1 if dk.startswith(aranan) else 2 if aranan in d else 9
                if puan < 9:
                    bulunan.append((puan, len(Path(yer).parts), Path(yer, a)))
    bulunan.sort(key=lambda x: (x[0], x[1], str(x[2])))
    return [p for _, _, p in bulunan[:en_cok]]


def klasor_coz(ad: str) -> Path:
    """"İndirilenler" gibi ana klasör adı ya da aranan klasör."""
    d = ayar.duz(ad)
    for son in ("", " klasoru", " klasor"):
        if son and d.endswith(son):
            d = d[:-len(son)]
        if d in _ES:
            return KOKLER[_ES[d]]
    l = ara(d)
    tam = [p for p in l if ayar.duz(p.name) == d]
    if len(tam) > 1:
        raise DosyaHatasi(f"{ad} adında {len(tam)} klasör var, hangisi olduğunu bilemedim.")
    if tam:
        return tam[0]
    if len(l) == 1:
        return l[0]
    raise DosyaHatasi(f"{ad} adında birden çok benzer klasör var." if l else f"{ad} adında bir klasör bulamadım.")


def ad_goster(p: Path) -> str:
    for a, k in KOKLER.items():
        if _gercek(p) == _gercek(k):
            return "İndirilenler" if a[0] == "i" else a.capitalize()
    return p.name


def _dosyalar(k: Path) -> list[Path]:
    try:
        return sorted(p for p in k.iterdir() if p.is_file() and not _gizli(p) and p.suffix.lower() not in _ATLA_UZANTI)
    except OSError:
        raise DosyaHatasi("Klasörü okuyamadım.")


def tasi_plani(kaynak: str, tur: Optional[str], hedef: str) -> Plan:
    """tur varsa kaynak klasörün içindeki o türden dosyalar, yoksa kaynak klasörün kendisi taşınır. tur "hepsi" = bütün dosyalar."""
    k, h = klasor_coz(kaynak), klasor_coz(hedef)
    _hedef_uygun(h)
    if tur is None:
        _degistirilebilir(k)
        if _icinde(h, k):
            raise DosyaHatasi("Bir klasörü kendi içine taşıyamam.")
        if _gercek(k.parent) == _gercek(h):
            raise DosyaHatasi("O klasör zaten orada.")
        if (h / k.name).exists():
            raise DosyaHatasi("Hedefte aynı adda bir klasör var, taşımıyorum.")
        return Plan(f"{k.name} klasörünü {ad_goster(h)} klasörüne taşıyacağım.", [(str(k), str(h / k.name))])
    _hedef_uygun(k)
    if _gercek(k) == _gercek(h):
        raise DosyaHatasi("Kaynak ve hedef aynı klasör.")
    if tur != "hepsi" and tur not in TURLER:
        raise DosyaHatasi("Bu dosya türünü bilmiyorum.")
    d = [p for p in _dosyalar(k) if tur == "hepsi" or p.suffix.lower() in TURLER[tur]]
    if not d:
        raise DosyaHatasi(f"{ad_goster(k)} içinde taşınacak dosya yok.")
    isler = [(str(p), str(h / p.name)) for p in d if not (h / p.name).exists()]
    atla = len(d) - len(isler)
    if not isler:
        raise DosyaHatasi("Dosyaların hepsi hedefte zaten var, taşımıyorum.")
    return Plan(f"{ad_goster(k)} içindeki {len(isler)} {'dosyayı' if tur == 'hepsi' else tur + ' dosyasını'} {ad_goster(h)} klasörüne taşıyacağım."
                + (f" Aynı adda {atla} dosyaya dokunmayacağım." if atla else ""), isler)


def duzenle_plani(kaynak: str) -> Plan:
    """Klasörün içindeki dağınık dosyaları türüne göre alt klasörlere ayırır. Klasörlere ve kısayollara dokunmaz."""
    k = klasor_coz(kaynak)
    _hedef_uygun(k)
    isler = []
    for p in _dosyalar(k):
        tur = next((t for t, u in TURLER.items() if p.suffix.lower() in u), None)
        if tur and not (k / TUR_KLASORU[tur] / p.name).exists():
            isler.append((str(p), str(k / TUR_KLASORU[tur] / p.name)))
    if not isler:
        raise DosyaHatasi(f"{ad_goster(k)} zaten düzenli.")
    return Plan(f"{ad_goster(k)} içindeki {len(isler)} dosyayı türüne göre {len({Path(y).parent for _, y in isler})} klasöre ayıracağım.", isler)


def _ad_uygun(ad: str) -> str:
    ad = ad.strip().rstrip(".")
    if not ad or len(ad) > 100 or any(c in '<>:"/\\|?*' or ord(c) < 32 for c in ad) or \
            ad.split(".")[0].upper() in {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(10)), *(f"LPT{i}" for i in range(10))}:
        raise DosyaHatasi("Bu ad kullanılamaz.")
    return ad


def ad_plani(kaynak: str, yeni: str) -> Plan:
    k, yeni = klasor_coz(kaynak), _ad_uygun(yeni)
    _degistirilebilir(k)
    if k.with_name(yeni).exists():
        raise DosyaHatasi("Bu adda bir şey zaten var.")
    return Plan(f"{k.name} klasörünün adını {yeni} yapacağım.", [(str(k), str(k.with_name(yeni)))])


def yeni_klasor(ad: str, yer: str = "masaüstü") -> Path:
    k, ad = klasor_coz(yer), _ad_uygun(ad)
    _hedef_uygun(k)
    try:
        (k / ad).mkdir()
    except FileExistsError:
        raise DosyaHatasi("Bu adda bir klasör zaten var.")
    except OSError:
        raise DosyaHatasi("Klasörü oluşturamadım.")
    return k / ad


def _tek_tasi(eski: Path, yeni: Path) -> None:
    if yeni.exists():
        raise FileExistsError(yeni)
    if eski.drive.lower() == yeni.drive.lower():
        os.rename(eski, yeni)  # Windows'ta hedef varsa hata verir, üstüne yazmaz
    else:
        shutil.move(str(eski), str(yeni))


def uygula(plan: Plan) -> tuple[int, int]:
    """(yapılan, yapılamayan). Yapılanlar geri alınabilsin diye geçmişe yazılır."""
    yapilan, hata = [], 0
    for e, y in plan.isler:
        eski, yeni = Path(e), Path(y)
        try:
            # Onay beklenirken bir şey değişmiş olabilir: yeniden denetle
            _degistirilebilir(eski)
            _hedef_uygun(yeni.parent)
            yeni.parent.mkdir(exist_ok=True)
            _tek_tasi(eski, yeni)
            yapilan.append([e, y])
        except (OSError, DosyaHatasi) as ex:
            hata += 1
            ayar.gunluk(f"taşınamadı: {type(ex).__name__}")
    if yapilan:
        g = _gecmis_oku()
        g.append(yapilan)
        _gecmis_yaz(g[-20:])
    return len(yapilan), hata


def _gecmis_oku() -> list:
    try:
        g = json.loads(GECMIS.read_text(encoding="utf-8"))
        return g if isinstance(g, list) else []
    except (OSError, ValueError):
        return []


def _gecmis_yaz(g: list) -> None:
    GECMIS.parent.mkdir(exist_ok=True)
    gecici = GECMIS.with_suffix(".yeni")
    gecici.write_text(json.dumps(g, ensure_ascii=False), encoding="utf-8")
    os.replace(gecici, GECMIS)


def geri_al() -> tuple[int, int]:
    """Son toplu işi geri alır. Yapılamayanlar geçmişin başına gider; önceki işler tıkanmasın."""
    g = _gecmis_oku()
    if not g:
        raise DosyaHatasi("Geri alınacak bir şey yok.")
    kalan, tamam = [], 0
    for e, y in reversed(g.pop()):
        try:
            _degistirilebilir(Path(y))
            _hedef_uygun(Path(e).parent)
            _tek_tasi(Path(y), Path(e))
            tamam += 1
        except (OSError, DosyaHatasi):
            kalan.insert(0, [e, y])
    if kalan:
        g.insert(0, kalan)
    _gecmis_yaz(g)
    return tamam, len(kalan)
