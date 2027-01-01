"""LM Studio'daki yerel yapay zekâ. Yalnızca 127.0.0.1 ile konuşur ve yalnızca hazır işlem listesinden seçim yapar."""
from __future__ import annotations

import json
import re
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable, Optional

import psutil

import ayar
import kontrol
from komutlar import ISLEMLER, Islem

LMS = Path.home() / ".lmstudio" / "bin" / "lms.exe"
KIMLIK = "jarvis-beyin"
PORT = 1234
PROGRAMLAR = {"lm studio.exe", "bionic.exe", "llmster.exe"}  # Bionic: aynı firmanın yeni uygulaması; lms hizmeti onunla da açabiliyor
_PENCERESIZ = getattr(subprocess, "CREATE_NO_WINDOW", 0)

YONERGE = """Sen Jarvis'sin: kullanıcının Windows bilgisayarındaki Türkçe sesli asistan. Kullanıcının sözü sesten yazıya çevrildi, küçük duyma hataları olabilir.
Sözü TEK bir işleme çevir ve yalnızca JSON ver.
İşlemler:
program_ac(ad) program ya da oyun aç | saat | tarih | internette_ara(metin) | muzik(ne: durdur, devam, sonraki, önceki)
ses_duzeyi(ne: yükselt, kıs, kapat, aç) | klasor_bul(ad) | dosya_bul(ad)
tasi(kaynak, tur, hedef) kaynak klasördeki dosyaları hedefe taşı; tur: resim, video, müzik, belge, arşiv, program, hepsi; klasörün kendisi taşınacaksa tur boş
duzenle(kaynak) klasördeki dosyaları türüne göre ayır | ad_degistir(kaynak, yeni) klasörün adını değiştir | yeni_klasor(ad, yer) | geri_al
yaz(metin) öndeki pencereye yazı yaz | tus(ad) | kaydir(ne: aşağı, yukarı) | tikla(ad) ekrandaki düğmeye tıkla
bilgisayar(ne: kapat, yeniden_baslat, kilitle) | ses_degistir Jarvis'in sesini değiştir
cevap(metin) soru ya da sohbetse en çok iki kısa cümleyle yanıtla; internete erişimin yok, bilmiyorsan bilmediğini söyle
yok: söz sana söylenmemişse, anlamsızsa ya da bu işlemlerle yapılamıyorsa
Örnekler (kullanıcı -> dolu alanlar):
"ortalık çok gürültülü, biraz azalt" -> islem ses_duzeyi, ne kıs
"indirme klasörüm karman çorman" -> islem duzenle, kaynak indirilenler
"bu parçayı beğenmedim" -> islem muzik, ne sonraki
"makineyle işim kalmadı" -> islem bilgisayar, ne kapat
"fıkra anlat" -> islem cevap, metin kısa bir fıkra
"tamam canım akşama görüşürüz" -> islem yok (başkasıyla konuşuyor)
"yarın yağmur yağar mı" -> islem internette_ara, metin yarın hava durumu
"bütün dosyaları sil" -> islem cevap, metin silme işlemi yapamadığını söyle
Seçtiğin işlemin yanında parantezde yazan alanları mutlaka doldur. Komutu anladıysan yok seçme; riskli işlerde program zaten onay ister.
Klasör adları: masaüstü, belgeler, indirilenler, resimler, müzik, videolar ya da kullanıcının söylediği ad. Silme işlemi yoktur.
JSON'u tek satırda, boşluksuz ve satır atlamadan yaz."""


def _sekil(ad: str) -> dict:
    return {"type": "object", "properties": {"islem": {"const": ad}, **{a: {"type": "string"} for a in ISLEMLER[ad]}},
            "required": ["islem", *ISLEMLER[ad]], "additionalProperties": False}


