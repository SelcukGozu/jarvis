"""Mikrofon, hoparlör, internet ve yapay zekâ kullanmadan çalışan testler. Kapatma hiçbir zaman gerçekten çağrılmaz."""
import json
import os
import sys
import time
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import ayar
import beyin
import dosya
import jarvis
import komutlar
import kontrol
import ses
from komutlar import Islem, coz

GERCEK_SES = kontrol.ses_duzeyi


@pytest.fixture(autouse=True)
def guvenli(monkeypatch, tmp_path):
    """Hiçbir test gerçek bilgisayara dokunamaz."""
    cagri = []
    for ad in ("bilgisayar", "ac", "yaz", "tus", "kaydir", "internette_ara", "tikla"):
        monkeypatch.setattr(kontrol, ad, lambda *a, _ad=ad: cagri.append((_ad, *a)))
    monkeypatch.setattr(kontrol, "medya", lambda ne: cagri.append(("medya", ne)) or True)
    monkeypatch.setattr(kontrol, "ses_duzeyi", lambda ne, y=None: cagri.append(("ses", ne, y)) or 50)
    monkeypatch.setattr(kontrol, "kapatma_iptal", lambda: cagri.append(("iptal",)) or True)
    monkeypatch.setattr(ayar, "VERI", tmp_path / "veri")
    monkeypatch.setattr(ayar, "DOSYA", tmp_path / "ayarlar.json")
    (tmp_path / "ayarlar.json").write_text((ayar.KOK / "ayarlar.varsayilan.json").read_text(encoding="utf-8"), encoding="utf-8")
    ev = tmp_path / "ev"
    kokler = {"masaüstü": "Desktop", "belgeler": "Documents", "indirilenler": "Downloads", "resimler": "Pictures", "müzik": "Music", "videolar": "Videos"}
    for v in kokler.values():
        (ev / v).mkdir(parents=True)
    (ev / "Desktop" / "projeler" / "jarvis").mkdir(parents=True)
    monkeypatch.setattr(dosya, "KOKLER", {k: ev / v for k, v in kokler.items()})
    monkeypatch.setattr(dosya, "KORUNAN", [ev / "Desktop" / "projeler"])
    monkeypatch.setattr(dosya, "GECMIS", tmp_path / "veri" / "gecmis.json")
    monkeypatch.setattr(kontrol, "_menu", lambda: {"discord": "D.lnk", "obs studio": "O.lnk", "steam": "Steam.lnk", "steam support center": "S.url"})
    return type("O", (), {"cagri": cagri, "ev": ev})


class SahteSes:
    def __init__(self): self.soz, self.degisti = [], 0
    def onceden(self, c): pass
    def hazirlan(self, c): pass
    def soyle(self, m): self.soz.append(m)
    def sonraki(self): self.degisti += 1


class SahteYazici:
    oyun, birakildi = False, 0
    def kart_birak(self): self.birakildi += 1
    def isit(self): pass


class SahteMuzik:
    duraklatildi = False
    def caliyor(self): return False
    def baslat(self, _y): return False
    def kapat(self): pass
    def yukseklik(self, *a): pass


class SahteBeyin:
    def __init__(self, i=None): self.i, self.sorulan, self.bosaltildi = i or Islem("yok"), [], 0
    def sor(self, m, parca=None): self.sorulan.append(m); return self.i
    def bosalt(self): self.bosaltildi += 1
    def kapat(self): self.bosaltildi += 1
    def isit(self): pass


def kur(i=None):
    haber = []
    j = jarvis.Jarvis(yazici=SahteYazici(), beyin=SahteBeyin(i), konusan=SahteSes(), muzik=SahteMuzik(), haber=haber.append)
    return j, haber


