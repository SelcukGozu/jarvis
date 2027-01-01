"""Asıl program: küçük dinleyici (JarvisKulak.exe) açar, sözleri boru hattından alır, 5 dakika sessizlikte kapanır.

Girdi (stdin): 1 bayt tür + 4 bayt uzunluk + veri.  M: mikrofon sesi, P: bilgisayar sesi (16 kHz, 16 bit, tek kanal), S: yazı
   K: açılışta "Uyan bakalım, baba eve geldi" beklenirken gelen mikrofon sesi (başka hiçbir söz işlenmez)
      ve Jarvis'in müziği çalarken gelen ses (yalnızca "durdur" işlenir)
   S iletileri: BEKLE | SUSTUR | KARSILA | UYANDI | SES <kimlik> | SESLER
Çıktı (stdout): satır satır yazı.  SUS 1/0 | KOMUT | UYU | PCSES 1/0 | SESLER | KARSILANDI | MUZIK 1/0 | KAPANIYOR
"""
from __future__ import annotations

import os

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import gc
import queue
import re
import struct
import sys
import threading
import time
from pathlib import Path

import numpy as np

import ayar
import komutlar
import kontrol
import ses

_cikti = sys.stdout
_cikti_kilit = threading.Lock()


def bildir(satir: str) -> None:
    with _cikti_kilit:
        try:
            _cikti.write(satir + "\n")
            _cikti.flush()
        except (OSError, ValueError, AttributeError):
            pass


HAZIR_CUMLELER = ("Anlayamadım.", "Arıyorum.", "Tamam, yaptım.", "Tamam, yapmıyorum.", "Yapamadım.", "Çalan bir müzik bulamadım.",
                  "Bilgisayarı kapatıyorum. Kaydedilmemiş işler kaybolur. Emin misiniz?", "Geri alınacak bir şey yok.",
                  "Oyun açıkken yapay zekâ kapalı. Basit komutları söyleyebilirsiniz.")