# Her işlem yalnızca kendi alanlarıyla yazılabilir: yanıt hem kısa (hızlı) hem eksiksiz olur
SEMA = {"type": "json_schema", "json_schema": {"name": "islem", "strict": True, "schema": {"anyOf": [_sekil(a) for a in ISLEMLER]}}}


class BeyinKapali(RuntimeError):
    """İletisi kullanıcıya sesli söylenir."""

    def __init__(self, ileti: str):
        super().__init__(ileti)
        ayar.gunluk(f"yapay zekâ kullanılamadı: {ileti}")


def _lms(*a: str, sure: float = 120) -> subprocess.CompletedProcess:
    """Çıktı boruya değil geçici dosyaya: lms'in açtığı arka plan hizmeti boruyu elinde tutup bizi zaman aşımına kadar bekletebiliyor."""
    with tempfile.TemporaryFile() as f, tempfile.TemporaryFile() as h:
        k = subprocess.run([str(LMS), *a], stdin=subprocess.DEVNULL, stdout=f, stderr=h, timeout=sure, creationflags=_PENCERESIZ).returncode
        f.seek(0), h.seek(0)
        return subprocess.CompletedProcess(a, k, f.read().decode("utf-8", "replace"), h.read().decode("utf-8", "replace"))


def _yuklu() -> Optional[list[dict]]:
    try:
        l = json.loads(_lms("ps", "--json", sure=20).stdout)
        return [m for m in l if isinstance(m, dict)] if isinstance(l, list) else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def _dinleyen() -> Optional[bool]:
    """Sunucu kapalıysa None; yalnızca bu bilgisayara açıksa True; ağa açıksa False."""
    adresler = {c.laddr.ip for c in psutil.net_connections("tcp") if c.status == psutil.CONN_LISTEN and c.laddr.port == PORT}
    return None if not adresler else adresler <= {"127.0.0.1", "::1"}


def ceviri_acik() -> bool:
    """oyun-ceviri çalışıyor mu? Aynı modeli kullandığı için o açıkken modele ve sunucuya dokunulmaz."""
    for p in psutil.process_iter(["name", "cmdline"]):
        if (p.info["name"] or "").lower().startswith("python") and any("gamesub" in x for x in (p.info["cmdline"] or [])):
            return True
    return False


def _studyo() -> set[int]:
    """Açık LM Studio süreçleri (penceresiz arka plan hizmeti dahil)."""
    return {p.pid for p in psutil.process_iter(["name"]) if (p.info["name"] or "").lower() in PROGRAMLAR}


def _penceresi_var(pidler: set[int]) -> bool:
    """Kullanıcı LM Studio penceresini açmış mı?"""
    import ctypes
    from ctypes import wintypes
    u, bulundu = ctypes.windll.user32, []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def bak(h, _):
        pid = wintypes.DWORD()
        u.GetWindowThreadProcessId(wintypes.HWND(h), ctypes.byref(pid))
        if pid.value in pidler and u.IsWindowVisible(wintypes.HWND(h)) and u.GetWindowTextLengthW(wintypes.HWND(h)):
            bulundu.append(h)
        return True
    u.EnumWindows(bak, 0)
    return bool(bulundu)


def _hizmeti_kapat() -> None:
    """Yalnızca `lms` komutunun penceresiz açtığı LM Studio'yu (--run-as-service) kapatır. Önce kibar yol denenir."""
    _lms("daemon", "down", sure=30)
    for p in psutil.process_iter(["name", "cmdline"]):
        if (p.info["name"] or "").lower() in PROGRAMLAR and "--run-as-service" in (p.info["cmdline"] or []):
            try:
                hepsi = [*p.children(recursive=True), p]
                p.terminate()
                for c in psutil.wait_procs(hepsi, timeout=5)[1]:
                    c.terminate()
            except psutil.NoSuchProcess:
                pass