@pytest.mark.parametrize("soz,ad,d", [
    ("Saat kaç?", "saat", {}),
    ("Jarvis, saat kaç?", "saat", {}),
    ("Bugün günlerden ne?", "tarih", {}),
    ("Chrome'u aç.", "program_ac", {"ad": "chromeu"}),
    ("CS'yi aç", "program_ac", {"ad": "csyi"}),
    ("Discord'u açar mısın?", "program_ac", {"ad": "discordu"}),
    ("Müziği durdur.", "muzik", {"ne": "durdur"}),
    ("Müziği devam ettir", "muzik", {"ne": "devam"}),
    ("Sonraki şarkı", "muzik", {"ne": "sonraki"}),
    ("Sesi kıs.", "ses_duzeyi", {"ne": "kıs"}),
    ("Sesi aç", "ses_duzeyi", {"ne": "yükselt"}),
    ("Sesi yüzde 40 yap", "ses_duzeyi", {"ne": "ayarla", "yuzde": 40}),
    ("Sesi yüzde kırk yap", "ses_duzeyi", {"ne": "ayarla", "yuzde": 40}),
    ("Sesi %40 yap.", "ses_duzeyi", {"ne": "ayarla", "yuzde": 40}),
    ("Masa üstünü düzenle", "duzenle", {"kaynak": "masaustu"}),
    ("Entera bas", "tus", {"ad": "enter"}),
    ("Sesi kapat", "ses_duzeyi", {"ne": "kapat"}),
    ("İnternette İstanbul hava durumu ara.", "internette_ara", {"metin": "İstanbul hava durumu"}),
    ("Faturalar klasörünü bul", "klasor_bul", {"ad": "faturalar"}),
    ("İndirilenler'i aç", "klasor_bul", {"ad": "indirilenler"}),
    ("Özgeçmiş dosyasını bul", "dosya_bul", {"ad": "ozgecmis"}),
    ("İndirilenler'deki resimleri Resimler'e taşı.", "tasi", {"kaynak": "indirilenler", "tur": "resim", "hedef": "resimler"}),
    ("Masaüstündeki bütün videoları Videolar klasörüne taşı", "tasi", {"kaynak": "masaustu", "tur": "video", "hedef": "videolar"}),
    ("İndirilenlerdeki dosyaları masaüstüne taşı", "tasi", {"kaynak": "indirilenler", "tur": "hepsi", "hedef": "masaustu"}),
    ("Faturalar klasörünü Belgeler'e taşı", "tasi", {"kaynak": "faturalar", "tur": "", "hedef": "belgeler"}),
    ("İndirilenler klasörünü düzenle", "duzenle", {"kaynak": "indirilenler"}),
    ("Masaüstünü düzenle", "duzenle", {"kaynak": "masaustu"}),
    ("Tatil klasörünün adını Yaz Tatili yap", "ad_degistir", {"kaynak": "Tatil", "yeni": "Yaz Tatili"}),
    ("Belgeler'de Faturalar adında klasör oluştur", "yeni_klasor", {"ad": "Faturalar", "yer": "Belgeler"}),
    ("Geri al", "geri_al", {}),
    ("Şunu yaz: Merhaba Ali, nasılsın?", "yaz", {"metin": "Merhaba Ali, nasılsın?"}),
    ("Enter'a bas", "tus", {"ad": "enter"}),
    ("Boşluğa bas", "tus", {"ad": "bosluk"}),
    ("Aşağı kaydır", "kaydir", {"ne": "aşağı"}),
    ("Kaydet'e tıkla", "tikla", {"ad": "kaydet"}),
    ("Ayarlar düğmesine tıkla", "tikla", {"ad": "ayarlar"}),
    ("Bilgisayarı kapat", "bilgisayar", {"ne": "kapat"}),
    ("Bilgisayarı yeniden başlat.", "bilgisayar", {"ne": "yeniden baslat"}),
    ("Bilgisayarı kilitle", "bilgisayar", {"ne": "kilitle"}),
    ("Bilgisayar sesini dinle", "pc_sesi", {"acik": True}),
    ("Bilgisayar sesini dinleme", "pc_sesi", {"acik": False}),
    ("Sesini değiştir", "ses_degistir", {}),
    ("Tamam Jarvis.", "uyu", {}),
])
def test_komut_tanima(soz, ad, d):
    i = coz(soz)
    assert i is not None and (i.ad, i.d) == (ad, d)


@pytest.mark.parametrize("soz", ["", "Jarvis", "Dün akşam yemeğe gittik", "Bilgisayarı kapatma", "Bilgisayarı kapatmayı düşünüyorum", "Evet",
                                 "Pencereyi biraz aç", "Abim bilgisayarı kapat dedi", "Her şeyi sil"])
def test_komut_olmayan(soz):
    assert coz(soz) is None


def test_onaysiz_kapatma_yok(guvenli):
    for cevap, kapandi in [("hayır", False), ("dur bir dakika", False), ("tamam", False), ("evet mi dedin", False), ("Evet.", True), ("Evet, eminim", True)]:
        guvenli.cagri.clear()
        j, _ = kur()
        j.isle("Bilgisayarı kapat", True)
        assert guvenli.cagri == [] and "Emin misiniz" in j.konusan.soz[-1]
        j.isle(cevap, True)
        assert (("bilgisayar", "kapat") in guvenli.cagri) == kapandi, cevap


def test_onay_suresi_dolar(guvenli):
    t = [0.0]
    y = komutlar.Yurutucu(SahteSes(), SahteMuzik(), saat=lambda: t[0])
    y.islem(Islem("bilgisayar", {"ne": "kapat"}))
    t[0] = 60
    assert y.onay_cevabi("evet", True) is None and guvenli.cagri == []


def test_bilgisayar_sesindeki_evet_sayilmaz(guvenli):
    j, _ = kur()
    j.isle("Bilgisayarı kapat", True)
    j.isle("evet", False)
    assert guvenli.cagri == []
    j.isle("evet", True)
    assert guvenli.cagri == [("bilgisayar", "kapat")]


def test_guvensiz_duyulan_evet_sayilmaz(guvenli):
    j, _ = kur()
    j.isle("Bilgisayarı kapat", True)
    j.isle("evet", True, guvenli=False)
    assert guvenli.cagri == [] and j.y.onay_bekliyor()


