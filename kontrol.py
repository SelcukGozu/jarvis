"""Fare, klavye, ses düzeyi, medya, program açma ve bilgisayarı kapatma."""
from __future__ import annotations

import asyncio
import ctypes
import os
import re
import subprocess
import time
import urllib.parse
import webbrowser
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import psutil

import ayar

_u = ctypes.WinDLL("user32", use_last_error=True)
_u.GetForegroundWindow.restype = wintypes.HWND
_u.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]

TEHLIKELI = re.compile(r"\b(gonder|sil|satin|odeme|ode|onayla|kaldir|yayinla|paylas|siparis|abone|imzala|kabul|izin|kapat|"
                       r"evet|tamam|ok\b|kaydetme|yukle|kur\b|calistir|bosalt|degistir|ustune|uygula|devam|cikis|yes\b|don.?t|install|run\b|discard|empty|replace|overwrite|apply|continue|exit|quit|"
                       r"send|delete|remove|buy|pay|purchase|order|submit|publish|post|share|confirm|accept|allow|agree|uninstall|format|sign)", re.I)
TERMINAL = {"cmd.exe", "powershell.exe", "pwsh.exe", "windowsterminal.exe", "conhost.exe", "openconsole.exe", "mintty.exe", "regedit.exe"}
TUSLAR = {"enter": [0x0D], "escape": [0x1B], "esc": [0x1B], "kacis": [0x1B], "tab": [0x09], "bosluk": [0x20],
          "geri silme": [0x08], "backspace": [0x08], "yukari ok": [0x26], "asagi ok": [0x28], "sol ok": [0x25], "sag ok": [0x27],
          "kopyala": [0x11, 0x43], "yapistir": [0x11, 0x56], "tumunu sec": [0x11, 0x41], "kaydet": [0x11, 0x53],
          "yenile": [0x74], "yeni sekme": [0x11, 0x54], "tam ekran": [0x7A]}


class KontrolHatasi(RuntimeError):
    """İletisi kullanıcıya sesli söylenir."""


# ------------------------------------------------------------ öndeki pencere ve oyun
def ondeki() -> tuple[int, str, str]:
    """(pencere, program adı, program yolu) küçük harf"""
    h = _u.GetForegroundWindow() or 0
    pid = wintypes.DWORD()
    _u.GetWindowThreadProcessId(h, ctypes.byref(pid))
    try:
        p = psutil.Process(pid.value)
        ad = p.name().lower()
    except (psutil.Error, ValueError):
        return h, "", ""
    try:
        return h, ad, p.exe().lower()
    except (psutil.Error, OSError):
        return h, ad, ""


# Oyun klasörlerinin içinde duran ama oyun olmayan başlatıcılar
BASLATICI = ("\\epic games\\launcher\\", "\\epic games\\epic online services\\", "\\rockstar games\\launcher\\", "\\rockstar games\\social club\\",
             "\\steamapps\\common\\steamvr\\", "\\steamapps\\common\\steamworks shared\\")


def _tam_ekran_oyun() -> bool:
    """Windows, öndeki programın ekranı oyun gibi bütünüyle aldığını söylüyor mu? (tam ekran video sayılmaz)"""
    d = ctypes.c_int()
    try:
        return ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(d)) == 0 and d.value == 3
    except (OSError, AttributeError):
        return False


def _oyun_mu(ad: str, yol: str, a: dict) -> bool:
    if ad in a["oyun_sayilmayan"] or ad in a["magaza_programlari"] or any(k in yol for k in BASLATICI):
        return False
    return ad in a["oyunlar"] or any(k in yol for k in a["oyun_klasorleri"])


def oyun_acik(a: dict) -> bool:
    """Herhangi bir oyun çalışıyor mu (önde olmasa da)?"""
    for p in psutil.process_iter(["name", "exe"]):
        if _oyun_mu((p.info["name"] or "").lower(), (p.info["exe"] or "").lower(), a):
            return True
    return _tam_ekran_oyun()


def magaza_onde(a: dict) -> bool:
    return ondeki()[1] in a["magaza_programlari"]


def oyun_onde(a: dict) -> bool:
    _, ad, yol = ondeki()
    return _oyun_mu(ad, yol, a) or _tam_ekran_oyun()


def _izin() -> int:
    """Fare/klavye kullanılabilir mi? Öndeki pencereyi döndürür."""
    h, ad, yol = ondeki()
    if _oyun_mu(ad, yol, ayar.oku()):
        raise KontrolHatasi("Oyun öndeyken fareyi ve klavyeyi kullanmıyorum.")
    if not h:
        raise KontrolHatasi("Önde açık bir pencere yok.")
    return h