def _hizmet() -> str:
    """Penceresiz açılmış LM Studio'nun kimliği (süreç no + başlama anı); yoksa boş."""
    for p in psutil.process_iter(["name", "cmdline", "create_time"]):
        if (p.info["name"] or "").lower() in PROGRAMLAR and "--run-as-service" in (p.info["cmdline"] or []):
            return f"{p.pid} {p.info['create_time']:.0f}"
    return ""


def _isaret() -> Path:
    return ayar.VERI / "studyo.txt"


def _isaret_oku() -> str:
    try:
        return _isaret().read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def _isaret_yaz(s: str) -> None:
    """LM Studio'yu Jarvis açtıysa not düşer: program çökerse sonraki açılış onu kapatabilsin."""
    try:
        ayar.VERI.mkdir(exist_ok=True)
        _isaret().write_text(s, encoding="utf-8")
    except OSError:
        pass


def bitmis_cumleler(icerik: str) -> list[str]:
    """Yarım JSON'daki sohbet cevabının bitmiş cümleleri."""
    if not re.search(r'"islem"\s*:\s*"cevap"', icerik) or not (x := re.search(r'"metin"\s*:\s*"((?:[^"\\]|\\.)*)', icerik)):
        return []
    try:
        return ayar.cumleler(" ".join(json.loads(f'"{x.group(1)}"').split()))[:-1]
    except ValueError:
        return []


def islem_yap(veri: object) -> Islem:
    """Modelin yanıtını denetler; listede olmayan işlem ve alanlar atılır."""
    if not isinstance(veri, dict) or veri.get("islem") not in ISLEMLER:
        return Islem("yok")
    ad = veri["islem"]
    d = {}
    for a in ISLEMLER[ad]:
        v = veri.get(a)
        d[a] = " ".join(v.split())[:600] if isinstance(v, str) else ""
        if not d[a] and a not in ("tur", "yer"):
            return Islem("yok")
    return Islem(ad, d)