@pytest.mark.parametrize("soz", ["Bilgisayarı kapat", "Bilgisayarı kilitle", "Şunu yaz: merhaba", "Enter'a bas", "Kaydet'e tıkla",
                                 "İndirilenler'deki resimleri Resimler'e taşı", "Geri al", "Sesini değiştir"])
def test_bilgisayar_sesi_riskli_is_yaptiramaz(guvenli, soz):
    j, _ = kur()
    j.isle(soz, False, ilk=False)
    assert guvenli.cagri == [] and not j.y.onay_bekliyor() and j.konusan.degisti == 0


@pytest.mark.parametrize("i", [Islem("yaz", {"metin": "x"}), Islem("tus", {"ad": "enter"}), Islem("tikla", {"ad": "Kaydet"}),
                               Islem("bilgisayar", {"ne": "kapat"}), Islem("yeni_klasor", {"ad": "x", "yer": ""}), Islem("geri_al")])
def test_yapay_zeka_onaysiz_riskli_is_yapamaz(guvenli, i):
    j, _ = kur(i)
    j.isle("bir şeyler yap bakalım", True)
    assert guvenli.cagri == [] and j.y.onay_bekliyor()


def test_yapay_zeka_yaniti_denetlenir():
    assert beyin.islem_yap({"islem": "komut_calistir", "ad": "x"}).ad == "yok"
    assert beyin.islem_yap({"islem": "is_yaz"}).ad == "yok"
    assert beyin.islem_yap("x").ad == "yok"
    assert beyin.islem_yap({"islem": "program_ac", "ad": ""}).ad == "yok"
    assert beyin.islem_yap({"islem": "program_ac", "ad": "Chrome", "metin": "fazla"}) == Islem("program_ac", {"ad": "Chrome"})
    for ad in komutlar.ISLEMLER:
        assert hasattr(komutlar.Yurutucu, "is_" + ad), ad


def test_basit_komut_yapay_zekaya_gitmez_ve_sure_uzar():
    j, haber = kur()
    j.isle("Saat kaç", True)
    assert j.beyin.sorulan == [] and "KOMUT" in haber


def test_anlasilmayan_soz():
    j, haber = kur()
    j.isle("akşama ne yesek acaba", True, ilk=False)
    assert j.konusan.soz == [] and haber == []
    j.isle("falan filan işte", True, ilk=True)
    assert j.konusan.soz == ["Anlayamadım."] and haber == []


def test_oyun_acarken_model_bosalir(guvenli):
    j, _ = kur()
    j.isle("CS'yi aç", True)
    time.sleep(0.2)
    assert j.beyin.bosaltildi == 1 and j.yazici.birakildi == 1 and j.yazici.oyun and guvenli.cagri == [("ac", "steam://rungameid/730")]


# ------------------------------------------------------------ dosya işleri
def dosyala(k, *adlar):
    for a in adlar:
        (k / a).parent.mkdir(parents=True, exist_ok=True)
        (k / a).write_text(a, encoding="utf-8")


def test_tasima_onay_ve_geri_alma(guvenli):
    ind, res = guvenli.ev / "Downloads", guvenli.ev / "Pictures"
    dosyala(ind, "a.jpg", "b.png", "c.pdf", "ayni.jpg")
    (res / "ayni.jpg").write_text("eski", encoding="utf-8")
    j, _ = kur()
    j.isle("İndirilenler'deki resimleri Resimler'e taşı", True)
    assert "2 resim" in j.konusan.soz[-1] and (ind / "a.jpg").exists()
    j.isle("evet", True)
    assert (res / "a.jpg").exists() and (res / "b.png").exists() and (ind / "c.pdf").exists()
    assert (res / "ayni.jpg").read_text(encoding="utf-8") == "eski" and (ind / "ayni.jpg").exists()
    j.isle("geri al", True)
    assert (ind / "a.jpg").exists() and (ind / "b.png").exists() and not (res / "a.jpg").exists()
    j.isle("geri al", True)
    assert "Geri alınacak bir şey yok" in j.konusan.soz[-1]


def test_geri_alma_ustune_yazmaz(guvenli):
    ind, res = guvenli.ev / "Downloads", guvenli.ev / "Pictures"
    dosyala(ind, "a.jpg")
    dosya.uygula(dosya.tasi_plani("indirilenler", "resim", "resimler"))
    (ind / "a.jpg").write_text("yeni", encoding="utf-8")
    assert dosya.geri_al() == (0, 1)
    assert (ind / "a.jpg").read_text(encoding="utf-8") == "yeni" and (res / "a.jpg").exists()


def test_onay_beklerken_olusan_dosyanin_ustune_yazilmaz(guvenli):
    ind, res = guvenli.ev / "Downloads", guvenli.ev / "Pictures"
    dosyala(ind, "a.jpg")
    p = dosya.tasi_plani("indirilenler", "resim", "resimler")
    (res / "a.jpg").write_text("eski", encoding="utf-8")
    assert dosya.uygula(p) == (0, 1) and (res / "a.jpg").read_text(encoding="utf-8") == "eski" and (ind / "a.jpg").exists()


