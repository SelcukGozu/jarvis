"""Söylenen cümleyi işleme çevirir (yapay zekâsız), onay ister ve işi yaptırır."""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Callable, Optional

import ayar
import dosya
import kontrol
import ses as ses_modulu


@dataclass
class Islem:
    ad: str
    d: dict = field(default_factory=dict)


# Yapay zekânın seçebileceği işlemler ve aldıkları bilgiler. Listede olmayan hiçbir şey çalıştırılamaz.
ISLEMLER = {
    "program_ac": ("ad",), "saat": (), "tarih": (), "internette_ara": ("metin",),
    "muzik": ("ne",), "ses_duzeyi": ("ne",), "klasor_bul": ("ad",), "dosya_bul": ("ad",),
    "tasi": ("kaynak", "tur", "hedef"), "duzenle": ("kaynak",), "ad_degistir": ("kaynak", "yeni"), "yeni_klasor": ("ad", "yer"),
    "geri_al": (), "yaz": ("metin",), "tus": ("ad",), "kaydir": ("ne",), "tikla": ("ad",),
    "bilgisayar": ("ne",), "ses_degistir": (), "cevap": ("metin",), "yok": (),
}
# Bilgisayar sesinden (video, oyun) gelen söz yalnızca bunları yaptırabilir.
ZARARSIZ = {"program_ac", "saat", "tarih", "internette_ara", "muzik", "ses_duzeyi", "klasor_bul", "dosya_bul", "pc_sesi", "uyu", "cevap", "yok"}
# Yapay zekâ seçtiyse her zaman onay istenir (yanlış anlamış olabilir).
DIKKATLI = {"yaz", "tus", "tikla", "yeni_klasor", "geri_al"}  # sözü net duyulmadıysa da sorulur

_TUR = {"resim": "resim", "fotograf": "resim", "video": "video", "film": "video", "muzik": "müzik", "sarki": "müzik", "belge": "belge",
        "dokuman": "belge", "arsiv": "arşiv", "program": "program", "dosya": "hepsi"}
_TUR_RE = r"(?P<tur>resim|fotograf|video|film|muzik|sarki|belge|dokuman|arsiv|program|dosya)(?:leri|lari|ler|lar|i|yi|yu)?"


def _yer(m: str) -> str:
    """"belgelere", "masaustune", "faturalar klasorune" -> klasör adı"""
    m = re.sub(r" klasor(u|une|unu|unun|unde|e)?$", "", m.strip())
    for ek in ("", "ne", "na", "ye", "ya", "nu", "ni", "yi", "yu", "de", "da", "n", "e", "a", "i", "u"):
        a = m[:-len(ek)] if ek and m.endswith(ek) else m if not ek else None
        if a in dosya._ES:
            return a
    if m == "muzige":
        return "muzik"
    b = re.sub(r"(?<=[lr])[ae]$|(?<=[aeiou])[yn][ae]$", "", m)
    return b if len(b) > 2 else m


def _klasor_yeri(s: str) -> tuple[str, str]:
    """"Masaüstünde Deneme" -> (deneme adı, yer). Yer yalnızca ek almış bir ana klasör, kesme işaretli ad ya da "... klasöründe" ise ayrılır."""
    k = s.split()
    for n in range(min(4, len(k) - 1), 0, -1):
        bas, ad = " ".join(k[:n]), " ".join(k[n:])
        if x := re.fullmatch(r"(.+?)['’](?:n?[dt][ea]|[ny]?[ea])", bas, re.I):
            return ad, x.group(1)
        d = ayar.duz(bas)
        if x := re.fullmatch(r"(.+) klasorun(?:de|e)", d):
            return ad, x.group(1)
        for ek in ("nde", "nda", "de", "da", "ne", "na", "ye", "ya", "e", "a"):
            if d.endswith(ek) and d[:-len(ek)] in dosya._ES:
                return ad, d[:-len(ek)]
        if d in ("muzige", "muzikte"):
            return ad, "muzik"
    return s, "masaüstü"


