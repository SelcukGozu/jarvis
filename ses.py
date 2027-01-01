"""Jarvis'in sesi (değiştirilebilir kaynaklar) ve müzik.

Ses kimlikleri: edge:<ad>  win:<ad>  sapi:<ad>  piper:<dosya>  ozel:<ad>
"""
from __future__ import annotations

import asyncio
import hashlib
import io
import json
import os
import random
import subprocess
import tempfile
import threading
import time
import urllib.parse
import urllib.request
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from typing import Callable, Optional

import numpy as np
import sounddevice as sd
import soundfile as sf

import ayar

SESLER = ayar.KOK / "sesler"
MUZIK = ayar.KOK / "muzik"
ONBELLEK = ayar.VERI / "onbellek"
SESSIZ = bool(os.environ.get("JARVIS_SESSIZ"))  # sınama: her şey çalışır ama hoparlörden ses çıkmaz
_PENCERESIZ = getattr(subprocess, "CREATE_NO_WINDOW", 0)
EDGE = {"tr-TR-AhmetNeural": "Ahmet (doğal, internet gerekir)", "tr-TR-EmelNeural": "Emel (doğal, internet gerekir)"}


class SesHatasi(RuntimeError):
    pass


def _coz(veri: bytes) -> tuple[np.ndarray, int]:
    d, hiz = sf.read(io.BytesIO(veri), dtype="float32", always_2d=True)
    if len(d) < hiz // 20:
        raise SesHatasi("üretilen ses boş")
    d = d.mean(axis=1)
    dolu = np.nonzero(np.abs(d) > 0.003)[0]
    if len(dolu) == 0:
        raise SesHatasi("üretilen ses boş")
    return d[max(0, dolu[0] - hiz // 50):dolu[-1] + hiz // 10], hiz  # baştaki ve sondaki uzun sessizliği at


# ------------------------------------------------------------ kaynaklar
def _edge(ad: str, metin: str) -> tuple[np.ndarray, int]:
    import edge_tts
    yol = ONBELLEK / (hashlib.sha1(f"{ad}|{metin}".encode()).hexdigest() + ".mp3")
    if yol.exists():
        try:
            s = _coz(yol.read_bytes())
            os.utime(yol)  # sık kullanılan cümle silinmesin
            return s
        except Exception:
            pass  # bozuk kayıt: yeniden üret

    async def al() -> bytes:
        b = bytearray()
        async for p in edge_tts.Communicate(metin, ad, connect_timeout=4, receive_timeout=8).stream():
            if p["type"] == "audio":
                b += p["data"]
        return bytes(b)

    veri = asyncio.run(asyncio.wait_for(al(), 7))
    sonuc = _coz(veri)
    try:
        ONBELLEK.mkdir(parents=True, exist_ok=True)
        yol.write_bytes(veri)
        eski = sorted(ONBELLEK.glob("*.mp3"), key=lambda p: p.stat().st_mtime)
        for p in eski[:-150]:
            p.unlink()
    except OSError:
        pass
    return sonuc


def _win(ad: str, metin: str) -> tuple[np.ndarray, int]:
    from winrt.windows.media.speechsynthesis import SpeechSynthesizer
    from winrt.windows.storage.streams import DataReader

    async def al() -> bytes:
        s = SpeechSynthesizer()
        s.voice = next(v for v in SpeechSynthesizer.all_voices if v.display_name == ad)
        akis = await s.synthesize_text_to_stream_async(metin)
        o = DataReader(akis.get_input_stream_at(0))
        await o.load_async(akis.size)
        b = bytearray(akis.size)
        o.read_bytes(b)
        return bytes(b)

    return _coz(asyncio.run(al()))


def _sapi(ad: str, metin: str) -> tuple[np.ndarray, int]:
    import comtypes
    import comtypes.client
    comtypes.CoInitialize()
    with tempfile.TemporaryDirectory() as k:
        yol = os.path.join(k, "s.wav")
        v = comtypes.client.CreateObject("SAPI.SpVoice")
        for t in v.GetVoices():
            if t.GetDescription() == ad:
                v.Voice = t
                break
        else:
            raise SesHatasi("ses bulunamadı")
        a = comtypes.client.CreateObject("SAPI.SpFileStream")
        a.Open(yol, 3)
        v.AudioOutputStream = a
        v.Speak(metin)
        a.Close()
        return _coz(Path(yol).read_bytes())


_piper: dict[str, object] = {}


def _piper_ses(dosya: str, metin: str) -> tuple[np.ndarray, int]:
    from piper import PiperVoice
    yol = SESLER / dosya
    if yol.parent != SESLER or not yol.exists():
        raise SesHatasi("ses dosyası yok")
    if dosya not in _piper:
        _piper.clear()
        _piper[dosya] = PiperVoice.load(str(yol))
    p = list(_piper[dosya].synthesize(metin))
    if not p:
        raise SesHatasi("ses üretilemedi")
    return np.concatenate([x.audio_float_array for x in p]).astype("float32"), p[0].sample_rate


def _ozel(ad: str, metin: str) -> tuple[np.ndarray, int]:
    """ayarlar.json > ozel_sesler: {"ad","komut":[...{metin}...{dosya}...]} ya da {"ad","adres":"http://127.0.0.1:...","govde":{...}}"""
    o = next((x for x in ayar.oku()["ozel_sesler"] if x.get("ad") == ad), None)
    if o is None:
        raise SesHatasi("ses ayarlarda yok")
    if o.get("komut"):
        with tempfile.TemporaryDirectory() as k:
            yol = os.path.join(k, "s.wav")
            komut = [str(p).replace("{metin}", metin).replace("{dosya}", yol) for p in o["komut"]]
            girdi = None if any("{metin}" in str(p) for p in o["komut"]) else metin.encode()
            subprocess.run(komut, input=girdi, timeout=60, check=True, creationflags=_PENCERESIZ,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return _coz(Path(yol).read_bytes())
    adres = str(o.get("adres", ""))
    if urllib.parse.urlsplit(adres).hostname not in ("127.0.0.1", "localhost", "::1"):
        raise SesHatasi("yalnızca bu bilgisayardaki adresler kullanılabilir")
    if o.get("govde"):
        def doldur(x):
            if isinstance(x, str):
                return x.replace("{metin}", metin)
            return {k: doldur(v) for k, v in x.items()} if isinstance(x, dict) else x
        istek = urllib.request.Request(adres, json.dumps(doldur(o["govde"])).encode(), {"Content-Type": "application/json"})
    else:
        istek = urllib.request.Request(adres.replace("{metin}", urllib.parse.quote(metin)))
    with urllib.request.urlopen(istek, timeout=60) as y:
        return _coz(y.read())


_KAYNAK: dict[str, Callable[[str, str], tuple[np.ndarray, int]]] = {
    "edge": _edge, "win": _win, "sapi": _sapi, "piper": _piper_ses, "ozel": _ozel}


def uret(kimlik: str, metin: str) -> tuple[np.ndarray, int]:
    tur, _, ad = kimlik.partition(":")
    if tur not in _KAYNAK:
        raise SesHatasi("bilinmeyen ses türü")
    return _KAYNAK[tur](ad, metin)


def _windows_sesleri() -> list[tuple[str, str]]:
    l = []
    try:
        from winrt.windows.media.speechsynthesis import SpeechSynthesizer
        for v in SpeechSynthesizer.all_voices:
            if v.language.lower().startswith("tr"):
                l.append((f"win:{v.display_name}", v.display_name.replace("Microsoft ", "") + " (Windows, internetsiz)"))
    except Exception as e:
        ayar.gunluk(f"Windows sesleri okunamadı: {e}")
    try:
        import comtypes
        import comtypes.client
        comtypes.CoInitialize()
        for t in comtypes.client.CreateObject("SAPI.SpVoice").GetVoices("Language=41F"):
            l.append((f"sapi:{t.GetDescription()}", t.GetDescription() + " (Windows, internetsiz)"))
    except Exception:
        pass  # Türkçe SAPI sesi yoksa da hata verir
    return l


def liste() -> list[tuple[str, str]]:
    """(kimlik, görünen ad)"""
    l = [(f"edge:{k}", v) for k, v in EDGE.items()] + _windows_sesleri()
    for p in sorted(SESLER.glob("*.onnx")):
        if p.with_name(p.name + ".json").exists():
            l.append((f"piper:{p.name}", p.stem + " (Piper, internetsiz)"))
    for o in ayar.oku()["ozel_sesler"]:
        if isinstance(o, dict) and o.get("ad"):
            l.append((f"ozel:{o['ad']}", f"{o['ad']} (eklenen program)"))
    return l


def liste_yaz() -> None:
    """Küçük dinleyicinin menüsü için veri/sesler.txt: kimlik<TAB>ad"""
    try:
        ayar.VERI.mkdir(exist_ok=True)
        (ayar.VERI / "sesler.txt").write_text("".join(f"{k}\t{a}\n" for k, a in liste()), encoding="utf-8")
    except OSError:
        pass


# ------------------------------------------------------------ konuşma
class Konusan:
    """Cümleleri söyler. `sus(True/False)`: konuşurken dinlemeyi kapatmak için haber verir."""

    def __init__(self, sus: Callable[[bool], None] = lambda _b: None):
        self.sus = sus
        self._kilit = threading.RLock()
        self._havuz = ThreadPoolExecutor(3)
        self._gelen: dict[str, Future] = {}
        self._gelen_kilit = threading.Lock()

    def hazirla(self, metin: str, kimlik: Optional[str] = None) -> Optional[tuple[np.ndarray, int]]:
        secili = kimlik or ayar.oku()["ses"]
        try:
            return uret(secili, metin)
        except Exception as e:
            ayar.gunluk(f"ses çalışmadı ({secili}): {type(e).__name__}: {e}")
        for yedek, _ in _windows_sesleri():
            if yedek != secili:
                try:
                    return uret(yedek, metin)
                except Exception as e:
                    ayar.gunluk(f"yedek ses çalışmadı ({yedek}): {e}")
        return None

    def onceden(self, cumleler) -> None:
        """Sık söylenen cümleleri, saati ve tarihi önceden üretir; söylenirken internet beklenmez."""
        kimlik = ayar.oku()["ses"]
        if not kimlik.startswith("edge:"):
            return
        t = time.time()
        l = [f"S{saat_metni(time.localtime(t + s))[1:]}." for s in (0, 60, 120)] + [f"B{tarih_metni(time.localtime(t))[1:]}."]
        l += [*(p for c in cumleler for p in ayar.cumleler(c)), *(f"{p} açılıyor." for p in ayar.oku()["programlar"])]
        with ThreadPoolExecutor(3) as h:
            for s in [h.submit(uret, kimlik, c) for c in l]:
                if s.exception():
                    return  # internet yok: söylenirken yedek ses devreye girer

    def hazirlan(self, cumle: str) -> Future:
        """Cümlenin sesini arka planda üretmeye başlar; soyle() aynı cümleyi hazır bulur."""
        with self._gelen_kilit:
            f = self._gelen.get(cumle)
            if f is None:
                if len(self._gelen) > 30:
                    self._gelen.clear()
                f = self._gelen[cumle] = self._havuz.submit(self.hazirla, cumle)
            return f

    def cal(self, *sesler) -> None:
        """Sesleri sırayla çalar. Ses yerine, hâlâ üretilen bir ses (Future) de verilebilir."""
        al = lambda s: s.result(30) if isinstance(s, Future) else s
        ilk = al(sesler[0])
        if ilk is None:
            return
        with self._kilit:
            self.sus(True)
            try:
                for i, s in enumerate(sesler):
                    s = ilk if i == 0 else al(s)
                    if s is None:
                        continue
                    d, hiz = s
                    d = d * 0 if SESSIZ else d
                    with sd.OutputStream(samplerate=hiz, channels=1, dtype="float32") as a:
                        a.write(np.concatenate([d, np.zeros(int(hiz * 0.15), "float32")]).reshape(-1, 1))
            except Exception as e:
                ayar.gunluk(f"ses çalınamadı: {e}")
            finally:
                self.sus(False)

    def soyle(self, metin: str) -> None:
        with self._kilit:
            l = [(c, self.hazirlan(c)) for c in ayar.cumleler(metin)]
            try:
                self.cal(*(f for _, f in l))
            finally:
                with self._gelen_kilit:
                    for c, _ in l:
                        self._gelen.pop(c, None)

    def sec(self, kimlik: str) -> bool:
        """Sesi dener; çalışırsa seçer ve kaydeder, çalışmazsa eskisinde kalır."""
        ad = dict(liste()).get(kimlik)
        if ad is None:
            self.soyle("Bu sesi bulamadım.")
            return False
        try:
            ses = uret(kimlik, "Merhaba, artık bu sesle konuşacağım.")
        except Exception as e:
            ayar.gunluk(f"yeni ses denenemedi ({kimlik}): {type(e).__name__}: {e}")
            self.soyle("Bu ses çalışmadı, eski sesimle devam ediyorum.")
            return False
        if not ayar.yaz(ses=kimlik):
            self.soyle("Ses çalışıyor ama seçimi kaydedemedim.")
            return False
        self.cal(ses)
        return True

    def sonraki(self) -> bool:
        k = [x for x, _ in liste()]
        simdi = ayar.oku()["ses"]
        for i in range(1, len(k) + 1):
            aday = k[((k.index(simdi) if simdi in k else -1) + i) % len(k)]
            if aday == simdi:
                break
            try:
                uret(aday, "Deneme.")
            except Exception as e:
                ayar.gunluk(f"ses atlandı ({aday}): {e}")
                continue
            return self.sec(aday)
        self.soyle("Başka çalışan ses yok.")
        return False


# ------------------------------------------------------------ müzik
class Muzik:
    """muzik klasöründeki bir dosyayı çalar; ses yüksekliği yumuşak geçişle değişir."""

    def __init__(self) -> None:
        self._a: Optional[sd.OutputStream] = None
        self._d: Optional[sf.SoundFile] = None
        self._g = self._hedef = 0.0
        self._adim = 1e-5
        self.duraklatildi = False
        self._kalan: Optional[int] = None  # çalınacak örnek sayısı; bitince ne olursa olsun susar
        self.haber: Callable[[bool], None] = lambda _b: None  # müzik başladı / bitti
        self._kilit = threading.RLock()

    @staticmethod
    def dosyalar() -> list[Path]:
        return [p for p in MUZIK.glob("*") if p.suffix.lower() in (".mp3", ".wav", ".flac", ".ogg")]

    def caliyor(self) -> bool:
        return self._a is not None and self._a.active

    def baslat(self, yukseklik: float, en_cok_sn: Optional[float] = None) -> bool:
        with self._kilit:
            self.kapat()
            d = self.dosyalar()
            random.shuffle(d)
            for yol in d:
                try:
                    self._d = sf.SoundFile(str(yol))
                    self._g = 0.0
                    self.yukseklik(yukseklik, 1.0)
                    self.duraklatildi = False
                    self._kalan = int(en_cok_sn * self._d.samplerate) if en_cok_sn else None
                    self._a = sd.OutputStream(samplerate=self._d.samplerate, channels=self._d.channels,
                                              dtype="float32", blocksize=2048, latency="high", callback=self._doldur,
                                              finished_callback=lambda: self.haber(False))
                    self._a.start()
                    self.haber(True)
                    return True
                except Exception as e:
                    ayar.gunluk(f"müzik açılamadı ({yol.name}): {e}")
                    self.kapat()
            return False

    def _doldur(self, cikis, n, _zaman, _durum) -> None:
        if self._kalan is not None:
            self._kalan -= n
            if self._kalan <= 0:
                cikis[:] = 0
                raise sd.CallbackStop
        if self.duraklatildi:
            cikis[:] = 0
            return
        v = self._d.read(n, dtype="float32", always_2d=True)
        fark = self._hedef - self._g
        g = self._g + np.sign(fark) * np.minimum(np.arange(1, n + 1) * self._adim, abs(fark))
        self._g = float(g[-1])
        cikis[:len(v)] = v * g[:len(v), None]
        if len(v) < n:
            cikis[len(v):] = 0
            raise sd.CallbackStop
        if self._hedef == 0 and self._g <= 1e-4:
            raise sd.CallbackStop

    def yukseklik(self, hedef: float, sure: float) -> None:
        hedef = 0.0005 if SESSIZ and hedef else max(0.0, min(1.0, hedef))
        if self._d is not None:
            self._adim = max(abs(hedef - self._g), 1e-3) / (self._d.samplerate * max(sure, 0.05))
        self._hedef = hedef

    def duraklat(self, dur: bool) -> None:
        self.duraklatildi = dur

    def kapat(self) -> None:
        with self._kilit:
            a, self._a = self._a, None
            if a is not None:
                a.close()
            d, self._d = self._d, None
            if d is not None:
                d.close()


AYLAR = "Ocak Şubat Mart Nisan Mayıs Haziran Temmuz Ağustos Eylül Ekim Kasım Aralık".split()
GUNLER = "Pazartesi Salı Çarşamba Perşembe Cuma Cumartesi Pazar".split()


def tarih_metni(t: time.struct_time) -> str:
    return f"bugün {t.tm_mday} {AYLAR[t.tm_mon - 1]} {GUNLER[t.tm_wday]}"


def saat_metni(t: time.struct_time) -> str:
    return f"saat {t.tm_hour}.{t.tm_min:02d}" if t.tm_min else f"saat {t.tm_hour}"


# Her yıl aynı güne gelen günler (dinî bayramların tarihi değiştiği için yok)
OZEL_GUNLER = {(1, 1): "Yılbaşı", (23, 4): "23 Nisan Ulusal Egemenlik ve Çocuk Bayramı", (1, 5): "Emek ve Dayanışma Günü",
               (19, 5): "Atatürk'ü Anma, Gençlik ve Spor Bayramı", (15, 7): "Demokrasi ve Millî Birlik Günü",
               (30, 8): "Zafer Bayramı", (29, 10): "Cumhuriyet Bayramı", (10, 11): "Atatürk'ü Anma Günü"}


def karsilama_metni(t: time.struct_time, hitap: str) -> str:
    ozel = OZEL_GUNLER.get((t.tm_mday, t.tm_mon))
    return f"Hoş geldiniz {hitap}. S{saat_metni(t)[1:]}, {tarih_metni(t)}." + (f" Bugün {ozel}." if ozel else "")


def karsila(konusan: Konusan, muzik: Muzik, dur: threading.Event) -> None:
    """Müzik başlar, kısılır, Jarvis konuşur, müzik yükselir ve yavaşça biter."""
    a = ayar.oku()
    k = a["karsilama"]
    t = time.localtime()
    metin = karsilama_metni(t, a["hitap"])
    bas = time.monotonic()
    caliyor = muzik.baslat(float(k["muzik_yuksekligi"]), float(k["muzik_suresi_sn"]) + 1)
    ses = konusan.hazirla(metin)
    if caliyor:
        dur.wait(max(0.0, float(k["konusma_gecikmesi_sn"]) - (time.monotonic() - bas)))
        muzik.yukseklik(float(k["kisik_yukseklik"]), 1.0)
        dur.wait(0.8)
    konusan.cal(ses)
    if not caliyor:
        return
    if not dur.is_set():
        muzik.yukseklik(float(k["muzik_yuksekligi"]), 2.0)
        dur.wait(max(0.0, float(k["muzik_suresi_sn"]) - 4 - (time.monotonic() - bas)))
    if not dur.is_set():
        muzik.yukseklik(0.0, 4.0)
        dur.wait(4.5)
    if not dur.is_set():
        muzik.kapat()