def test_duzenle(guvenli):
    ind = guvenli.ev / "Downloads"
    dosyala(ind, "a.jpg", "b.pdf", "k.lnk", "yarim.crdownload", "bilinmeyen.xyz", "alt/c.jpg")
    dosya.uygula(dosya.duzenle_plani("indirilenler"))
    assert (ind / "Resimler" / "a.jpg").exists() and (ind / "Belgeler" / "b.pdf").exists()
    for a in ("k.lnk", "yarim.crdownload", "bilinmeyen.xyz", "alt/c.jpg"):
        assert (ind / a).exists()


def test_izinsiz_yerler(guvenli, tmp_path):
    (tmp_path / "disari").mkdir()
    (guvenli.ev / "Documents" / "Tatil").mkdir()
    for is_ in [lambda: dosya.ad_plani("projeler", "x"), lambda: dosya.ad_plani("jarvis", "x"), lambda: dosya.ad_plani("belgeler", "x"),
                lambda: dosya.tasi_plani("jarvis", None, "belgeler"), lambda: dosya.tasi_plani("tatil", None, "projeler"),
                lambda: dosya.ad_plani("tatil", "..\\..\\x"), lambda: dosya.ad_plani("tatil", "a/b"), lambda: dosya.ad_plani("tatil", "CON"),
                lambda: dosya.yeni_klasor("x", "projeler"), lambda: dosya.tasi_plani("disari", None, "belgeler")]:
        with pytest.raises(dosya.DosyaHatasi):
            is_()
    p = dosya.Plan("", [(str(guvenli.ev / "Documents" / "Tatil"), str(tmp_path / "disari" / "Tatil"))])
    assert dosya.uygula(p) == (0, 1)


def test_baglanti_ile_disari_cikilamaz(guvenli, tmp_path):
    disari = tmp_path / "disari"
    disari.mkdir()
    dosyala(disari, "gizli.jpg")
    import _winapi
    _winapi.CreateJunction(str(disari), str(guvenli.ev / "Documents" / "kapi"))
    assert not dosya.izinli(guvenli.ev / "Documents" / "kapi")
    assert dosya.ara("kapi") == []


def test_silme_kodu_yok():
    for ad in ("dosya.py", "kontrol.py", "komutlar.py", "beyin.py"):
        k = (ayar.KOK / ad).read_text(encoding="utf-8")
        for y in ("unlink", "rmtree", "os.remove", "rmdir", "shell=True", "os.system", "eval(", "exec("):
            assert y not in k, (ad, y)


# ------------------------------------------------------------ oyun, tuş, ses
def test_oyun_taninir():
    a = ayar.oku()
    assert kontrol._oyun_mu("cs2.exe", "", a) and kontrol._oyun_mu("x.exe", "d:\\steamapps\\common\\oyun\\x.exe", a)
    assert not kontrol._oyun_mu("losslessscaling.exe", "c:\\steamapps\\common\\lossless scaling\\losslessscaling.exe", a)
    assert not kontrol._oyun_mu("steam.exe", "c:\\steam\\steam.exe", a) and not kontrol._oyun_mu("chrome.exe", "c:\\chrome.exe", a)


def test_oyun_onde_ise_klavye_yok(monkeypatch):
    monkeypatch.setattr(kontrol, "ondeki", lambda: (1, "cs2.exe", ""))
    with pytest.raises(kontrol.KontrolHatasi):
        kontrol._izin()


@pytest.mark.parametrize("ad", ["Gönder", "Satın al", "Sil", "Öde", "Delete", "Submit order", "Siparişi onayla", "Kapat"])
def test_tehlikeli_dugme(ad):
    assert kontrol.TEHLIKELI.search(ayar.duz(ad))


def test_ses_calismazsa_eskisinde_kalinir(monkeypatch):
    k, calinan = ses.Konusan(), []
    monkeypatch.setattr(k, "cal", lambda s: calinan.append(s))
    monkeypatch.setattr(ses, "liste", lambda: [("edge:tr-TR-AhmetNeural", "A"), ("piper:bozuk.onnx", "B"), ("win:T", "T")])

    def uret(kimlik, _m):
        if "bozuk" in kimlik:
            raise RuntimeError("bozuk")
        return np.zeros(10, "float32"), 16000
    monkeypatch.setattr(ses, "uret", uret)
    assert not k.sec("piper:bozuk.onnx") and ayar.oku()["ses"] == "edge:tr-TR-AhmetNeural"
    assert k.sonraki() and ayar.oku()["ses"] == "win:T"  # bozuk olan atlanır


def test_ozel_ses_yalniz_bu_bilgisayar(monkeypatch):
    ayar.yaz(ozel_sesler=[{"ad": "dis", "adres": "http://example.com/tts?m={metin}"}])
    with pytest.raises(ses.SesHatasi):
        ses.uret("ozel:dis", "x")


def test_bozuk_ayar_dosyasinin_ustune_yazilmaz():
    ayar.DOSYA.write_text("{bozuk", encoding="utf-8")
    assert ayar.oku()["uyanik_saniye"] == 120 and not ayar.yaz(ses="x") and ayar.DOSYA.read_text(encoding="utf-8") == "{bozuk"


