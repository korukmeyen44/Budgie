# Doğrulama kaydı — 2 Kasım 2026

Son görselleştirme incelemesi: [bulgular, düzeltme nedenleri ve 52 test sonucu](ANALYTICS_REVIEW.md). Aşağıdaki kayıtlar önceki adımların tarihsel doğrulamalarını da içerir.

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

## Önceki OCR sürümü (tarihsel kayıt; kaldırıldı)

- Güncel paket: 17 backend testi, 5 fiş ayrıştırıcı testi başarılı.
- Gerçek Tesseract.js 7.0.0 motoru ve tur+eng modelleriyle sentetik fişten işletme/tarih/toplam çıkarımı smoke testi başarılı.
- Tarayıcıda aynı kaynakta sunulan Web Worker/WASM/dil dosyalarıyla fotoğraf okundu. İşletme `ORNEK MARKET`, tarih `2026-11-02`, toplam `250,50 TL` forma doldu. KDV ve para üstü toplamla karıştırılmadı.
- Eşleştirme kontrolü ve kullanıcı onayından sonra gider listesinde tek yeni işlem ve bağlı fiş görüldü. Browser konsolunda OCR hatası görülmedi.
- Sunucu testlerinde tekrar istek aynı gideri döndürdü; aynı görselin yeni istekle tekrar kaydı reddedildi; mevcut banka hareketine bağlama işlem adedini artırmadı. Başka kullanıcı, kart borcu ve dosya saklama hatası durumları doğrulandı.
- `npm audit --omit=dev --audit-level=high`: 0 güvenlik açığı bildirildi. Paketleme OCR asset hash listesini doğrulayarak tamamlandı.
- Gerçek, bulanık Türkçe fişler ve Android cihaz performansı henüz ölçülmedi. Canlı Supabase/PostgreSQL/Render bağlantısı bu ekleme için de ayrıca doğrulanmalı.

## Önceki sürümde eğitimsiz kalite iyileştirmesi (tarihsel kayıt)

- 15 Node testi: toplam/KDV ayrımı, iki haneli yıl, sayısal karakter düzeltme, işletme filtreleme, koordinatla toplam eşleştirme, düşük güvenli alanlar, iki okuma anlaşmazlığı, kırpma, sentetik eğiklik ve uyarlanabilir eşikleme.
- 17 arka uç testi ve gerçek Tesseract smoke testi başarılı.
- Tarayıcıda kenarlık eklenmiş ve 90° çevrilmiş sentetik fotoğraf, yön ve kırpma kontrolleriyle düzeltildi. Zor fiş seçeneğiyle iki okuma yapıldı; işletme, tarih ve 250,50 TL toplam doğru doldu. Konsolda OCR hatası yoktu.
- Bu sonuç, kullanıcının internette bulduğu iki gerçek görsel için doğruluk kanıtı değildir; bu görseller paylaşılmadı. Gerçek fişlerde alan doğruluğu/düzeltme süresi ayrıca ölçülmeli.


## PaddleOCR geçişi — güncel yerel sürüm

- Tesseract.js bağımlılıkları, model hazırlama scripti, WASM/dil dosyaları ve yayın paketindeki eski vendor dizini kaldırıldı. CSP artık WASM değerlendirmesine izin vermiyor.
- PaddleOCR 3.7.0 / PaddlePaddle 3.3.1 CPU: PP-OCRv5 mobile detector + Latin mobile recognizer. Türkçe model eğitimine ihtiyaç yok.
- 22 Python ve 15 Node testi başarılı. Yeni testler oturum gerekliliği, metin/koordinat/puan dönüşümü, dosya sınırı, bozuk görüntü, meşgul/kapalı motor, hata dönüşü, kullanıcı başına hız sınırı ve OCR okumasının gider oluşturmamasını kapsıyor.
- Gerçek CPU motoru sentetik fişte ORNEK MARKET / 2026-11-02 / 250,50 TL çıkardı; JavaScript ayrıştırıcısı doğruladı.
- Tarayıcıdan fotoğraf yükleme → FastAPI PaddleOCR → işletme/tarih/toplam/kategori alanlarının dolması doğrulandı. Kırpma/otomatik açı düzeltme aynı akışta çalıştı. Zor fiş seçeneğiyle iki gerçek okuma sonrası alanlar korundu; aynı harcama için mevcut kayıt adayı bulundu. Tarayıcı konsolunda hata/uyarı yoktu. Onay öncesi gider kaydı yoktur.
- Statik ön yüz paketlemesi başarılı. Temel ve OCR kilitleri için pip-audit bilinen açık bildirmedi; npm kilidinde bağımlılık kalmadı. Tarama sonucu tarihe/veritabanına bağlıdır.
- Yerel API /health ve ön yüz HTTP 200. Render, Docker ve GitHub Actions üzerinde bu değişiklik henüz çalıştırılmadı. Linux smoke testi CI işine eklendi.
- Gerçek Türkçe fiş doğruluğu veya Tesseract'a üstünlük oranı ölçülmedi. Ücretsiz üretim sunucusunda OCR RAM/CPU yeterliliği doğrulanmadığından Render şablonunda kapalı, yerelde açıktır.