def durdur_sozu(metin: str, muzik_caliyor: bool = False) -> bool:
    """"Şarkıyı durdur", "kapat şu müziği", "müzik sussun"... Jarvis'in müziği çalarken yalnızca "dur", "kapat", "yeter" de olur."""
    m = re.sub(r" +", " ", re.sub(r"[^a-z ]+", "", ayar.duz(metin))).strip()
    if len(m.split()) > 6:
        return False
    fiil = r"\b(dur|durdur|durdursana|dursun|durdurur|kapat|kapatsana|kapansin|kapatir|kes|kessene|sustur|sus|sussun|bitir|yeter)\b"
    if re.search(r"\b(muzi[kg]\w*|sarki\w*)\b", m) and re.search(fiil, m):
        return True
    return muzik_caliyor and bool(re.fullmatch(r"(tamam |jarvis |artik |lan |hadi )*(" + fiil + r" ?)+(artik|sunu|tamam|lan|jarvis| )*", m))


def giris_sozu(metin: str) -> bool:
    """"Uyan bakalım, baba eve geldi" (Iron Man 2 girişi); yarısı da yeter."""
    return bool(re.search(r"\buyan bakalim\b|\bbaba eve geldi\b", re.sub(r"[^a-z0-9 ]+", " ", ayar.duz(metin)).replace("  ", " ")))