def test_model_baskasininsa_bosaltilmaz(monkeypatch):
    cagri = []
    monkeypatch.setattr(beyin, "_lms", lambda *a, **k: cagri.append(a))
    b = beyin.Beyin()
    b.bosalt()
    assert cagri == []
    b.bizim = True
    monkeypatch.setattr(beyin, "ceviri_acik", lambda: True)
    b.bosalt()
    assert cagri == [] and b.bizim


def test_aga_acik_sunucu_kullanilmaz(monkeypatch):
    monkeypatch.setattr(beyin, "_yuklu", lambda: [{"identifier": beyin.KIMLIK}])
    monkeypatch.setattr(beyin, "_dinleyen", lambda: False)
    monkeypatch.setattr(beyin, "LMS", ayar.KOK / "jarvis.py")
    monkeypatch.setattr(beyin, "_studyo", lambda: {1})
    with pytest.raises(beyin.BeyinKapali, match="ağdaki"):
        beyin.Beyin().sor("merhaba")


def test_oyunda_model_yuklenmez(monkeypatch):
    cagri = []
    monkeypatch.setattr(beyin, "_lms", lambda *a, **k: cagri.append(a))
    monkeypatch.setattr(beyin, "_yuklu", lambda: [])
    monkeypatch.setattr(beyin, "ceviri_acik", lambda: False)
    monkeypatch.setattr(kontrol, "oyun_acik", lambda a: True)
    monkeypatch.setattr(beyin, "LMS", ayar.KOK / "jarvis.py")
    monkeypatch.setattr(beyin, "_studyo", lambda: {1})
    with pytest.raises(beyin.BeyinKapali, match="Oyun açıkken"):
        beyin.Beyin().sor("merhaba")
    assert cagri == []


@pytest.mark.parametrize("an", ["once", "sirasinda"])
def test_yukleme_surerken_oyun_acilirsa_model_kalmaz(monkeypatch, an):
    cagri, b = [], beyin.Beyin()

    def lms(*a, **k):
        cagri.append(a[0])
        if a[0] == "load" and an == "sirasinda":
            b._iptal += 1
        return type("S", (), {"returncode": 0, "stdout": "", "stderr": ""})

    def dinleyen():
        if an == "once":
            b.bosalt()
        return True
    monkeypatch.setattr(beyin, "_lms", lms)
    monkeypatch.setattr(beyin, "_yuklu", lambda: [])
    monkeypatch.setattr(beyin, "_dinleyen", dinleyen)
    monkeypatch.setattr(beyin, "_studyo", lambda: {1})
    monkeypatch.setattr(beyin, "ceviri_acik", lambda: False)
    monkeypatch.setattr(beyin, "LMS", ayar.KOK / "jarvis.py")
    monkeypatch.setattr(kontrol, "oyun_acik", lambda a: False)
    monkeypatch.setattr(kontrol, "magaza_onde", lambda a: False)
    with pytest.raises(beyin.BeyinKapali):
        b.sor("merhaba")
    assert cagri == ([] if an == "once" else ["load", "unload"]) and not b.bizim
    b._sira.close()


def test_coken_programdan_kalan_studyo_sahiplenilir(monkeypatch):
    monkeypatch.setattr(beyin, "LMS", ayar.KOK / "jarvis.py")
    monkeypatch.setattr(beyin, "_studyo", lambda: {1})
    monkeypatch.setattr(beyin, "_yuklu", lambda: [{"identifier": beyin.KIMLIK}])
    monkeypatch.setattr(beyin, "_dinleyen", lambda: True)
    monkeypatch.setattr(beyin, "_hizmet", lambda: "12 345")
    for isaret, bizim in (("", False), ("99 1", False), ("12 345", True)):
        beyin._isaret_yaz(isaret)
        b = beyin.Beyin()
        b._hazirla()
        assert b._studyo_bizim == bizim
        b._sira.close()


def test_konusma_sureyi_uzatmaz_komut_uzatir():
    j, haber = kur()
    j.son = 0.0
    j.isle("akşama ne yesek acaba", True, ilk=False)
    j.isle("Saat kaç", False)
    assert j.son == 0.0 and haber == []
    j.isle("Saat kaç", True)
    assert j.son > 0 and haber == ["KOMUT"]


def test_sorudan_once_soylenen_evet_sayilmaz(guvenli):
    j, _ = kur()
    once = time.monotonic()
    time.sleep(0.02)
    j.isle("Bilgisayarı kapat", True)
    j.yazici.cevir = lambda d, guclu=False: ("Evet.", True, True)
    j.soz(np.zeros(10), True, once)
    assert guvenli.cagri == [] and j.y.onay_bekliyor()
    time.sleep(0.02)
    j.soz(np.zeros(10), True, time.monotonic())
    assert guvenli.cagri == [("bilgisayar", "kapat")]


@pytest.mark.parametrize("soz", ["Enter'a bas", "Şunu yaz: merhaba", "Geri al", "Bilgisayarı kilitle"])
def test_net_duyulmayan_riskli_komut_sorulur(guvenli, soz):
    j, _ = kur()
    j.isle(soz, True, guvenli=False)
    assert guvenli.cagri == [] and j.y.onay_bekliyor()


