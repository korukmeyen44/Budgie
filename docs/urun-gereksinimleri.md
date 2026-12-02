# Budgie ürün gereksinimleri

Kaynaklar: WP (IST4017) Dönem Projeleri, 2026–2027 Güz, “Proje 5: Kişisel Bütçe Takibi” (§5.1–5.3, basılı s. 23), ve kullanıcının ek talepleri.

## Amaç ve kapsam

Budgie, kullanıcının hesaplarını tanımladığı, gelir ve giderlerini kategorilere göre kaydettiği, aylık bütçe sınırları koyduğu ve bütçe doluluğunu izlediği bir kişisel finans uygulamasıdır. Projenin zorluk düzeyi ortadır. Veri gizliliği ve raporlama öne çıkar. Bir kullanıcı başka bir kullanıcının tek bir kişisel kaydına dahi erişemez.

## Roller

| Rol | Yetki |
| --- | --- |
| Kullanıcı (`kullanici`) | Kendi hesaplarını, kategorilerini, işlemlerini ve bütçelerini yönetir. |
| Yönetici (`yonetici`) | Market, Ulaşım, Kira ve Burs gibi varsayılan kategorileri yönetir ve anonim özetleri görür. Kullanıcıların kişisel işlemlerine erişemez. Bu tasarım kararının gizlilik gerekçesi teslim raporuna yazılır. |

## Zorunlu proje gereksinimleri

| Kod | Gereksinim |
| --- | --- |
| Z1 | Hesabın adı, türü (nakit, banka veya kredi) ve açılış bakiyesi bulunur. Güncel bakiye sunucuda hesaplanır. |
| Z2 | Kategoriler varsayılan (`kullanici_id` boş) veya kullanıcıya özeldir. Her kategorinin türü gelir veya giderdir. |
| Z3 | İşlemde hesap, kategori, tutar, tarih ve açıklama bulunur. Tutar kuruş cinsinden tam sayıdır. Sıfır ve negatif tutar `422` döndürür. Hesap isteği yapan kullanıcıya ait, kategori ise kullanıcıya ait veya varsayılan olmalıdır. Bu erişim koşulu sağlanmazsa `404` döner. |
| Z4 | İşlem listesi tarihe göre sıralanır ve sayfalanır. Tarih aralığı, hesap, kategori ve tür süzgeçleri sunulur. |
| Z5 | Başka kullanıcının hesabına, işlemine veya bütçesine yönelik her istek, okuma dâhil, `404` döndürür. İlgili her uç nokta en az bir testle sınanır. |
| Z6 | Her kategori için aylık bir bütçe sınırı tanımlanabilir (ör. `ay=2026-11`). Aynı kategori ve ay için ikinci bütçe eklenmeden önce kontrol edilir ve `409` döndürülür. |
| Z7 | Aylık özet toplam gelir, gider, net tutar, kategori başına harcama ve bütçe doluluk çubuğunu gösterir. Ayın işlemleri çekilip sunucuda Python ile toplanır. Çubuk ek kütüphane olmadan CSS ile çizilir. PDF gereksinim metnine göre %80 üstü turuncu, %100 üstü kırmızıdır. Tam eşiklerde örnek kodla fark [teknik gereksinimlerde](teknik-gereksinimler.md#5-bütçe-doluluğu) kayıtlıdır. |
| Z8 | İşlem formu kontrollüdür. `12,50` gibi Türkçe ondalık giriş doğru biçimde kuruşa çevrilir. |

## Kullanıcının ek talepleri

| Kapsam | Gereksinim |
| --- | --- |
| Proje kapsamı · Banka hesabı profilleri | Kullanıcı giriş yaptıktan sonra sahip olduğu her banka hesabı için ayrı bir banka hesabı profili oluşturabilir. Aynı bankadaki birden fazla hesap ayrı profillerde tutulabilir. Profil, finansal hesabın `banka` türündeki kaydıdır. |
| Proje kapsamı · Hesap dökümü aktarımı | Kullanıcı, bankasından talep edip aldığı Excel veya CSV hesap dökümünü ilgili banka hesabı profilinden yükler. Aktarılan işlemler seçili hesaba bağlanır ve bu hesabın hareketlerinde görünür. Kullanıcının belirttiği Türkiye'deki API erişimi kısıtı nedeniyle proje, kullanıcının yüklediği dosyalar üzerinden ilerler. |
| Proje kapsamı | Yapay zekâ ajanı, kullanıcının kendi verilerinden anlamlı çıktılar üretir. Kullanıcının istediği raporları hazırlar ve birikim hedefi gibi konularda karar desteği sağlar. Projenin kişisel veri erişim sınırları bu akışta da geçerlidir. |
| İleride değerlendirilecek | İhtiyaca göre OCR ile fiş okuma eklenebilir. |

## PDF’teki ek puan seçenekleri

| Kod | Genişletme |
| --- | --- |
| E1 | Güvenlik sertleştirmesi kapsamında tehdit modeli, giriş uç noktasında hız sınırlaması, güvenlik başlıkları ve kullanıcı hesabı silindiğinde tüm verisinin silinmesi. |
| E2 | Docker Compose ile dağıtım ve GitHub Actions ile her push’ta testlerin çalıştırılması. |
| E3 | Aylık raporun `func.sum` ve `group_by` ile tek SQL sorgusunda hesaplanması ve bütçe tekilliğinin bileşik `UniqueConstraint` ile veri tabanında da korunması. |
| E4 | CSV dışa ve içe aktarma. Dışa aktarma için FastAPI `Response` ve `media_type="text/csv"`, içe aktarma için banka ekstresinden toplu aktarım. Banka dosyalarının içe alınması ayrıca kullanıcının yukarıdaki Excel ve CSV kapsamındadır. |
| E5 | Kira ve abonelik gibi aylık tekrarlayan işlemlerin kendiliğinden oluşturulması. |

Uygulama kuralları [teknik gereksinimlerde](teknik-gereksinimler.md), ek puanın teslim koşulları [akademik teslim ve değerlendirme belgesinde](teslim-ve-degerlendirme.md) yer alır.