def coz(metin: str) -> Optional[Islem]:
    """Basit komutlar. Tanımazsa None (o zaman yapay zekâya sorulur)."""
    ham = re.sub(r"^\s*(hey |tamam,? )?[cj]arvis\b[\s,.:!]*", "", metin.strip(), flags=re.I).strip()
    if not ham and re.match(r"\s*tamam", metin, re.I):
        return Islem("uyu")
    if giris_sozu(ham) and len(ham.split()) <= 7:
        return Islem("karsila")
    if durdur_sozu(ham):
        return Islem("muzik", {"ne": "durdur"})
    m = ayar.duz(ham)
    m = re.sub(r"^(lutfen|hadi|simdi) | (lutfen|misin|musun|bakalim|hadi)$", "", m)
    m = re.sub(r"\b(aca|kapata|kisa|duzenleye|soyleye|tasiya|baslata|bula|yaza|acabilir|kapatabilir)(r|bilir)?$",
               lambda x: {"aca": "ac", "acabilir": "ac", "kapata": "kapat", "kapatabilir": "kapat", "kisa": "kis", "duzenleye": "duzenle",
                          "soyleye": "soyle", "tasiya": "tasi", "baslata": "baslat", "bula": "bul", "yaza": "yaz"}[x.group(1)] if x.group(2) or x.group(1).endswith("bilir") else x.group(0), m)
    m = re.sub(r"\bmasa ustu", "masaustu", m)
    m = re.sub(r"\b(enter|escape|esc|tab|bosluk|bosluga)(?: ?[ae])? ?bas$", r"\1 bas", m)
    m = re.sub(r"(?<=sesi )yuzde (yirmi|otuz|kirk|elli|altmis|yetmis|seksen|doksan|yuz|on)\b",
               lambda x: {"on": "10", "yirmi": "20", "otuz": "30", "kirk": "40", "elli": "50", "altmis": "60", "yetmis": "70",
                          "seksen": "80", "doksan": "90", "yuz": "100"}[x.group(1)], m)
    if not m:
        return None
    if re.fullmatch(r"(tamam jarvis|uyu|uykuya gec|beklemeye gec|gorusuruz|tamam tesekkurler|tesekkurler jarvis)", m):
        return Islem("uyu")
    if re.fullmatch(r"(saat kac|saati soyle|saat kac oldu|saat)", m):
        return Islem("saat")
    if re.fullmatch(r"(bugun )?(gunlerden ne|ayin kaci|tarih ne|tarihi soyle|hangi gun|gunlerden ne bugun|bugun gunlerden ne|ayin kaci bugun)", m):
        return Islem("tarih")
    if re.fullmatch(r"(baska )?sesini degistir|(baska|diger) sese gec|sonraki ses", m):
        return Islem("ses_degistir")
    if x := re.fullmatch(r"(bilgisayar|bilgisayarin) sesini (dinle|dinleme|dinlemeyi kapat|dinlemeyi ac|dinlemeyi birak)", m):
        return Islem("pc_sesi", {"acik": x.group(2) in ("dinle", "dinlemeyi ac")})

    if re.fullmatch(r"(bilgisayari )?kapatmayi iptal et|kapatma iptal", m):
        return Islem("kapatma_iptal")
    if x := re.fullmatch(r"(bilgisayari|pcyi|sistemi) (kapat|yeniden baslat|kilitle)", m):
        return Islem("bilgisayar", {"ne": x.group(2)})
    if m in ("ekrani kilitle", "yeniden baslat"):
        return Islem("bilgisayar", {"ne": "kilitle" if "kilitle" in m else "yeniden baslat"})

    if re.fullmatch(r"(muzigi|muzik|sarkiyi|videoyu) (durdur|duraklat|kapat|kes)", m):
        return Islem("muzik", {"ne": "durdur"})
    if re.fullmatch(r"(muzigi|muzik|sarkiyi|videoyu) (devam ettir|surdur|devam|baslat|ac|cal)", m):
        return Islem("muzik", {"ne": "devam"})
    if re.fullmatch(r"(sonraki|siradaki) (sarki|sarkiya gec|sarkiyi cal|muzik)|sarkiyi (gec|atla)", m):
        return Islem("muzik", {"ne": "sonraki"})
    if re.fullmatch(r"(onceki) (sarki|sarkiya gec|sarkiyi cal|sarkiya don|muzik)", m):
        return Islem("muzik", {"ne": "önceki"})
    if x := re.fullmatch(r"sesi? (?:duzeyini )?(?:yuzde )?(\d{1,3})(?: ?(?:e|a|ye|ya|yap|e getir|a getir|yuzde))*", m):
        if int(x.group(1)) <= 100:
            return Islem("ses_duzeyi", {"ne": "ayarla", "yuzde": int(x.group(1))})
    if re.fullmatch(r"sesi (biraz )?(yukselt|artir|arttir|ac)|ses (ac|yukselt)", m):
        return Islem("ses_duzeyi", {"ne": "yükselt"})
    if re.fullmatch(r"sesi (biraz )?(kis|azalt|dusur|alcalt)|ses kis", m):
        return Islem("ses_duzeyi", {"ne": "kıs"})
    if re.fullmatch(r"sesi (tamamen )?(kapat|kes)|sessize al", m):
        return Islem("ses_duzeyi", {"ne": "kapat"})
    if re.fullmatch(r"sesi geri ac|sessizden cikar", m):
        return Islem("ses_duzeyi", {"ne": "aç"})

    # Yazılacak ya da aranacak metin özgün haliyle alınır
    if x := re.match(r"\s*(?:şunu|bunu|şöyle)\s+yaz\b[\s,:.]*(.+)$", ham, re.I | re.S):
        return Islem("yaz", {"metin": x.group(1).strip()})
    if x := re.match(r"\s*(?:internette|internetten|google['’]?da|google['’]?dan)\s+(.+?)\s+(?:ara|arat|araştır)[.!]?$", ham, re.I):
        return Islem("internette_ara", {"metin": x.group(1)})
    if x := re.match(r"\s*(?:internette|google['’]?da)\s+(?:ara|arat)[\s,:.]+(.+)$", ham, re.I):
        return Islem("internette_ara", {"metin": x.group(1).rstrip(".")})
    if x := re.match(r"\s*(.+?)\s+klasörünün\s+(?:adını|ismini)\s+(.+?)\s+(?:yap|olarak değiştir)[.!]?$", ham, re.I):
        return Islem("ad_degistir", {"kaynak": x.group(1), "yeni": x.group(2).strip("\"“”'")})
    if x := re.match(r"\s*(.+?)\s+(?:adında|isimli|adlı)\s+(?:yeni\s+)?(?:bir\s+)?klasör\s+(?:oluştur|aç|yap)[.!]?$", ham, re.I):
        ad, yer = _klasor_yeri(x.group(1))
        return Islem("yeni_klasor", {"ad": ad, "yer": yer})

    if re.fullmatch(r"(bunu |son isi |tasimayi )?geri al", m):
        return Islem("geri_al")
    if x := re.fullmatch(r"(?P<k>.+?)(?: klasorun)?[dt][ea]ki (?:butun |tum )?" + _TUR_RE + r" (?P<h>.+?) tasi", m):
        return Islem("tasi", {"kaynak": _yer(x["k"]), "tur": _TUR[x["tur"]], "hedef": _yer(x["h"])})
    if x := re.fullmatch(r"(?P<k>.+?) klasorunu (?P<h>.+?) tasi", m):
        return Islem("tasi", {"kaynak": x["k"], "tur": "", "hedef": _yer(x["h"])})
    if x := re.fullmatch(r"(?P<k>.+?) (duzenle|toparla|topla)", m):
        y = _yer(x["k"])
        if y in dosya._ES or "klasor" in x["k"]:
            return Islem("duzenle", {"kaynak": y})
    if x := re.fullmatch(r"(?P<k>.+?) klasorunu (bul|ara|ac|goster)|(?P<k2>.+?) klasoru (nerede|bul)", m):
        return Islem("klasor_bul", {"ad": x["k"] or x["k2"]})
    if x := re.fullmatch(r"(?P<k>.+?) (dosyasini|belgesini) (bul|ara|goster)|(?P<k2>.+?) (dosyasi|belgesi) nerede", m):
        return Islem("dosya_bul", {"ad": x["k"] or x["k2"]})
    if x := re.fullmatch(r"(.+?) ac", m):
        y = _yer(x.group(1))
        if y in dosya._ES:
            return Islem("klasor_bul", {"ad": y})

    if x := re.fullmatch(r"(asagi|yukari) (kaydir|in|cik)|(?:sayfayi )(asagi|yukari) kaydir", m):
        return Islem("kaydir", {"ne": "yukarı" if (x.group(1) or x.group(3)) == "yukari" else "aşağı"})
    if x := re.fullmatch(r"(.+?) (?:tusuna |tusa )?bas", m):
        t = re.sub(r"( tusuna|(?<=enter)[ae]|(?<=escape)[ey]|(?<=esc)[ey]|(?<=tab)[ae]|(?<=bosluk)a| ?tusu)$", "", x.group(1)).strip()
        t = {"bosluga": "bosluk", "entera": "enter", "entere": "enter"}.get(t, t)
        if t in kontrol.TUSLAR:
            return Islem("tus", {"ad": t})
    if m in ("kopyala", "yapistir", "tumunu sec", "sayfayi yenile", "yeni sekme ac"):
        return Islem("tus", {"ad": {"sayfayi yenile": "yenile", "yeni sekme ac": "yeni sekme"}.get(m, m)})
    if x := re.fullmatch(r"(.+?)(?: dugmesine| tusuna| baglantisina| yazisina)? tikla", m):
        a = x.group(1)
        if a == x.group(0)[:-6]:  # "düğmesine" denmemiş: yönelme ekini at
            a = re.sub(r"(?<=[^aeiou])[ae]$|(?<=[aeiou])y[ae]$", "", a)
        return Islem("tikla", {"ad": a})

    if x := re.fullmatch(r"(.+?) (ac|baslat|calistir)", m):
        if kontrol.program_bul(x.group(1)):
            return Islem("program_ac", {"ad": x.group(1)})
    return None