@pytest.mark.parametrize("soz", ["İptal", "Vazgeçtim", "Dur", "Kapatmayı iptal et"])
def test_kapatma_kisa_sozle_iptal_edilir(guvenli, soz):
    j, _ = kur()
    j.isle("Bilgisayarı kapat", True)
    j.isle("evet", True)
    j.isle(soz, True)
    assert guvenli.cagri == [("bilgisayar", "kapat"), ("iptal",)]


@pytest.mark.parametrize("soz,ad,yer", [
    ("Masaüstünde Deneme adında klasör oluştur", "Deneme", "masaustu"), ("Masaüstüne Deneme adında klasör oluştur", "Deneme", "masaustu"),
    ("Hafta Sonu adında klasör oluştur", "Hafta Sonu", "masaüstü"), ("Müzik Arşivi adında klasör oluştur", "Müzik Arşivi", "masaüstü"),
    ("Faturalar klasöründe Ocak adında klasör oluştur", "Ocak", "faturalar"), ("Belgelere Yeni İşler adında bir klasör aç", "Yeni İşler", "belgeler")])
def test_klasor_yeri(soz, ad, yer):
    assert coz(soz) == Islem("yeni_klasor", {"ad": ad, "yer": yer})


def test_duzeltilen_sozler():
    assert coz("Tamam Jarvis, bilgisayarı kapat") == Islem("bilgisayar", {"ne": "kapat"})
    assert coz("Tamam Jarvis.") == Islem("uyu") and coz("Tamam, Jarvis") == Islem("uyu")


def test_oyunu_ac_baska_program_acmaz(monkeypatch):
    monkeypatch.setattr(kontrol, "_menu", lambda: {"oyun ceviri": "O.lnk"})
    assert coz("Oyunu aç") is None and coz("Oyun Çeviri'yi aç").ad == "program_ac"


def test_geri_alma_tikanmaz(guvenli):
    ind, res = guvenli.ev / "Downloads", guvenli.ev / "Pictures"
    dosyala(ind, "a.jpg")
    dosya.uygula(dosya.tasi_plani("indirilenler", "resim", "resimler"))
    dosyala(ind, "b.jpg")
    dosya.uygula(dosya.tasi_plani("indirilenler", "resim", "resimler"))
    (ind / "b.jpg").write_text("yeni", encoding="utf-8")
    assert dosya.geri_al() == (0, 1) and dosya.geri_al() == (1, 0) and (ind / "a.jpg").exists()


def test_sesi_ac_sessizi_kaldirir(monkeypatch):
    sessiz = []
    v = type("V", (), {"GetMasterVolumeLevelScalar": lambda s: 0.5, "SetMasterVolumeLevelScalar": lambda s, x, y: None, "SetMute": lambda s, x, y: sessiz.append(x)})()
    monkeypatch.setattr(kontrol, "_duzey", lambda: v)
    GERCEK_SES("yükselt")
    GERCEK_SES("kıs")
    assert sessiz == [0]


@pytest.mark.parametrize("yol", ["c:\\program files (x86)\\epic games\\launcher\\x\\epicwebhelper.exe", "c:\\program files\\rockstar games\\launcher\\launcher.exe"])
def test_baslatici_oyun_sayilmaz(yol):
    assert not kontrol._oyun_mu(yol.split("\\")[-1], yol, ayar.oku())


@pytest.mark.parametrize("ad", ["Evet", "Yes", "Tamam", "OK", "Kaydetme", "Don't Save", "Yükle", "Run", "Discard"])
def test_onay_kutusu_dugmesi_sorulur(ad):
    assert kontrol.TEHLIKELI.search(ayar.duz(ad))


def test_kaydet_dugmesi_sorulmaz():
    assert not kontrol.TEHLIKELI.search(ayar.duz("Kaydet"))


def test_sure_dolunca_kapanir(monkeypatch):
    import queue
    ayar.yaz(bosaltma_saniye=1)
    j, _ = kur()
    k = queue.Queue()
    k.put(("S", b"SESLER"))
    monkeypatch.setattr(ses, "liste_yaz", lambda: None)
    t = time.monotonic()
    j.calis(k)
    assert 1 <= time.monotonic() - t < 5 and j.beyin.bosaltildi == 1


@pytest.mark.parametrize("bizim,ceviri,yuklu,pencere,kapanir", [
    (True, False, [], False, True), (False, False, [], False, False), (True, True, [], False, False),
    (True, False, [{"identifier": "baska"}], False, False), (True, False, None, False, False), (True, False, [], True, False)])