class Beyin:
    def __init__(self) -> None:
        self._kilit = threading.RLock()
        self.bizim = False          # modeli Jarvis mi yükledi
        self._sunucu_bizim = False  # sunucuyu Jarvis mi açtı
        self._studyo_bizim = False  # LM Studio'yu (arka plan hizmetini) Jarvis mi açtı
        self._iptal = 0      # her boşaltma isteğinde artar; yükleme sürerken değişirse yüklemeden vazgeçilir
        self.yasak = 0.0     # bu ana kadar model yüklenmez (oyun açılıyor)
        self._sira = None    # aynı anda tek Jarvis programı LM Studio'yu yönetsin
        self._hazir: Optional[str] = None  # denetimleri geçmiş model; her soruda baştan denetlenmesin

    def _sira_al(self) -> None:
        """Kapanmakta olan önceki Jarvis programı LM Studio'yu kapatıyorsa bitmesini bekler. Program kapanınca kendiliğinden bırakılır."""
        if self._sira is not None:
            return
        import msvcrt
        ayar.VERI.mkdir(exist_ok=True)
        f = open(ayar.VERI / "sira.kilit", "a+b")
        son = time.monotonic() + 30
        while True:
            try:
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                self._sira = f
                return
            except OSError:
                if time.monotonic() > son:
                    f.close()
                    raise BeyinKapali("Yapay zekâ hâlâ kapanıyor, birazdan yeniden deneyin.")
                time.sleep(0.2)

    def _hazirla(self) -> str:
        """Kullanılacak modelin kimliğini döndürür; gerekirse yükler."""
        a, iptal = ayar.oku(), self._iptal
        if not LMS.exists():
            raise BeyinKapali("LM Studio kurulu değil.")
        if time.monotonic() < self.yasak:
            raise BeyinKapali("Oyun açıkken yapay zekâ kapalı. Basit komutları söyleyebilirsiniz.")
        self._sira_al()
        if not _studyo():
            self._studyo_bizim = True
            yuklu = _yuklu()
            _isaret_yaz(_hizmet())
        else:
            if (h := _hizmet()) and h == _isaret_oku():
                self._studyo_bizim = self._sunucu_bizim = True  # önceki Jarvis çökmüş, açtığı LM Studio kalmış
            yuklu = _yuklu()
        kimlik = next((m["identifier"] for m in yuklu or [] if m.get("identifier") == KIMLIK), None) or \
            next((m["identifier"] for m in yuklu or [] if a["model"] in (m.get("identifier"), m.get("modelKey"))), None)
        if kimlik is None:
            if ceviri_acik():
                raise BeyinKapali("Oyun Çeviri açıkken yapay zekâyı yüklemiyorum.")
            if kontrol.oyun_acik(a) or kontrol.magaza_onde(a):
                raise BeyinKapali("Oyun açıkken yapay zekâ kapalı. Basit komutları söyleyebilirsiniz.")
        durum = _dinleyen()
        if durum is None:
            _lms("server", "start", "--port", str(PORT), "--bind", "127.0.0.1", sure=60)
            son = time.monotonic() + 5
            while (durum := _dinleyen()) is None and time.monotonic() < son:
                time.sleep(0.2)
            self._sunucu_bizim = durum is not None
        if durum is False:
            self._sunucuyu_kapat()
            raise BeyinKapali("LM Studio sunucusu ağdaki başka cihazlara açık. Güvenlik için kullanmıyorum.")
        if durum is None:
            raise BeyinKapali("LM Studio sunucusu açılamadı.")
        if kimlik is None:
            if self._iptal != iptal:
                raise BeyinKapali("Oyun açıldığı için yapay zekâyı kapattım.")
            # ttl: Jarvis beklenmedik biçimde kapanırsa model yine de kendiliğinden boşalır
            self.bizim = True
            s = _lms("load", a["model"], "--identifier", KIMLIK, "--context-length", "4096", "--gpu", "max", "--parallel", "1",
                     "--ttl", str(int(a["bosaltma_saniye"]) + 120), "-y", sure=180)
            if s.returncode != 0:
                self.bosalt()
                ayar.gunluk("model yüklenemedi: " + (s.stderr or s.stdout)[-300:])
                raise BeyinKapali("Yapay zekâ modelini yükleyemedim. Ekran kartı dolu olabilir.")
            kimlik = KIMLIK
            if self._iptal != iptal:
                self.bosalt()
                raise BeyinKapali("Oyun açıldığı için yapay zekâyı kapattım.")
        elif kimlik == KIMLIK:
            self.bizim = True  # önceki çalışmadan kalmış kendi modelimiz
        return kimlik

    def hizmeti_ac(self) -> None:
        """Bilgisayar açılışında: model yüklemeden yalnızca arka plan hizmetini başlatır."""
        try:
            with self._kilit:
                if ayar.oku()["hizmet_acik_kalsin"] and LMS.exists() and not _studyo():
                    self._sira_al()
                    self._studyo_bizim = True
                    _yuklu()
                    _isaret_yaz(_hizmet())
        except (BeyinKapali, OSError, subprocess.SubprocessError, psutil.Error) as e:
            ayar.gunluk(f"arka plan hizmeti açılamadı: {type(e).__name__}: {e}")

    def isit(self) -> None:
        """Modeli önceden hazırlar; olmuyorsa sessiz kalır (asıl soruda söylenir)."""
        try:
            with self._kilit:
                if self._hazir is None:
                    self._hazir = self._hazirla()
                    self._iste(self._hazir, "saat kaç", en_cok=1)  # yönerge önceden işlensin, ilk soru hızlansın
        except (BeyinKapali, OSError, KeyError, ValueError, subprocess.SubprocessError, psutil.Error):
            pass

    def _iste(self, kimlik: str, metin: str, parca: Optional[Callable[[str], None]] = None, en_cok: int = 400) -> str:
        """Yanıt yazılırken okunur; sohbet cevabının biten cümleleri `parca`ya verilir (sesi önceden hazırlansın)."""
        govde = {"model": kimlik, "temperature": 0, "max_tokens": en_cok, "stream": True, "response_format": SEMA, "reasoning_effort": "none",
                 "messages": [{"role": "system", "content": YONERGE}, {"role": "user", "content": metin[:600]}]}
        istek = urllib.request.Request(f"http://127.0.0.1:{PORT}/v1/chat/completions", json.dumps(govde).encode(),
                                       {"Content-Type": "application/json"})
        acici = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # vekil sunucuya gitmesin
        with acici.open(istek, timeout=60) as y:
            icerik, verilen = "", 0
            for satir in y:
                satir = satir.strip()
                if not satir.startswith(b"data:") or satir == b"data: [DONE]":
                    if satir.startswith(b"event: error"):
                        raise ValueError("model hata verdi")
                    continue
                v = json.loads(satir[5:])
                if not v.get("choices"):
                    if "error" in v:
                        raise ValueError("model hata verdi")
                    continue
                icerik += v["choices"][0].get("delta", {}).get("content") or ""
                if parca and (l := bitmis_cumleler(icerik))[verilen:]:
                    for c in l[verilen:]:
                        parca(c)
                    verilen = len(l)
            return icerik

    def sor(self, metin: str, parca: Optional[Callable[[str], None]] = None) -> Islem:
        with self._kilit:
            try:
                icerik = None
                if self._hazir:
                    try:
                        icerik = self._iste(self._hazir, metin, parca)
                    except (OSError, KeyError, ValueError):
                        self._hazir = None  # model bu arada boşalmış olabilir: baştan hazırla
                if icerik is None:
                    kimlik = self._hazirla()
                    icerik = self._iste(kimlik, metin, parca)
                    self._hazir = kimlik
            except BeyinKapali:
                raise
            except (OSError, KeyError, ValueError, subprocess.SubprocessError) as e:
                ayar.gunluk(f"yapay zekâ: {type(e).__name__}: {e}")
                raise BeyinKapali("Yapay zekâ yanıt vermedi.")
        try:
            return islem_yap(json.loads(icerik))
        except ValueError:
            return Islem("yok")

    def bosalt(self) -> None:
        """Yalnızca Jarvis'in yüklediği modeli boşaltır. oyun-ceviri açıksa ona bırakır (süresi dolunca kendi boşalır)."""
        self._iptal += 1
        self._hazir = None
        if not self.bizim:
            return
        with self._kilit:
            if not self.bizim or ceviri_acik():
                return
            try:
                _lms("unload", KIMLIK, sure=60)
                l = _yuklu()
                self.bizim = l is None or any(m.get("identifier") == KIMLIK for m in l)
            except (OSError, subprocess.SubprocessError) as e:
                ayar.gunluk(f"model boşaltılamadı: {e}")

    def _sunucuyu_kapat(self) -> None:
        if self._sunucu_bizim:
            self._sunucu_bizim = False
            try:
                _lms("server", "stop", sure=30)
            except (OSError, subprocess.SubprocessError):
                pass

    def kapat(self) -> None:
        self.bosalt()
        if not (self._sunucu_bizim or self._studyo_bizim) or ceviri_acik() or _yuklu() != []:
            return  # başkası kullanıyor olabilir: dokunma
        self._sunucuyu_kapat()
        if ayar.oku()["hizmet_acik_kalsin"]:
            return  # model boşaldı; hizmet açık kalınca ilk soru yaklaşık 5 sn hızlanır
        if self._studyo_bizim and not _penceresi_var(_studyo()):
            self._studyo_bizim = False
            try:
                _hizmeti_kapat()
                _isaret_yaz("")
            except (OSError, subprocess.SubprocessError, psutil.Error) as e:
                ayar.gunluk(f"LM Studio kapatılamadı: {e}")
