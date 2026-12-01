# Görselleştirme incelemesi — 2 Kasım 2026

Kapsam: banka dosyası → sınıflandırma → grafikler; fiş → PaddleOCR → mevcut giderle eşleştirme → aynı grafiklerin güncellenmesi. Asistan hesaplamaları deterministiktir; LLM veya yatırım tahmini kullanılmaz.

## Düzeltilenler ve nedenleri

| Bulgu | Değişiklik | Gerekçe |
| --- | --- | --- |
| İadeli kategoriler halka grafiğinde kırpılırken ortada farklı bir net toplam gösteriliyordu. | Halka, kategori yüzdeleri ve bütçe grupları brüt gideri kullanır. Net kategori tutarları ve iadeler ayrıca görünür. Brüt − iade = net mutabakatı eklendi. | Negatif net kategori olsa bile grafik dilimleri ve toplam aynı tabana dayanmalı. |
| Fiş bilgisi raporlara ayrı bir veri boyutu olarak taşınmıyordu. | Fiş bağlı işlem sayısı/tutarı ve kapsam oranı eklendi. OCR ile kaydedilmiş işletme adı, mevcutsa işyeri gruplamasında kullanılır. | Banka kaydı ve fiş aynı harcamayı temsil eder; fişli tutar toplamın altkümesidir. Bir işleme birden fazla fiş bağlamak toplamı çoğaltmaz. |
| Banka kaydına boş kategoriyle fiş bağlamak kullanıcının mevcut kategorisini değiştirebiliyordu. | Mevcut kategori, kullanıcı yeni kategori belirtmedikçe korunur. | Gözden geçirilmiş sınıflandırma kaybolmamalı. |
| Veri yokken dahi finansal sağlık puanı ve normatif bütçe değerlendirmesi üretiliyordu. | Puan yerine sınıflandırılmış kayıt oranı gösterilir. Kayıt yoksa gösterge boş kalır. Keyfî kategori tavanları kaldırıldı; gelir/gider farkı bakiye veya doğrulanmış birikim olarak sunulmaz. | Hesap kapsamı, yükümlülükler ve kişisel hedefler bilinmeden finansal yeterlilik ölçülemez. |
| Çok aylık toplam bir ay kabul edilip yıllığa çarpılıyordu. | Azaltım senaryoları yalnızca seçili dönem içindir; oran, brüt taban ve örtüşme varsayımı açıklanır. Aylık/yıllık kazanç ve 30 günlük tahmin kaldırıldı. | Seçili verinin bir tam ayı temsil ettiği bilinmiyor. |
| Küçük banka masrafı bir senaryoya iki kez giriyordu. | Küçük gider ve banka masrafı kümeleri tekil işlem üzerinden birleştirilir; vergiler azaltım senaryosuna alınmaz. | Aynı işlemden iki kez potansiyel fark hesaplanmamalı. |
| Günlük ortalama yalnızca ilk ve son harcama tarihine dayanıyor; çizelgede uzak tarihler bitişik görünüyordu. | Ortalama tüm seçili kayıtların takvim aralığını kullanır. Grafikte tarihler gerçek takvim uzaklıklarına yerleştirilir. Eksik günlerin bilinmediği belirtilir. | Sadece bir alışveriş günü bulunan aylarda temponun şişmesi ve zaman ekseninin sıkışması önlenir. |
| Tekrar alışveriş yapılan işyeri sabit gider, özel kategori otomatik esnek gider sayılıyordu. | Tekrar alışveriş sabit yükümlülük sayılmaz. Bilinmeyen kategoriler belirsiz gruba gider; düzenli giderler aday olarak adlandırılır. | Alışveriş sıklığı abonelik kanıtı veya kişisel ihtiyaç tercihi değildir. |
| Açıklamasında ödeme/market geçen transferler gider önerisi alabiliyordu; bazı pozitif hareketler negatif türlere önerilebiliyordu. | EFT/FAST/havale amacı belirsizse otomatik giderleştirilmez. İşaret kontrolü uygulanır; kart alışverişi ile kart borcu kuralları daraltıldı. Güncellenen kayıt sayısı tekil işlem olarak hesaplanır. | Transfer ve kart borcu tüketim harcamasını şişirmemeli; tür/tutar uyumu korunmalı. |
| Çok küçük dilimler yapay olarak büyütülüyor, sıfır çubuklar görünür kalıyordu. | SVG geometrisi gerçek oranları kullanır; sıfırın çubuğu sıfırdır. | Görsel büyüklük verinin büyüklüğünü temsil etmeli. |
| Günlük ve haftalık grafiklerde tutarlar çoğunlukla hover gerektiriyordu. | Açılabilir veri tabloları, düzgün düğme durumları ve mobil satır kaydırmaları eklendi. SVG üreticileri test edilebilir ayrı modüle taşındı. | Dokunmatik kullanım ve erişilebilirlik için miktarlar doğrudan okunabilmeli. |

## Test sonuçları

- `python -m pytest backend/tests -q`: **31 başarılı** (SQLite).
- `npm test`: **21 başarılı**. Yeni grafik testleri brüt/net ayrımı, sıfır veri, küçük dilim geometrisi, takvim aralığı, sıfır çubuk, metin kaçışı ve dokunmayla erişilen tabloları kapsar.
- Ön yüz paketlemesi ve `git diff --check` başarılı. Yeni grafik modülü yayın allowlist'ine, service worker v7'ye ve CI sözdizimi kontrolüne eklendi.
- Tarayıcıda ayrı sentetik test hesabı: boş görünüm → hesap → 11 kayıtlık CSV önizleme/onay → sınıflandırma → gerçek PaddleOCR → mevcut banka giderine fiş bağlama → grafikler.
- Fiş bağlandıktan sonra işlem adedi **11** kaldı. Brüt gider **17.925,50 TL**, iade **300 TL**, net gider **17.625,50 TL**. Fiş bağlı **250,50 TL** toplamın içinde kaldı; işletme adı `ORNEK MARKET` olarak rapora taşındı.
- Ay filtresi: Kasım'da bir işlem; Eylül'de kayıt yok. Başka kullanıcı ve hesap izolasyonu, bir işleme çoklu fiş, yalnız iadeli dönem, tek harcama günü, tekrar sınıflandırma ve özel kategoriler otomatik testlerle doğrulandı.
- 390 px mobil ve varsayılan masaüstü görünümünde sayfa yatay taşmıyor. Mobilde günlük tutar tablosu açılıp okundu. Tarayıcı konsolunda hata/uyarı yok.
- Yerel API `/health` ve ön yüz HTTP 200. Sunucu yerel test için çalışır bırakıldı.

PostgreSQL/üretim dağıtımı bu incelemede çalıştırılmadı. CI PostgreSQL testi hazırdır. Veri kapsamının eksiksizliği, gerçek Türkçe fiş doğruluk oranı ve fiziksel Android cihaz performansı bu kontrollerle kanıtlanmış sayılmaz.

Sentetik test hesabı: `analytics-demo@budgie.local` / `Budgie-review-2026!`. Bu hesap yalnızca yerel inceleme içindir; gerçek finans verisi içermez.
