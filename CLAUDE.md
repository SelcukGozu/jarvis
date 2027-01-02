# Jarvis

Windows'a girince "Uyan bakalım, baba eve geldi" sözüyle müzik çalıp günü söyleyen, "Jarvis" denince sesli komutları yapan asistan.
Pencere yok; görev çubuğunda simge ve sağ tık menüsü var (mavi: bekliyor, yeşil: dinliyor, gri: duraklatıldı, kırmızı: sorun).

## Nasıl çalışır
- `JarvisKulak.exe` (kaynak: `kaynak\JarvisKulak.cs`, derleme: `kaynak\derle.bat`, önce programı kapat): sürekli açık kalan küçük
  dinleyici. "Jarvis" sözünü 5 örneğe benzerlikle tanır (`sesim.bin`, ses kaydı değil). `--acilis` ile açılırsa 10 dakika giriş sözünü bekler.
- `jarvis.py`: asıl program. Dinleyici açar, sözleri boru hattından alır; 5 dakika sessizlikte modelleriyle birlikte kapanır.
- `komutlar.py`: basit komutlar (yapay zekâsız), onay isteme. Yeni komut: `coz` + `is_<ad>` + `ISLEMLER` + `beyin.YONERGE`.
- `beyin.py`: LM Studio (Gemma 4 12B, kimliği `jarvis-beyin`), yalnızca 127.0.0.1. `dosya.py`: dosya işleri. `kontrol.py`: fare, klavye, program.
- `ses.py`: sesler ve müzik. `ayarlar.json`: süreler, sesler, programlar. `dinleyici.txt`: mikrofon, bilgisayar sesi.
- Testler: `.venv\Scripts\python -m pytest testler -q`. Sessiz deneme: `JARVIS_SESSIZ=1` ve `JarvisKulak.exe --deneme <ham ses> <özet> <günlük> [giris]`.

- Kurulum paketi: `paket\paketle.py <python-3.12.10-embed zip>` → `paket\cikti\Jarvis-Kurulum-<sürüm>.exe`. `paket\acici.cs` açar, `kurulum.py` kitaplık ve
  modelleri indirir, dener, LM Studio ve Gemma kurulu mu bakar (eksikse sorup kurar), kısayol ve açılış kaydı yapar (`%LOCALAPPDATA%\Jarvis`). Sürüm `JarvisKulak.cs` içindeki `AssemblyVersion`. Sınama: `<exe> <klasör> --sessiz`.
- GitHub: https://github.com/SelcukGozu/jarvis (herkese açık, kullanıcı istedi 02.01.2027). Yalnız kullanıcı isteyince yüklenir. Müzik, `sesim.bin`, `ayarlar.json`, modeller yüklenmez.

## Ses ekleme
- Piper: `.onnx` ve `.onnx.json` dosyalarını `sesler` klasörüne koy, menüden "Listeyi yenile".
- Windows'a kurulan Türkçe sesler kendiliğinden gelir.
- Başka program, `ayarlar.json` > `ozel_sesler`: `{"ad": "X", "komut": ["C:\\x.exe", "--out", "{dosya}", "{metin}"]}` ya da
  `{"ad": "X", "adres": "http://127.0.0.1:5000/tts", "govde": {"text": "{metin}"}}`. Yalnızca bu bilgisayardaki adresler kabul edilir.

## Kararlar
- Giriş (Iron Man 2): sözü KULLANICI söyler, Jarvis müzik ve günün bilgisiyle ("Hoş geldiniz efendim", saat, tarih, özel gün) karşılar. "Açılış töreni" gibi laf yok.
  Beklerken başka söz işlenmez, yapay zekâ yüklenmez. Sonradan "Jarvis" deyip aynı söz söylenirse de çalışır.
- Kullanıcı seçti: komuttan sonra 2 dakika "Jarvis" demeden dinler, 5 dakikada bütün modeller boşalır; oyun, Steam, EA, Epic açılınca
  yapay zekâ modeli hemen boşalır; bilgisayar sesini dinleme ayarı var ve kapalı gelir; sesler değiştirilebilir.