# ------------------------------------------------------------ klavye ve fare
class _KI(ctypes.Structure):
    _fields_ = [("vk", wintypes.WORD), ("scan", wintypes.WORD), ("flags", wintypes.DWORD), ("time", wintypes.DWORD), ("ek", ctypes.c_size_t)]


class _MI(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("veri", ctypes.c_int32), ("flags", wintypes.DWORD), ("time", wintypes.DWORD), ("ek", ctypes.c_size_t)]


class _B(ctypes.Union):
    _fields_ = [("ki", _KI), ("mi", _MI)]


class _INPUT(ctypes.Structure):
    _fields_ = [("tur", wintypes.DWORD), ("b", _B)]


def _gonder(l: list[_INPUT]) -> None:
    if l and _u.SendInput(len(l), (_INPUT * len(l))(*l), ctypes.sizeof(_INPUT)) != len(l):
        raise KontrolHatasi("Windows buna izin vermedi.")


def _tus(vk: int = 0, scan: int = 0, flags: int = 0) -> _INPUT:
    return _INPUT(1, _B(ki=_KI(vk, scan, flags, 0, 0)))


def _odak():
    import uiautomation as ui
    return ui.GetFocusedControl()


def yaz(metin: str) -> None:
    _izin()
    if ondeki()[1] in TERMINAL:
        raise KontrolHatasi("Komut penceresine yazı yazmıyorum.")
    try:
        o = _odak()
        sifre = o is None or bool(o.GetPropertyValue(30019))  # IsPassword
    except Exception:
        raise KontrolHatasi("Yazı kutusunu denetleyemedim, yazmıyorum.")
    if sifre:
        raise KontrolHatasi("Şifre alanına yazmıyorum.")
    metin = " ".join(metin.split())[:1000]  # satır sonu yok: Enter yerine geçmesin
    b = metin.encode("utf-16-le")
    birim = [int.from_bytes(b[i:i + 2], "little") for i in range(0, len(b), 2)]
    for i in range(0, len(birim), 20):
        _gonder([_tus(scan=x, flags=f) for x in birim[i:i + 20] for f in (4, 6)])
        time.sleep(0.01)


def tus(ad: str) -> None:
    _izin()
    t = TUSLAR.get(ayar.duz(ad))
    if t is None:
        raise KontrolHatasi("Bu tuşu kullanamıyorum.")
    if ondeki()[1] in TERMINAL:
        raise KontrolHatasi("Komut penceresinde tuşa basmıyorum.")
    _gonder([_tus(vk=x) for x in t] + [_tus(vk=x, flags=2) for x in reversed(t)])


def kaydir(yon: str) -> None:
    _izin()
    for _ in range(5):
        _gonder([_INPUT(0, _B(mi=_MI(0, 0, 120 if yon == "yukarı" else -120, 0x0800, 0, 0)))])
        time.sleep(0.03)


@dataclass
class Dugme:
    ad: str
    pencere: int
    oge: object
    tehlikeli: bool


def dugme_bul(ad: str) -> Dugme:
    """Öndeki pencerede adı söylenen düğme, bağlantı, sekme ya da menü öğesi. Birden çok aday varsa tahmin etmez."""
    import uiautomation as ui
    h = _izin()
    aranan = ayar.duz(ad)
    if not aranan:
        raise KontrolHatasi("Neye tıklayacağımı anlamadım.")
    turler = {ui.ControlType.ButtonControl, ui.ControlType.HyperlinkControl, ui.ControlType.TabItemControl,
              ui.ControlType.MenuItemControl, ui.ControlType.CheckBoxControl, ui.ControlType.RadioButtonControl,
              ui.ControlType.ListItemControl, ui.ControlType.TreeItemControl, ui.ControlType.ComboBoxControl}
    tam, yakin, son = [], [], time.monotonic() + 5
    for c, _ in ui.WalkControl(ui.ControlFromHandle(h), maxDepth=40):
        if time.monotonic() > son:
            break
        try:
            if c.ControlType not in turler or not c.Name:
                continue
            d = ayar.duz(c.Name)
            if d != aranan and not d.startswith(aranan + " "):
                continue
            if c.IsOffscreen or not c.IsEnabled:
                continue
            (tam if d == aranan else yakin).append(c)
        except Exception:
            continue
    l = tam or yakin
    if not l:
        raise KontrolHatasi(f"Ekranda {ad} düğmesini bulamadım.")
    if len(l) > 1:
        raise KontrolHatasi(f"Ekranda {len(l)} tane {ad} var, hangisi olduğunu bilemedim.")
    return Dugme(l[0].Name[:60], h, l[0], bool(TEHLIKELI.search(ayar.duz(l[0].Name))))