def test_lm_studio_yalniz_jarvis_actiysa_kapanir(monkeypatch, bizim, ceviri, yuklu, pencere, kapanir):
    cagri = []
    monkeypatch.setattr(beyin, "_lms", lambda *a, **k: cagri.append(a))
    monkeypatch.setattr(beyin, "ceviri_acik", lambda: ceviri)
    monkeypatch.setattr(beyin, "_yuklu", lambda: yuklu)
    monkeypatch.setattr(beyin, "_studyo", lambda: {1})
    monkeypatch.setattr(beyin, "_penceresi_var", lambda p: pencere)
    monkeypatch.setattr(beyin, "_hizmeti_kapat", lambda: cagri.append("kapat"))
    b = beyin.Beyin()
    b._studyo_bizim = bizim
    ayar.yaz(hizmet_acik_kalsin=True)
    b.kapat()
    assert "kapat" not in cagri  # ayar açıkken hizmet hiç kapatılmaz
    ayar.yaz(hizmet_acik_kalsin=False)
    b.kapat()
    assert ("kapat" in cagri) == kapanir


@pytest.mark.parametrize("soz,ilk,cevap", [
    ("Dün akşam annemlere gittik.", False, False), ("Dün akşam annemlere gittik.", True, True),
    ("Türkiye'nin başkenti neresi?", False, True), ("Bir fıkra anlat", False, True)])
def test_sohbete_karismaz(soz, ilk, cevap):
    j, haber = kur(Islem("cevap", {"metin": "Peki."}))
    j.isle(soz, True, ilk=ilk)
    assert (j.konusan.soz == ["Peki."]) == cevap and ("KOMUT" in haber) == cevap


@pytest.mark.parametrize("soz,olur", [("Uyan bakalım, baba eve geldi.", True), ("Uyan bakalım. Baba eve geldi!", True), ("Uyan bakalım", True),
                                      ("Babam eve geldi mi?", False), ("Hadi uyan artık", False)])
def test_giris_sozu(soz, olur):
    j, haber = kur()
    sayac = []
    j._karsila = lambda: sayac.append(1)
    j.yazici.cevir = lambda d, guclu=False: (soz, True, True)
    j.giris(np.zeros(10))
    time.sleep(0.05)
    assert bool(sayac) == olur and haber == (["KARSILANDI"] if olur else []) and j.beyin.sorulan == []
    assert (coz(soz) == Islem("karsila")) == olur


def test_giris_beklerken_komut_calismaz(guvenli):
    j, haber = kur()
    j.yazici.cevir = lambda d, guclu=False: ("Chrome'u aç", True, True)
    j.giris(np.zeros(10))
    assert guvenli.cagri == [] and haber == [] and j.konusan.soz == []


def test_bilgisayar_sesi_giris_yaptiramaz():
    j, _ = kur()
    sayac = []
    j._karsila = lambda: sayac.append(1)
    j.isle("Uyan bakalım, baba eve geldi", False)
    assert sayac == []


def test_karsilama_metni():
    t = time.strptime("2027-10-29 09:05", "%Y-%m-%d %H:%M")
    assert ses.karsilama_metni(t, "efendim") == "Hoş geldiniz efendim. Saat 9.05, bugün 29 Ekim Cuma. Bugün Cumhuriyet Bayramı."


def test_biten_cumleler_soylenecek_cumlelerle_ayni():
    metin = 'Bir gün Temel "kitap" almış. Dursun sormuş: Ne o? Evet. Sonra ikisi de gülmüş.'
    tam = json.dumps({"islem": "cevap", "metin": metin}, ensure_ascii=False)
    gelen = []
    for n in range(len(tam) + 1):
        l = beyin.bitmis_cumleler(tam[:n])
        assert l[:len(gelen)] == gelen  # verilmiş cümle sonradan değişmez
        gelen = l if len(l) > len(gelen) else gelen
    assert gelen == ayar.cumleler(metin)[:-1] and " ".join(ayar.cumleler(metin)) == metin
    assert beyin.bitmis_cumleler('{"islem":"yaz","metin":"Bir. İki. Üç."') == []


