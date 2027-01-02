# Jarvis

Windows için Türkçe sesli asistan. "Jarvis" deyince uyanır, söylediğini yapar. Pencere yoktur; görev çubuğunda küçük bir simge durur.

## Kurulum
Gerekenler: Windows 11 (64 bit), mikrofon, 7 GB boş disk (yapay zekâyla 18 GB). Tavsiye edilen: NVIDIA ekran kartı; serbest sorular için 16 GB bellekli kart.

1. Releases sayfasından `Jarvis-Kurulum-….exe` dosyasını indirip aç. Windows uyarırsa **Ek bilgi → Yine de çalıştır**.
2. **Kur**a bas. NVIDIA kartta yaklaşık 4 GB iner; yarıda kalırsa yeniden açınca sürer.
3. Görev çubuğundaki simgeye sağ tıkla, **Sesimi öğret**i seç, 5 kez "Jarvis" de.
4. Karşılama müziği için simge menüsünden **Müzik klasörünü aç**ı seç, bir şarkı koy.

Soru sormak ve serbest konuşmak için [LM Studio](https://lmstudio.ai) ve Gemma 4 12B modeli gerekir. Kurulum ikisinin de kurulu olup olmadığına bakar; eksik olanı sorup kendisi kurar (yaklaşık 8 GB). "Şimdi değil" dersen basit komutlar çalışır, kurulumu sonra yeniden açabilirsin. LM Studio kendi [kullanım koşullarına](https://lmstudio.ai/terms) bağlıdır.

Kaldırmak için `%LOCALAPPDATA%\Jarvis` içindeki `kaldir.bat` dosyasını aç, sonra klasörü sil.

## Kullanım
- **Bilgisayar açılınca:** "Uyan bakalım, baba eve geldi" de. Müzik çalar, Jarvis saati ve günü söyler.
- **Komut:** "Jarvis" de, kısa sesi bekle, komutu söyle. Sonraki 2 dakika yeniden "Jarvis" demen gerekmez.
- **Örnekler:** "Chrome'u aç", "Saat kaç", "Sesi kıs", "Müziği durdur", "Faturalar klasörünü bul", "İndirilenler'deki resimleri Resimler'e taşı", "Geri al", "Bilgisayarı kapat", "Türkiye'nin başkenti neresi?"
- **Müziği susturmak:** çalarken "dur" de ya da simgeye tıkla.
- Ses, mikrofon ve bilgisayar sesini dinleme ayarı simgenin sağ tık menüsündedir. Program listesi ve süreler `ayarlar.json` dosyasındadır.

## Güvenlik ve gizlilik
- Mikrofon sesi kaydedilmez ve bilgisayardan çıkmaz. Ahmet ya da Emel sesi seçiliyken Jarvis'in söyleyeceği cümleler Microsoft'a gider; aramalar Google'da açılır.
- Dosya silmez, üstüne yazmaz. Taşıma, kapatma ve tehlikeli düğmeler "evet" ister. Oyun öndeyken fare ve klavyeyi kullanmaz.

## Lisans notu
Uyanma modeli [openWakeWord](https://github.com/dscripka/openWakeWord) projesindendir, dönüştürülmüştür (CC BY-NC-SA 4.0). Piper `tr_TR-dfki-medium` sesi de CC BY-NC-SA 4.0 lisanslıdır. Ticari kullanım yasaktır.