class Yazici:
    """Sesi yazıya çevirir (faster-whisper, işlemcide, internetsiz)."""

    # "evet" bilerek yok: gürültü onay sanılmasın
    IPUCU = ("Jarvis, Chrome'u aç. CS'yi aç. Counter Strike'ı aç. Saat kaç? Müziği durdur. Sesi kıs. Geri al. Enter'a bas. Kaydet'e tıkla. "
             "Aşağı kaydır. Masaüstünü düzenle. Faturalar klasörünü bul. İndirilenler'deki resimleri Resimler'e taşı. Bilgisayarı kilitle.")
    UYDURMA = ("altyazı", "izlediğiniz için", "abone ol", "teşekkür ederim izle", "beğenmeyi")

    def __init__(self) -> None:
        self._m: dict = {}
        self._kilit = threading.RLock()
        self.oyun = False       # oyun ya da mağaza açıkken ekran kartı kullanılmaz
        self._kart_bozuk = False

    def _kart(self):
        """Güçlü model ekran kartında (yaklaşık 0,2 sn, 1 GB). Kullanılamıyorsa None."""
        if self.oyun or self._kart_bozuk:
            return None
        if "kart" not in self._m:
            try:
                for p in (b for k in sys.path for b in Path(k, "nvidia").glob("*/bin")):
                    if str(p) not in os.environ["PATH"]:
                        os.add_dll_directory(str(p))
                        os.environ["PATH"] = f"{p};{os.environ['PATH']}"
                from faster_whisper import WhisperModel
                m = WhisperModel(str(ayar.KOK / "modeller" / "whisper-turbo"), device="cuda", compute_type="int8_float16", local_files_only=True)
                list(m.transcribe(np.zeros(8000, "float32"), language="tr", beam_size=5)[0])  # ilk gerçek söz yavaş kalmasın
                self._m["kart"] = m
            except Exception as e:
                self._kart_bozuk = True
                ayar.gunluk(f"ekran kartı kullanılamadı, işlemciyle sürüyor: {type(e).__name__}: {e}")
                return None
        return self._m["kart"]

    def yukle(self, ad: str = "whisper-small"):
        with self._kilit:
            if ad not in self._m:
                from faster_whisper import WhisperModel
                self._m[ad] = WhisperModel(str(ayar.KOK / "modeller" / ad), device="cpu", compute_type="int8", local_files_only=True,
                                           cpu_threads=min(10 if "turbo" in ad else 6, max(2, (os.cpu_count() or 4) // 2)))
            return self._m[ad]

    def isit(self) -> None:
        with self._kilit:
            if self._kart() is None:
                self.yukle()

    def kart_birak(self) -> None:
        with self._kilit:
            self._m.pop("kart", None)
            gc.collect()

    def cevir(self, d: np.ndarray, guclu: bool = False) -> tuple[str, bool, bool]:
        """(yazı, güvenilir mi, güçlü model mi kullanıldı)"""
        with self._kilit:
            m = self._kart()
            if m is not None:
                try:
                    return (*self._yaz(m, d), True)
                except Exception as e:  # ekran kartı belleği dolmuş olabilir
                    ayar.gunluk(f"ekran kartında çevrilemedi: {type(e).__name__}: {e}")
                    self._kart_bozuk = True
                    self.kart_birak()
            return (*self._yaz(self.yukle("whisper-turbo" if guclu else "whisper-small"), d), guclu)

    def _yaz(self, model, d: np.ndarray) -> tuple[str, bool]:
        programlar = [x for x in [*ayar.oku()["programlar"], "Steam", "Discord"] if x not in ("Chrome", "Counter-Strike 2")][:12]
        ipucu = self.IPUCU + " " + ", ".join(programlar) + " aç."
        p, _ = model.transcribe(
            d, language="tr", beam_size=5, condition_on_previous_text=False, initial_prompt=ipucu, without_timestamps=True, temperature=0.0)
        p = [x for x in p if x.no_speech_prob < 0.7 or x.avg_logprob > -0.5]
        metin = " ".join(x.text.strip() for x in p).strip()
        if not metin or any(u in metin.lower() for u in self.UYDURMA):
            return "", False
        return metin, min(x.avg_logprob for x in p) > -0.8


class Jarvis:
    def __init__(self, yazici=None, beyin=None, konusan=None, muzik=None, haber=bildir):
        from beyin import Beyin
        self.haber = haber
        self.yazici = yazici or Yazici()
        self.beyin = beyin or Beyin()
        self.konusan = konusan or ses.Konusan(lambda b: haber(f"SUS {int(b)}"))
        self.muzik = muzik or ses.Muzik()
        self.muzik.haber = lambda b: haber(f"MUZIK {int(b)}")
        self.dur = threading.Event()
        self.karsilama: threading.Thread | None = None
        self.son = time.monotonic()  # son uyanma ya da komut; konuşulan her söz süreyi uzatmaz
        self._oyun_son = 0.0         # "CS'yi aç"tan sonra oyun süreci görünene kadar ekran kartı boş tutulur
        self._soru_bitti = 0.0       # onay sorusunun söylenip bittiği an
        self.uyandi = False  # "Jarvis"ten sonraki ilk söz: anlaşılmazsa söylenir; sonrakilerde sessiz kalınır
        self.y = komutlar.Yurutucu(self.konusan, self.muzik, pc_sesi=lambda b: haber(f"PCSES {int(b)}"),
                                   uyu=lambda: haber("UYU"), oyun_aciliyor=self._oyun_aciliyor,
                                   karsila=lambda: self.yazi("KARSILA"))

    def _oyun_aciliyor(self) -> None:
        """Oyun açılırken beklenmesin: boşaltma arka planda yapılır."""
        self.yazici.oyun = True
        self._oyun_son = self.beyin.yasak = time.monotonic() + 75
        threading.Thread(target=lambda: (self.yazici.kart_birak(), self.beyin.bosalt()), daemon=True).start()

    def _oyun_var(self) -> bool:
        a = ayar.oku()
        return time.monotonic() < self._oyun_son or kontrol.oyun_acik(a) or kontrol.magaza_onde(a)

    def _komut(self, mikrofon: bool) -> None:
        """Uyanık kalma ve kapanma süresini yalnızca mikrofondan gelen komut uzatır."""
        if mikrofon:
            self.son = time.monotonic()
            self.haber("KOMUT")

    def _soyle(self, c: str) -> None:
        self.konusan.soyle(c)
        if self.y.onay_bekliyor():
            self._soru_bitti = time.monotonic()

    def soz(self, d: np.ndarray, mikrofon: bool, gelis: float | None = None) -> None:
        metin, guvenli, guclu = self.yazici.cevir(d)
        # Küçük model sözü bir komuta benzetemediyse güçlü model yeniden dinler (oyun öndeyken işlemciyi yormaz)
        bilinen = guvenli and ayar.duz(metin) in komutlar.EVET | {"jarvis", "hayir", "iptal"}
        if not guclu and (metin or self.uyandi) and not bilinen and komutlar.coz(metin) is None and not kontrol.oyun_onde(ayar.oku()):
            try:
                metin, guvenli, _ = self.yazici.cevir(d, guclu=True)
            except Exception as e:
                ayar.gunluk(f"güçlü model: {type(e).__name__}: {e}")
        ilk, self.uyandi = self.uyandi, False
        if not metin:
            if ilk:
                self.konusan.soyle("Anlayamadım.")
            return
        if gelis is not None and gelis < self._soru_bitti and self.y.onay_bekliyor() and not komutlar.HAYIR.search(ayar.duz(metin)):
            return  # sorudan önce söylenmiş söz onay sayılmaz
        self.isle(metin, mikrofon, guvenli, ilk)

    @staticmethod
    def _istek_mi(metin: str) -> bool:
        return bool(re.search(r"\?|\b(jarvis|anlat|soyle|acikla|oku|cevapla|hesapla)\b", metin + " " + ayar.duz(metin)))

    def isle(self, metin: str, mikrofon: bool, guvenli: bool = True, ilk: bool = True) -> None:
        c = self.y.onay_cevabi(metin, mikrofon, guvenli)
        if c is not None:
            self._komut(mikrofon)
            if c:
                self._soyle(c)
            return
        if ayar.duz(metin) in ("jarvis", "carvis", "hey jarvis"):
            self.uyandi = True
            return
        i, zeka = komutlar.coz(metin), False
        if i is None:
            if not ilk and len(metin.split()) < 2:
                return
            try:
                # Cevabın ilk cümlesi, yapay zekâ gerisini yazarken seslendirilmeye başlar
                i, zeka = self.beyin.sor(metin, self.konusan.hazirlan if ilk or self._istek_mi(metin) else None), True
            except Exception as e:
                if type(e).__name__ != "BeyinKapali":
                    ayar.gunluk(f"beyin: {type(e).__name__}: {e}")
                if ilk:
                    self.konusan.soyle(str(e) if type(e).__name__ == "BeyinKapali" else "Anlayamadım.")
                return
        if i.ad == "yok" or (not mikrofon and i.ad not in komutlar.ZARARSIZ):
            if ilk:
                self.konusan.soyle("Anlayamadım.")
            return
        if i.ad == "cevap" and not ilk and not self._istek_mi(metin):
            return  # soru ya da istek değil: büyük olasılıkla başkasıyla konuşuluyor
        self._komut(mikrofon)
        c = self.y.islem(i, mikrofon=mikrofon, zeka=zeka, guvenli=guvenli)
        if c:
            self._soyle(c)

    def yazi(self, s: str) -> None:
        if s == "BEKLE":
            threading.Thread(target=self._giris_hazirla, daemon=True).start()
        elif s == "KARSILA":
            if self.karsilama is not None and self.karsilama.is_alive():
                return
            self.karsilama = threading.Thread(target=self._karsila, daemon=True)
            self.karsilama.start()
        elif s == "SUSTUR":
            self.muzik.kapat()
        elif s == "UYANDI":
            self.uyandi = True
            if self.muzik.caliyor() and not self.muzik.duraklatildi:
                self.muzik.yukseklik(float(ayar.oku()["karsilama"]["kisik_yukseklik"]), 0.3)  # komut duyulsun
            threading.Thread(target=self._isit, daemon=True).start()
        elif s.startswith("SES "):
            self.konusan.sec(s[4:])
            ses.liste_yaz()
            self.haber("SESLER")
        elif s == "SESLER":
            ses.liste_yaz()
            self.haber("SESLER")

    def _isit(self) -> None:
        """Kullanıcı komutunu söylerken modeller ve hazır cümleler yüklenir."""
        threading.Thread(target=self.konusan.onceden, args=(HAZIR_CUMLELER,), daemon=True).start()
        try:
            self.yazici.oyun = self._oyun_var()
            self.yazici.isit()
        except Exception as e:
            ayar.gunluk(f"yazıya çevirme modeli açılamadı: {type(e).__name__}: {e}")
        if not self.yazici.oyun:
            self.beyin.isit()

    def _giris_hazirla(self) -> None:
        """Giriş sözü beklenirken yazıya çevirme ve LM Studio hizmeti açılır; yapay zekâ modeli yüklenmez."""
        try:
            self.yazici.oyun = self._oyun_var()
            self.yazici.isit()
        except Exception as e:
            ayar.gunluk(f"giriş hazırlığı: {type(e).__name__}: {e}")
        if not self.yazici.oyun:
            self.beyin.hizmeti_ac()

    def giris(self, d: np.ndarray) -> None:
        metin, guvenli, _ = self.yazici.cevir(d)
        if self.muzik.caliyor():
            if komutlar.durdur_sozu(metin, muzik_caliyor=True):
                self.muzik.kapat()
            return
        if guvenli and komutlar.giris_sozu(metin):
            self.haber("KARSILANDI")
            self.yazi("KARSILA")

    def _karsila(self) -> None:
        try:
            ses.karsila(self.konusan, self.muzik, self.dur)
        except Exception as e:
            ayar.gunluk(f"karşılama: {type(e).__name__}: {e}")

    def _nobet(self) -> None:
        while not self.dur.wait(3):
            try:
                self.yazici.oyun = self._oyun_var()
                if self.yazici.oyun:
                    self.yazici.kart_birak()
                    self.beyin.bosalt()
            except Exception as e:
                ayar.gunluk(f"nöbet: {type(e).__name__}: {e}")

    def calis(self, kuyruk: "queue.Queue") -> None:
        threading.Thread(target=self._nobet, daemon=True).start()
        self.son, yalniz_karsilama = time.monotonic(), True
        try:
            while True:
                try:
                    g = kuyruk.get(timeout=1)
                except queue.Empty:
                    mesgul = (self.karsilama is not None and self.karsilama.is_alive()) or \
                        (self.muzik.caliyor() and not self.muzik.duraklatildi)
                    if mesgul:
                        if not yalniz_karsilama:
                            self.son = max(self.son, time.monotonic() - float(ayar.oku()["bosaltma_saniye"]) + 5)
                        continue
                    if yalniz_karsilama and self.karsilama is not None:
                        return  # yalnızca karşılama için açılmıştı
                    if time.monotonic() - self.son > float(ayar.oku()["bosaltma_saniye"]):
                        return
                    continue
                if g is None:
                    return
                tur, veri, *gelis = g
                try:
                    if tur == "S":
                        s = veri.decode("utf-8")
                        if s not in ("KARSILA", "BEKLE"):
                            yalniz_karsilama = False
                        self.son = time.monotonic()
                        self.yazi(s)
                    elif tur == "K":
                        self.giris(np.frombuffer(veri, "<i2").astype("float32") / 32768)
                    else:
                        yalniz_karsilama = False
                        self.soz(np.frombuffer(veri, "<i2").astype("float32") / 32768, tur == "M", *gelis)
                except Exception as e:
                    ayar.gunluk(f"ana döngü: {type(e).__name__}: {e}")
        finally:
            self.haber("KAPANIYOR")  # bundan sonra söylenenler yeni programa gitsin
            self.dur.set()
            self.muzik.kapat()
            self.beyin.kapat()


def _oku(akis, kuyruk: "queue.Queue") -> None:
    def al(n: int) -> bytes:
        b = b""
        while len(b) < n:
            p = akis.read(n - len(b))
            if not p:
                raise EOFError
            b += p
        return b
    try:
        while True:
            tur, n = struct.unpack("<ci", al(5))
            if not 0 <= n <= 4_000_000:
                break
            veri = al(n)
            kuyruk.put((tur.decode("latin-1"), veri, time.monotonic()))
    except (EOFError, OSError, ValueError):
        pass
    kuyruk.put(None)  # dinleyici kapandı


def main() -> None:
    global _cikti
    _cikti = open(sys.stdout.fileno(), "w", encoding="utf-8", closefd=False)
    sys.stdout = sys.stderr = open(os.devnull, "w")  # kitaplıkların yazıları hattı bozmasın
    k: queue.Queue = queue.Queue()
    threading.Thread(target=_oku, args=(sys.stdin.buffer, k), daemon=True).start()
    try:
        Jarvis().calis(k)
    except Exception as e:
        ayar.gunluk(f"program durdu: {type(e).__name__}: {e}")
    # Takılı kalan iş parçacığı belleği tutmasın. os._exit yerine doğrudan sonlandırma: ekran kartı kitaplığı çıkışta çökebiliyor
    import ctypes
    k32 = ctypes.WinDLL("kernel32")
    k32.GetCurrentProcess.restype = ctypes.c_void_p
    k32.TerminateProcess(ctypes.c_void_p(k32.GetCurrentProcess()), 0)


if __name__ == "__main__":
    main()
