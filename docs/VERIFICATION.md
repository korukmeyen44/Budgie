# Doğrulama kaydı — 2 Kasım 2026

Kullanıcı hikâyesi: giriş → hesap oluştur → dosya önizle → aktar → raporu incele → sınıflandır → fişi aynı işleme bağla → dışa aktar.

## Yerelde doğrulananlar

- SQLite üzerinde 13 test başarılı: davet/oturum, kullanıcı izolasyonu, dosya boyutu sınırı, hatalı dosyada atomik ret, para yönü, iade sınıflandırması, aktarım tekrarı/geri alma, fiş erişimi, ZIP dışa aktarımı, hesap silme, giriş hız sınırı, CORS ve üretim yapılandırması.
- Gerçek VakıfBank dosyası: 199 hareket, 199 ayrı parmak izi; ayrıştırma hatası ve dosya içi bakiye farkı yok. İzole geçici veritabanındaki API aktarımı ve ikinci yüklemede sıfır yeni kayıt doğrulandı. Gerçek dosya ve test veritabanı depoya alınmadı.
- Tarayıcı: sentetik kullanıcı ve CSV ile hesap oluşturma, önizleme, onay, rapor, gider sınıflandırması, mevcut kayda fiş yükleme ve ZIP indirme başarılı. Fiş eklenince işlem adedi artmadı. Konsolda hata görülmedi.
- 390 piksel mobil görünüm: genel sayfada yatay taşma yok; menü kendi alanında kaydırılır.
- Node sözdizimi kontrolleri ve statik paketleme kontrolü.
- Üretim bağımlılıkları tam sürümlere sabitlendi. `pip-audit` taraması güncellenmiş kilitte bilinen açık bildirmedi. Bu sonuç tarama tarihine ve kullanılan danışma veritabanına bağlıdır.

## Canlı ortamda henüz doğrulanmayanlar

- Supabase PostgreSQL, schema erişimi ve private Storage bağlantıları.
- Render'da yeniden başlatma sonrası kalıcılık ve gerçek CORS origin'i.
- GitHub Pages Actions yayını ve gerçek API_URL yapılandırması.
- Üretim yedeğini ayrı projede geri yükleme.
- Gerçek Android cihazda kurulum/kamera seçimi.

Yerel Docker motoru kullanılamadığı için PostgreSQL testi bu bilgisayarda çalıştırılamadı. GitHub Actions PostgreSQL 17 test işi hazırdır; push sonrası sonucu ayrıca kontrol edilmeli. Yerel SQLite başarısı PostgreSQL veya canlı bağlantı başarısı olarak sunulmaz.

Kullanıcının seçimiyle mevcut Supabase kuruluşunda proje oluşturulmadı ve mevcut proje değiştirilmedi. Yeni kuruluşta kurulum için DEPLOYMENT.md adımları izlenecek.