def test_cumleler_sirayla_ve_bir_kez_uretilir(monkeypatch):
    uretilen, calinan, sus = [], [], []
    monkeypatch.setattr(ses, "uret", lambda k, m: (uretilen.append(m), time.sleep(0.1 if "Birinci" in m else 0), (np.full(5, len(m), "float32"), 16000))[2])

    class Cikis:
        def __init__(self, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def write(self, d): calinan.append(float(d[0, 0]))
    monkeypatch.setattr(ses.sd, "OutputStream", Cikis)
    monkeypatch.setattr(ses, "SESSIZ", False)
    k = ses.Konusan(sus.append)
    k.hazirlan("Birinci cümle burada.")
    k.soyle("Birinci cümle burada. İkinci cümle de burada. Üçüncü.")
    assert sorted(uretilen) == ["Birinci cümle burada.", "Üçüncü.", "İkinci cümle de burada."] and calinan == [21.0, 23.0, 7.0] and sus == [True, False]


def test_bionic_taninir(monkeypatch):
    p = type("P", (), {"pid": 7, "info": {"name": "Bionic.exe", "cmdline": ["Bionic.exe", "--run-as-service"], "create_time": 5.0}})()
    monkeypatch.setattr(beyin.psutil, "process_iter", lambda *a: [p])
    assert beyin._studyo() == {7} and beyin._hizmet() == "7 5"


@pytest.mark.parametrize("soz,her_zaman,calarken", [
    ("Şarkıyı durdur", True, True), ("Kapat şu müziği!", True, True), ("Müzik sussun artık", True, True), ("Şarkı dursun", True, True),
    ("Dur.", False, True), ("Kapat.", False, True), ("Yeter, kapat!", False, True), ("Tamam yeter", False, True),
    ("Müziği kapatma", False, False), ("Bilgisayarı kapat", False, False), ("Kapıyı kapat", False, False), ("Bu şarkı çok güzel", False, False)])
def test_durdur_sozu(soz, her_zaman, calarken):
    assert komutlar.durdur_sozu(soz) == her_zaman and komutlar.durdur_sozu(soz, True) == calarken
    assert (coz(soz) == Islem("muzik", {"ne": "durdur"})) == her_zaman


def test_muzik_calarken_yalniz_durdurulur(guvenli):
    j, _ = kur()
    kapandi = []
    j.muzik = type("M", (), {"caliyor": lambda s: not kapandi, "kapat": lambda s: kapandi.append(1)})()
    for soz, n in (("Chrome'u aç", 0), ("Uyan bakalım", 0), ("Dur", 1)):
        j.yazici.cevir = lambda d, guclu=False: (soz, True, True)
        j.giris(np.zeros(10))
        assert len(kapandi) == n
    assert guvenli.cagri == [] and j.karsilama is None


def test_muzik_suresi_kesin_sinirli():
    m = ses.Muzik()
    m._d = type("D", (), {"read": lambda s, n, **k: np.ones((n, 2), "float32")})()
    m._kalan, m._hedef = 5000, 0.5
    with pytest.raises(ses.sd.CallbackStop):
        for i in range(10):
            m._doldur(np.zeros((2048, 2), "float32"), 2048, None, None)
    assert i == 2


def test_karsilama_20_saniye():
    assert json.loads((ayar.KOK / "ayarlar.varsayilan.json").read_text(encoding="utf-8"))["karsilama"]["muzik_suresi_sn"] == 20


# ---- kurulum: yapay zekâ adımı ----
MODEL = "google/gemma-4-12b-qat"


@pytest.fixture
def kurulum_(tmp_path, monkeypatch):
    """Sahte LM Studio: hiçbir şey indirilmez, kurulmaz. `olay` yapılanları tutar."""
    import kurulum
    (tmp_path / "ayarlar.json").write_text("{}", "utf-8")
    monkeypatch.setattr(kurulum, "KOK", tmp_path)
    monkeypatch.setattr(kurulum, "LMS", tmp_path / "lms.exe")
    monkeypatch.setattr(kurulum.time, "sleep", lambda _s: None)
    monkeypatch.setattr(kurulum, "_studyo_yolu", lambda: None)
    kurulum.olay, kurulum.modeller, kurulum.yanit = [], [], True

    def lms(*a, sure=60, ilerleme=""):
        kurulum.olay.append(a[0])
        if a[0] == "get":
            kurulum.modeller = [*(kurulum.modeller or []), a[1]]
        return "bağlanamadı" if kurulum.modeller is None else json.dumps([{"modelKey": m} for m in kurulum.modeller])

    monkeypatch.setattr(kurulum, "_lms", lms)
    monkeypatch.setattr(kurulum, "sor", lambda *a: kurulum.olay.append("sor") or kurulum.yanit)
    monkeypatch.setattr(kurulum, "studyoyu_kur", lambda: kurulum.olay.append("kur") or kurulum.LMS.touch())
    monkeypatch.setattr(kurulum.shutil, "disk_usage", lambda _y: type("D", (), {"free": 50e9}))
    return kurulum


def test_kurulum_model_varsa_sormaz_indirmez(kurulum_):
    kurulum_.LMS.touch()
    kurulum_.modeller = [MODEL]
    kurulum_.yapay_zeka(False)
    assert kurulum_.olay == ["ls"]


def test_kurulum_studyo_var_model_yoksa_yalniz_modeli_indirir(kurulum_):
    kurulum_.LMS.touch()
    kurulum_.yapay_zeka(False)
    assert "kur" not in kurulum_.olay and kurulum_.olay.count("get") == 1


def test_kurulum_ikisi_de_yoksa_ikisini_de_kurar(kurulum_, capsys):
    kurulum_.yapay_zeka(False)
    assert kurulum_.olay.index("sor") < kurulum_.olay.index("kur") < kurulum_.olay.index("get")
    assert "modeli: kuruldu" in capsys.readouterr().out


def test_kurulum_istenmezse_bir_sey_kurmaz(kurulum_):
    kurulum_.yanit = False
    kurulum_.yapay_zeka(False)
    assert kurulum_.olay == ["sor"]


def test_kurulum_studyo_yanit_vermezse_indirmez(kurulum_, capsys):
    kurulum_.LMS.touch()
    kurulum_.modeller = None
    kurulum_.yapay_zeka(False)
    assert kurulum_.olay == ["ls"] and "yanıt vermedi" in capsys.readouterr().out