EVET = {"evet", "evet evet", "evet yap", "evet eminim", "eminim", "onayliyorum", "evet onayliyorum", "evet tasi", "evet kapat", "evet tikla"}
HAYIR = re.compile(r"\b(hayir|iptal|vazgec|vazgectim|yapma|dur|istemiyorum|bosver)\b")


@dataclass
class _Onay:
    yap: Callable[[], str]
    son: float


class Yurutucu:
    """islem() söylenecek cümleyi döndürür; "" ise sessiz kalınır. Riskli iş, mikrofondan "evet" gelmeden yapılmaz."""

    def __init__(self, konusan, muzik, *, pc_sesi: Callable[[bool], None] = lambda _b: None, uyu: Callable[[], None] = lambda: None,
                 oyun_aciliyor: Callable[[], None] = lambda: None, karsila: Callable[[], None] = lambda: None, saat: Callable[[], float] = time.monotonic):
        self.konusan, self.muzik = konusan, muzik
        self._pc_sesi, self._uyu, self._oyun_aciliyor, self._karsila, self._saat = pc_sesi, uyu, oyun_aciliyor, karsila, saat
        self._onay: Optional[_Onay] = None
        self._kapanis = 0.0  # bilgisayarın kapanacağı an; o ana kadar "iptal", "vazgeç", "dur" kapatmayı durdurur

    def onay_bekliyor(self) -> bool:
        if self._onay and self._saat() > self._onay.son:
            self._onay = None
        return self._onay is not None

    def onay_cevabi(self, metin: str, mikrofon: bool, guvenli: bool = True) -> Optional[str]:
        """Onay beklenirken gelen söz. None: bu bir onay cevabı değildi (onay düşer, söz yeni komut sayılır)."""
        if not self.onay_bekliyor():
            if mikrofon and self._saat() < self._kapanis and HAYIR.search(ayar.duz(metin)):
                return self.is_kapatma_iptal()
            return None
        if not mikrofon:
            return ""  # videodaki "evet" onay sayılmaz; bekleme sürer
        m = re.sub(r"^[cj]arvis | [cj]arvis$", "", ayar.duz(metin))
        if m in EVET:
            if not guvenli:
                return "Tam duyamadım, evet mi dediniz?"
            o, self._onay = self._onay, None
            return self._calistir(o.yap)
        self._onay = None
        return "Tamam, yapmıyorum." if HAYIR.search(m) else None

    def _sor(self, soru: str, yap: Callable[[], str]) -> str:
        self._onay = _Onay(yap, self._saat() + float(ayar.oku()["onay_saniye"]) + len(soru) / 14)  # soruyu söyleme süresi de eklenir
        return soru

    @staticmethod
    def _calistir(f: Callable[[], str]) -> str:
        try:
            return f()
        except (dosya.DosyaHatasi, kontrol.KontrolHatasi) as e:
            return str(e)
        except Exception as e:
            ayar.gunluk(f"işlem hatası: {type(e).__name__}: {e}")
            return "Bunu yaparken bir sorun çıktı."

    def islem(self, i: Islem, *, mikrofon: bool = True, zeka: bool = False, guvenli: bool = True) -> str:
        self._onay = None
        if not mikrofon and i.ad not in ZARARSIZ:
            return ""
        f = getattr(self, "is_" + i.ad, None) if (i.ad in ISLEMLER or i.ad in ("uyu", "pc_sesi", "kapatma_iptal", "karsila")) else None
        if f is None:
            return ""
        if (zeka or not guvenli) and i == Islem("bilgisayar", {"ne": "kilitle"}):
            return self._sor("Bilgisayarı kilitleyeyim mi?", lambda: f(**i.d))
        if (zeka or not guvenli) and i.ad in DIKKATLI:
            soru = {"yaz": f"“{i.d.get('metin', '')[:80]}” yazayım mı?", "tus": f"{i.d.get('ad', '')} tuşuna basayım mı?",
                    "tikla": f"{i.d.get('ad', '')} düğmesine tıklayayım mı?", "yeni_klasor": f"{i.d.get('ad', '')} adında klasör açayım mı?",
                    "geri_al": "Son işi geri alayım mı?"}[i.ad]
            return self._sor(soru, lambda: f(**i.d))
        return self._calistir(lambda: f(**i.d))

    # ---- işlemler
    def is_uyu(self) -> str:
        self._uyu()
        return ""

    def is_karsila(self) -> str:
        self._karsila()
        return ""

    def is_pc_sesi(self, acik: bool) -> str:
        self._pc_sesi(acik)
        return "Artık bilgisayarın sesini de dinliyorum." if acik else "Artık yalnızca mikrofonu dinliyorum."

    def is_saat(self) -> str:
        return ses_modulu.saat_metni(time.localtime()).capitalize() + "."

    def is_tarih(self) -> str:
        return "B" + ses_modulu.tarih_metni(time.localtime())[1:] + "."

    def is_program_ac(self, ad: str) -> str:
        b = kontrol.program_bul(ad)
        if not b:
            return f"{ad} adında bir program bulamadım."
        if b[1].startswith("steam://") or "steam" in b[1].lower() or "epic" in b[1].lower():
            self._oyun_aciliyor()
        kontrol.ac(b[1])
        return f"{b[0]} açılıyor."

    def is_internette_ara(self, metin: str) -> str:
        kontrol.internette_ara(metin)
        return "Arıyorum."

    def is_muzik(self, ne: str) -> str:
        if ne == "durdur":
            if self.muzik.caliyor():
                self.muzik.kapat()
                return ""
            return "" if kontrol.medya("durdur") else "Çalan bir müzik bulamadım."
        if ne == "devam":
            if self.muzik.caliyor() and self.muzik.duraklatildi:
                self.muzik.duraklat(False)
                return ""
            if kontrol.medya("devam") or self.muzik.baslat(float(ayar.oku()["karsilama"]["muzik_yuksekligi"])):
                return ""
            return "Çalacak müzik bulamadım."
        if ne in ("sonraki", "önceki"):
            return "" if kontrol.medya(ne) else "Bunu yapabileceğim bir müzik programı açık değil."
        return ""

    def is_ses_duzeyi(self, ne: str, yuzde: Optional[int] = None) -> str:
        if ne == "ayarla" and yuzde is None or ne not in ("ayarla", "yükselt", "kıs", "kapat", "aç"):
            return ""
        d = kontrol.ses_duzeyi(ne, yuzde)
        return "" if ne == "kapat" else f"Ses yüzde {d}."

    def is_klasor_bul(self, ad: str) -> str:
        try:
            k = dosya.klasor_coz(ad)
        except dosya.DosyaHatasi:
            l = dosya.ara(ad)
            if not l:
                raise
            return f"{len(l)} benzer klasör buldum: " + ", ".join(f"{p.parent.name} içinde {p.name}" for p in l[:3]) + "."
        kontrol.ac(str(k))
        return f"{dosya.ad_goster(k)} klasörünü açıyorum."

    def is_dosya_bul(self, ad: str) -> str:
        l = dosya.ara(ad, klasor=False)
        if not l:
            return f"{ad} adında bir dosya bulamadım."
        kontrol.ac(str(l[0].parent))  # dosyanın kendisi çalıştırılmaz, bulunduğu klasör açılır
        return f"{l[0].name}, {dosya.ad_goster(l[0].parent)} klasöründe." + (f" {len(l) - 1} benzeri daha var." if len(l) > 1 else "")

    def _plan(self, p: dosya.Plan) -> str:
        def yap() -> str:
            n, h = dosya.uygula(p)
            return ("Tamam, yaptım." if n else "Yapamadım.") + (f" {h} dosya taşınamadı." if h and n else "")
        return self._sor(p.ozet + " Onaylıyor musunuz?", yap)

    def is_tasi(self, kaynak: str, hedef: str, tur: str = "") -> str:
        return self._plan(dosya.tasi_plani(kaynak, tur or None, hedef))

    def is_duzenle(self, kaynak: str) -> str:
        return self._plan(dosya.duzenle_plani(kaynak))

    def is_ad_degistir(self, kaynak: str, yeni: str) -> str:
        return self._plan(dosya.ad_plani(kaynak, yeni))

    def is_yeni_klasor(self, ad: str, yer: str = "masaüstü") -> str:
        k = dosya.yeni_klasor(ad, yer or "masaüstü")
        return f"{k.name} klasörünü {dosya.ad_goster(k.parent)} içinde oluşturdum."

    def is_geri_al(self) -> str:
        n, kalan = dosya.geri_al()
        return f"{n} öğeyi geri aldım." + (f" {kalan} tanesini alamadım." if kalan else "") if n else "Son işi geri alamadım, eski yerinde aynı adda bir şey olabilir. Yeniden geri al derseniz öncekine geçerim."

    def is_yaz(self, metin: str) -> str:
        kontrol.yaz(metin)
        return ""

    def is_tus(self, ad: str) -> str:
        kontrol.tus(ad)
        return ""

    def is_kaydir(self, ne: str) -> str:
        kontrol.kaydir(ne)
        return ""

    def is_tikla(self, ad: str) -> str:
        d = kontrol.dugme_bul(ad)

        def yap() -> str:
            kontrol.tikla(d)
            return ""
        return self._sor(f"{d.ad} düğmesine tıklayayım mı?", yap) if d.tehlikeli else yap()

    def is_bilgisayar(self, ne: str) -> str:
        ne = {"yeniden_baslat": "yeniden baslat"}.get(ne, ne)
        if ne == "kilitle":
            kontrol.bilgisayar(ne)
            return ""
        if ne not in ("kapat", "yeniden baslat"):
            return ""
        soz = "kapatıyorum" if ne == "kapat" else "yeniden başlatıyorum"

        def yap() -> str:
            kontrol.bilgisayar(ne)
            self._kapanis = self._saat() + 30
            return f"Otuz saniye içinde {soz}. Vazgeçerseniz iptal deyin."
        return self._sor(f"Bilgisayarı {soz}. Kaydedilmemiş işler kaybolur. Emin misiniz?", yap)

    def is_kapatma_iptal(self) -> str:
        self._kapanis = 0.0
        return "Kapatmayı iptal ettim." if kontrol.kapatma_iptal() else "İptal edilecek bir kapatma yok."

    def is_ses_degistir(self) -> str:
        self.konusan.sonraki()
        return ""

    def is_cevap(self, metin: str) -> str:
        return metin[:600]

    def is_yok(self) -> str:
        return ""

