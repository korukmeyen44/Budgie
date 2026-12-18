# Budgie Tehdit Modeli (E1 — Güvenlik Sertleştirme)

Bu belge, kişisel finans ve bütçe takibi yapan **Budgie** uygulaması için STRIDE yaklaşımıyla hazırlanmış tehdit modelini, mevcut koruma mekanizmalarını ve bilinen artık riskleri özetler.

## 1. Korunan Varlıklar

- **Kimlik ve oturum verileri:** Kullanıcı adları, `bcrypt` şifre özetleri, `SECRET_KEY` ve imzalı JWT erişim belirteçleri.
- **Kişisel finansal veriler:** Hesaplar, açılış/güncel bakiyeler, gelir/gider işlemleri, banka dökümü aktarımları (`IceAktarma`), özel kategoriler, aylık bütçe sınırları ve tekrarlayan işlem kuralları.
- **Yönetici işlevleri:** Ortak varsayılan kategoriler ve anonim sistem özeti.

## 2. Güven Sınırları

1. **İstemci (React SPA / Tarayıcı) ↔ API Sunucusu (FastAPI):** HTTP/JSON ve dosya yükleme sınırı. İstemcide yapılan doğrulamalar yalnızca kullanıcı deneyimi içindir; tüm kimlik, yetki, sahiplik ve veri doğrulamaları sunucuda uygulanır.
2. **API Sunucusu ↔ SQLite Veritabanı:** SQLAlchemy 2 parametreli sorgular, `PRAGMA foreign_keys=ON`, `CHECK` ve `UNIQUE` kısıtları ile bütünlük ve sahiplik sınırları.
3. **Ortak varsayılan veriler ↔ Kullanıcıya özel veriler:** `kullanici_id IS NULL` olan varsayılan kategoriler yalnızca yönetici tarafından değiştirilir; normal kullanıcılar yalnız kendi `kullanici_id` kayıtlarına erişebilir.

## 3. STRIDE Analizi ve Uygulanan Önlemler

| Kategori | Tehdit Senaryosu | Budgie'deki Somut Önlem |
| --- | --- | --- |
| **Spoofing (Kimliğe bürünme)** | Kaba kuvvetle `POST /auth/token` denemeleri; sahte JWT veya açık kayıtta `rol="yonetici"` gönderme. | `POST /auth/token` için IP bazlı kayan pencere hız sınırlaması (`HizSinirlayici`, varsayılan 60 sn'de 10 deneme → HTTP `429` + `Retry-After`); PyJWT HS256 imza ve `exp` doğrulaması; `POST /auth/kayit` rolü her zaman sunucuda `"kullanici"` olarak atar. |
| **Tampering (Veri bozma)** | Başkasının hesabına/işlemine/bütçesine yazma; negatif/sıfır tutar veya geçersiz tarih gönderme; CSV formül enjeksiyonu. | Tüm servis katmanlarında `kullanici_id` süzgeci ve veritabanında bileşik FK (`fk_islemler_hesap_kullanici`, `fk_tekrarlayan_hesap_kullanici`); Pydantic `StrictInt` + `Field(gt=0)` ve SQLite `CHECK` kısıtları; CSV dışa aktarmada `=`, `+`, `-`, `@`, `\t`, `\r` öneklerini etkisizleştirme. |
| **Repudiation (İnkâr)** | Banka dökümü yüklemelerinin izlenememesi. | Her banka dökümü `IceAktarma` kaydında SHA-256 özeti, dosya adı ve UTC zaman damgasıyla saklanır; işlem satırları `ice_aktarma_id` ile bağlanır. |
| **Information Disclosure (Bilgi sızdırma)** | IDOR ile başkasının kayıtlarının okunması veya varlığının anlaşılması (403 vs 404); hata/yanıt başlıklarından sızıntı; yönetici ekranından kullanıcı verisi görme; MIME sniffing veya clickjacking. | Başkasına ait her kaynakta istisnasız `404` dönüşü; yöneticinin yalnızca anonim toplamları görmesi; tüm API yanıtlarında `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Permissions-Policy`, `Cross-Origin-Opener-Policy: same-origin`, `Content-Security-Policy` ve `/auth/*` için `Cache-Control: no-store`. |
| **Denial of Service (Hizmet engelleme)** | Çok büyük Excel/CSV dosyalarıyla bellek tüketimi; sınırsız sayfa boyutu veya giriş denemesi. | Döküm yüklemelerinde 5 MB sınırı (`AZAMI_DOSYA_BOYUTU`); işlem listesinde `boyut <= 100` sınırı; giriş uç noktasında hız sınırlama (`429`). |
| **Elevation of Privilege (Yetki yükseltme)** | Normal kullanıcının `/yonetim/*` uç noktalarına veya varsayılan kategori silme/değiştirme işlemlerine erişmesi. | `rol_gerektir("yonetici")` bağımlılığı ile sunucu tarafında HTTP `403` ayrımı; kullanıcıların varsayılan kategorileri silmeye çalışmasında `403`. |

## 4. Hesap Silme ve Veri Hijyeni

- `DELETE /auth/ben` uç noktası oturumdaki kullanıcının tüm işlemlerini, bütçelerini, tekrarlayan kurallarını, banka dökümü kayıtlarını, hesaplarını, özel kategorilerini ve kullanıcı kaydını tek transaction içinde siler.
- Ortak varsayılan kategoriler (`kullanici_id IS NULL`) korunur; sistemdeki son yönetici hesabının silinmesi `409` ile engellenir.

## 5. Artık Riskler ve Varsayımlar

- **Tek süreçli bellek içi hız sınırlayıcı:** `HizSinirlayici` süreç içi bellekte tutulur; çoklu worker veya çoklu sunucu ortamında Redis gibi paylaşılan bir depoya taşınmalıdır.
- **Ters vekil ve IP başlıkları:** `istemci_ip_al` doğrudan TCP eş IP'sini kullanır ve sahte `X-Forwarded-For` başlıklarına güvenmez; ters vekil (ör. Nginx) arkasında güvenilen proxy yapılandırması gerekir.
- **Tarayıcıda JWT saklama:** Erişim belirteci SPA gereği `localStorage` içinde tutulur (XSS saldırılarına karşı hassastır; üretimde HTTPS ve sıkı CSP önerilir).
- **TLS sonlandırma:** Yerel geliştirme/Docker HTTP üzerindedir; üretim dağıtımında HTTPS + `Strict-Transport-Security` ters vekil katmanında eklenmelidir.