- Silme yok, üstüne yazma yok. Taşıma, düzenleme, kapatma ve tehlikeli düğmeler mikrofondan "evet" ister. `projeler` klasörüne dokunmaz.
- Oyun öndeyken fare ve klavye kapalı (hile koruması). Yapay zekâ yalnızca `ISLEMLER` listesinden seçebilir.
- `oyun-ceviri` açıkken modele ve sunucuya dokunulmaz (aynı modeli kullanıyor).
- Yazıya çevirme `whisper-turbo` ile ekran kartında (0,2 sn, 1 GB). Oyun ya da mağaza açıkken işlemcide iki aşamalı: `whisper-small`, sonra `whisper-turbo`.
- Hız için "Jarvis" denince yapay zekâ modeli ve sık cümlelerin sesi önceden hazırlanır (o an ekran kartında 9-10 GB dolar).
- Uyanık kalma ve kapanma süresini yalnızca mikrofondan gelen komut uzatır, sohbet uzatmaz. Sonraki sözlerde soru ya da istek değilse yapay zekâ cevabı söylenmez.
- Net duyulmayan riskli komut (yazma, tuş, tıklama, geri alma, kilitleme) da "evet" ister. Kapatma 30 saniye bekler; "iptal", "vazgeç", "dur" durdurur.
- `lms` çıktısı boruya değil dosyaya alınır (boru 20 saniye bekletiyordu). Çıkış `TerminateProcess` ile (ekran kartı kitaplığı çıkışta çöküyordu).
- Karşılama müziği 20 saniye (kullanıcı seçti), süre çalma kodunda da kesin sınırlı. Jarvis'in müziği çalarken "Jarvis" demeden "dur", "kapat",
  "yeter" yeter; simgeye sol tık ya da menüden "Müziği durdur" da susturur.
- LM Studio penceresiz çalışır. Kullanıcı seçti (02.01.2027): model 5 dakikada boşalır ama arka plan hizmeti açık kalır (bellek kullanır, ekran kartını
  doldurmaz). `ayarlar.json` > `hizmet_acik_kalsin: false` yapılırsa Jarvis'in açtığı hizmet de kapanır; penceresi, başka modeli ya da `oyun-ceviri` varsa dokunmaz.
- Açılış kaydını Claude uygulamasının içinden yazma; Windows görmeyebilir. Simge menüsünden ya da Terminal panelinden yapılır.
- Uyanma modeli ve Piper sesi CC BY-NC-SA lisanslı: ticari kullanım yok.

- LM Studio hizmeti `LM Studio.exe` ya da `Bionic.exe` (aynı firma) olarak açılabilir; ikisi de tanınır ve Jarvis açtıysa kapatılır.
- Hız (Fable ölçtü, 02.01.2027): cevap cümle cümle seslendirilir, JSON tek satır, yükleme sonrası ısıtma, `--parallel 1` (560 MB az). İşe yaramayanlar:
  şemayı sadeleştirmek, bağlamı küçültmek, taslak model. Sessizlik eşiği (0,6 sn) kullanıcının sesi denenmeden düşürülmez.

## Durum (02.01.2027)
- Yazıldı; 174 otomatik test geçiyor. Fable denetledi (14 bulgu), Opus düzeltti. Üretilmiş sesle baştan sona denendi.
- Süre (söz bittikten sonra): basit komut 0,2-0,3 sn; serbest soru yaklaşık 2 sn (kısa cevap hazırsa) - 4 sn (uzun cevap); model kapalıyken
  ilk soru 7-10 sn (hizmet açık; ayar kapatılırsa 11-14 sn). Yapay zekâ doğruluğu 20/20 cümle.
- Kurulum 1.1.0: LM Studio ve modeli de kurar. Bu iki kurulum temiz bilgisayarda denenmedi (burada zaten kurulu; denetim ve indirme denendi).
- HENÜZ DENENMEDİ: kullanıcının kendi sesi, 15 dakika video açıkken yanlış uyanma, gerçek oyunla boşaltma, oturum açılışı.