def tikla(d: Dugme) -> None:
    if _izin() != d.pencere:
        raise KontrolHatasi("Öndeki pencere değişti, tıklamadım.")
    try:
        if d.oge.Name[:60] != d.ad or d.oge.IsOffscreen:
            raise KontrolHatasi("Düğme artık aynı yerde değil, tıklamadım.")
        d.oge.Click(simulateMove=False, waitTime=0)
    except KontrolHatasi:
        raise
    except Exception:
        raise KontrolHatasi("Düğmeye tıklayamadım.")


# ------------------------------------------------------------ ses düzeyi ve medya
def _duzey():
    import comtypes
    from pycaw.pycaw import AudioUtilities
    comtypes.CoInitialize()
    return AudioUtilities.GetSpeakers().EndpointVolume


def ses_duzeyi(ne: str, yuzde: Optional[int] = None) -> int:
    v = _duzey()
    simdi = v.GetMasterVolumeLevelScalar()
    if ne in ("kapat", "aç"):
        v.SetMute(1 if ne == "kapat" else 0, None)
        return round(simdi * 100)
    yeni = yuzde / 100 if yuzde is not None else simdi + (0.1 if ne == "yükselt" else -0.1)
    yeni = max(0.0, min(1.0, yeni))
    v.SetMasterVolumeLevelScalar(yeni, None)
    if ne != "kıs":
        v.SetMute(0, None)  # "sesi kapat"tan sonra "sesi aç" gerçekten açsın
    return round(yeni * 100)


def medya(ne: str) -> bool:
    """Spotify, YouTube gibi çalan programı durdurur/sürdürür/atlar. Böyle bir program yoksa False."""
    from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as Y

    async def yap() -> bool:
        o = (await Y.request_async()).get_current_session()
        if o is None:
            return False
        f = {"durdur": o.try_pause_async, "devam": o.try_play_async, "sonraki": o.try_skip_next_async, "önceki": o.try_skip_previous_async}[ne]
        return bool(await f())

    try:
        return asyncio.run(yap())
    except Exception as e:
        ayar.gunluk(f"medya denetimi: {type(e).__name__}: {e}")
        return False


# ------------------------------------------------------------ program, arama, bilgisayar
_MENU_ATLA = re.compile(r"uninstall|kaldir|help|yardim|readme|release notes|website|documentation|faqs|licen|reset|manual|module docs", re.I)


def _menu() -> dict[str, str]:
    s = {}
    for k in (os.environ.get("ProgramData", ""), os.environ.get("APPDATA", "")):
        for p in Path(k, "Microsoft/Windows/Start Menu/Programs").rglob("*"):
            if p.suffix.lower() in (".lnk", ".url") and not _MENU_ATLA.search(ayar.duz(p.stem)):
                s.setdefault(ayar.duz(p.stem), str(p))
    return s


_GENEL = {"oyun", "oyunu", "program", "programi", "uygulama", "uygulamayi", "dosya", "dosyayi", "pencere", "pencereyi", "ses", "sesi"}  # tek başına bir program adı değil
_EK = re.compile(r"(yi|yı|yu|yü|i|ı|u|ü|ni|nı)$")


def program_bul(ad: str) -> Optional[tuple[str, str]]:
    """(görünen ad, açılacak yol/adres). Önce ayarlardaki liste, sonra Başlat menüsü. Birden çok aday varsa None."""
    d = ayar.duz(ad)
    adaylar = [x for x in dict.fromkeys([d, _EK.sub("", d)]) if len(x) > 1]
    for gorunen, b in ayar.oku()["programlar"].items():
        adlar = {ayar.duz(gorunen), *(ayar.duz(x) for x in b.get("adlar", []))}
        if any(x in adlar for x in adaylar):
            return gorunen, b["yol"]
    m = _menu()
    for x in adaylar:
        if x in m:
            return Path(m[x]).stem, m[x]
    for x in adaylar:
        l = [k for k in m if re.search(rf"\b{re.escape(x)}", k)] if len(x) > 2 and d not in _GENEL else []
        if len({m[k] for k in l}) == 1:
            return Path(m[l[0]]).stem, m[l[0]]
    return None


def ac(yol: str) -> None:
    try:
        os.startfile(yol)
    except OSError:
        raise KontrolHatasi("Açamadım.")


def internette_ara(metin: str) -> None:
    webbrowser.open("https://www.google.com/search?q=" + urllib.parse.quote_plus(metin[:300]))


def bilgisayar(ne: str) -> None:
    if ne == "kilitle":
        _u.LockWorkStation()
        return
    subprocess.run(["shutdown", "/s" if ne == "kapat" else "/r", "/t", "30"], check=True,
                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def kapatma_iptal() -> bool:
    return subprocess.run(["shutdown", "/a"], capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).returncode == 0
