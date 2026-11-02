# Budgie fazları

Her sprintte tek kullanıcı hedefi, kabul ölçütleri ve çalışan artım. Önerilen başlangıç temposu 1 hafta; fazlar birden fazla sprint sürebilir. Güvenlik ve finansal doğruluk her sprintin parçasıdır.

| Faz | Durum | Çıktı |
| --- | --- | --- |
| 0 — Kapsam/veri | İlk kurallar tanımlı | TL, kullanıcı dosyası, VakıfBank biçimi, transfer/gelir ayrımı |
| 1 — Finansal çekirdek | Uygulandı, doğrulama sonuçları yayın öncesi kontrol edilecek | Davetli kullanıcı, kişisel hesap, manuel hareket ve sınıflandırma |
| 2 — Dosya aktarımı | Uygulandı, canlı pilot bekliyor | XLSX/CSV önizleme, hatalarda atomik ret, tekrar kontrolü, geri alma |
| 3 — Planlama | Bekliyor | Bütçe, düzenli ödeme, taksit, birikim hedefi |
| 4 — Portföy | Bekliyor | Varlık miktarı, maliyet, değerleme tarihi; nakit hareketinden ayrı portföy |
| 5 — Fiş | PaddleOCR (FastAPI/CPU) ve onaylı gider aktarımı uygulandı | Fişten toplam/işletme/tarih önerisi; mevcut giderle bağlama veya yeni gider; kategori bölüştürme bekliyor |
| 6 — AI | Bekliyor | Hesaplama motoruna bağlı açıklamalar ve senaryo karşılaştırması |

İlk pilot hedefi: hesap aç → VakıfBank dosyasını önizle → aktar → nakit hareketini gör → belirsiz işlemi sınıflandır → fişi bağla → veriyi dışa aktar.

İlk kullanıcı geri bildirimleri: kayıt/aktarım süresi, hatalı veya tekrar oluşan kayıt sayısı, sınıflandırma yükü, eksik dosya biçimleri, mobil kullanım sorunları. Gerçek kullanımı ve sentetik testleri ayrı raporla.

Öncelikli sonraki işler: manuel kayıt ile banka kaydı eşleştirme, farklı bankalar için açık sütun eşleştirme, kart ekstresi ayrıştırıcısı, hesaplar arası çift taraflı transfer, dökümler arasında bakiye mutabakatı, kategorili gider grafiği, fiş toplamı için OCR, yönetici dosya temizliği ve düzenli yedek otomasyonu.
