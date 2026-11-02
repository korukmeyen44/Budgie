# Canlı kurulum ve yayın kontrolü

## Seçilen yapı

| Parça | Hizmet | Saklanan içerik |
| --- | --- | --- |
| Statik PWA | GitHub Pages | HTML/CSS/JS, genel API adresi |
| API | Render Free Docker Web Service | FastAPI işlemleri; yerel disk kalıcı veri için kullanılmaz |
| Veritabanı | Supabase Free PostgreSQL | Kullanıcılar, oturumlar, hesaplar, hareketler, fiş metadata |
| Dosyalar | Supabase private Storage | Yeniden kodlanmış fiş fotoğrafları |

Başlangıç ücretsiz planlara göre tasarlandı; hesap açma, kota ve plan uygunluğu sağlayıcı panelinden kontrol edilmeli. Render Free boşta kaldığında uyur; ilk istek gecikebilir. Supabase Free düşük aktivitede duraklayabilir. Sürekli erişilebilirlik garantisi yoktur. Bu koşullar küçük bir pilot için kabul edilebilir; hizmet sürekliliği gereksinimi artarsa planı değiştir.

Resmi kaynaklar (2 Kasım 2026 kontrolü): [GitHub Pages](https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages), [Render Free](https://render.com/docs/free), [Supabase fiyatlandırma](https://supabase.com/pricing), [Supabase duraklama](https://supabase.com/docs/guides/platform/free-project-pausing), [CORS](https://fastapi.tiangolo.com/tutorial/cors/).

PaddleOCR geçişi: OCR artık API sunucusunda çalışır. `render.yaml` ücretsiz planda OCR’ı `OCR_ENABLED=false` ile kapalı tutar; yerel geliştirmede açıktır. OCR için uygun RAM/CPU ölçülüp sunucu seçilmeli, modeller hazırlanmalı ve ardından `OCR_ENABLED=true` yapılmalı. Ayrıntılar: [OCR kurulumu](OCR.md). Otomatik ücretli plan yükseltmesi yapılmaz.

## 1. Ayrı Supabase projesi

Budgie için ayrı bir Free proje oluştur. Başka uygulamanın projesine şema kurma. Render ile yakın bölge seç; örneğin Frankfurt. Güçlü veritabanı parolasını yalnızca gizli değişken olarak sakla.

Connect panelinden **Session pooler** PostgreSQL bağlantısını al. Render IPv4 ortamı için session pooler uygundur. Bağlantı parolasındaki özel karakterleri URL-encode et. Örnek biçim:

```text
postgresql+psycopg://postgres.PROJECT:URL_ENCODED_PASSWORD@POOLER_HOST:5432/postgres?sslmode=require
```

Storage bölümünde `receipts` adlı **private** bucket oluştur. Dosya tiplerini `image/jpeg`, dosya sınırını 8 MB yap. Anon/authenticated kullanıcılar için bucket okuma/yazma politikası oluşturma; tüm erişim sahiplik kontrolü yapan FastAPI'den geçer.

Project URL ve sunucuya özel secret API key'i al. Modern `sb_secret_...` veya legacy `service_role` anahtarı desteklenir. **Bu anahtarları GitHub Pages'e, frontend/config.js'ye veya API_URL değişkenine koyma.**

Uygulama ilk açılışta `budgie_private` şemasını kurar; PostgreSQL rolü şema oluşturma yetkisine sahip olmalı. Bu şemayı Supabase Data API exposed schemas listesine ekleme. Tablolarda RLS açılır, `anon`/`authenticated` erişimleri kaldırılır. API doğrudan özel PostgreSQL bağlantısı kullanır ve her veri isteğinde sahiplik kontrolü yapar. Bu sürüm Supabase Auth kullanmaz; davetli hesapları FastAPI yönetir.

## 2. Render API

Depoyu GitHub'a gönder, Render'da **New Blueprint** ile `render.yaml` dosyasını seç veya Docker Web Service oluştur. Planı **Free** seç. Kalıcı disk ekleme. Veriler Supabase'te kalır.

Gizli ortam değişkenleri:

| Ad | Değer |
| --- | --- |
| `APP_ENV` | `production` |
| `DATABASE_URL` | Supabase session pooler bağlantısı |
| `SUPABASE_URL` | Projenin HTTPS URL'si |
| `SUPABASE_SECRET_KEY` | Yalnızca sunucudaki secret key |
| `SUPABASE_BUCKET` | `receipts` |
| `ALLOWED_ORIGINS` | `https://korukmeyen44.github.io` |

CORS origin alanına `/Budgie` yolu eklenmez. Farklı GitHub hesabı veya özel alan adı kullanılırsa tam origin'i güncelle. Birden fazla origin virgülle ayrılır; `*` kullanma. Uvicorn tek worker çalışır, uygulama erişim günlükleri kapalıdır. Sağlayıcının altyapı günlükleri ayrıca geçerlidir.

Başlangıç ortam kontrolü eksik yapılandırmayı reddeder. `/health` veritabanına da bağlanır. Açılışta bucket'ın private olduğu doğrulanır. Redis veya Render diskine ihtiyaç yoktur.

Render URL'si hazır olduğunda `/health` sonucu `{"status":"ok","version":"0.1.0"}` olmalı. Sağlayıcı uyurken ilk istek gecikebilir.

## 3. İlk davet

Yerel terminalde üretim `DATABASE_URL` değişkenini güvenli şekilde süreç ortamına aktar ve `backend/` dizininden:

```powershell
..\.venv\Scripts\python.exe -m budgie.cli invite
```

Komutun çıktısı gizli davet kodudur. Başlangıçta uygulama sahibine bir davet üret, ardından yakın çevre için ayrı kodlar oluştur. Açık kayıt yoktur; e-posta gönderimi kurulmadığından otomatik e-posta doğrulaması/parola sıfırlama yoktur. Davet verilen kişinin kimliğini yöneticinin doğrulaması gerekir.

## 4. GitHub Pages

Depo: `korukmeyen44/Budgie`.

1. GitHub repo **Settings → Secrets and variables → Actions → Variables** altında `API_URL` oluştur. Değeri Render API HTTPS adresi olsun. Bu adres sır değildir.
2. **Settings → Pages → Source → GitHub Actions** seç.
3. `main` dalına gönderim, testlerden sonra yalnızca `frontend/` dosyalarını `dist/` içine derler ve Pages'e yayınlar. API_URL boşsa build başarısız olur.
4. Beklenen adres: `https://korukmeyen44.github.io/Budgie/`. Yayının gerçek URL'sini Actions çıktısından doğrula.

Frontend build öncesinde CI, npm kilidinden OCR varlıklarını hazırlar. Ayrıntılar: [OCR.md](OCR.md). Frontend build allowlist kullanır: hesap dökümleri, `.env`, veritabanı, fişler, test dosyaları ve backend kodu Pages paketine girmez. Depo `.gitignore` dosyası tüm XLSX/XLS/CSV dosyalarını hariç tutar; yalnızca sentetik frontend/sample.csv açıkça izlenir. Gerçek banka dosyası zaten depo kökünün dışında tutulmalıdır.

Ön yüz, finansal veri içermeyen giriş ekranıyla herkese açık olur. Kullanıcı kayıtları ve fişler API yetkilendirmesiyle korunur. GitHub Pages kaynak deposunun public/private durumunu GitHub planına göre değerlendir.

## 5. Gerçek kullanıcı öncesi kontrol

- [ ] CI: SQLite ve PostgreSQL testleri başarılı.
- [ ] Production ortam kontrolü ve `/health` başarılı.
- [ ] Bucket private; izinsiz indirme başarısız.
- [ ] İki ayrı test hesabı birbirinin işlem/fişlerini göremiyor.
- [ ] Sentetik dosya önizleme → onay → tekrar yükleme → geri alma akışı başarılı.
- [ ] Gerçek dosya yalnızca sahibinin hesabına aktarılıp toplamlar kaynak dökümle karşılaştırıldı.
- [ ] Fiş yükleme/görüntüleme/silme ve ZIP dışa aktarma başarılı.
- [ ] API yeniden başlatıldıktan sonra hesaplar ve fişler duruyor.
- [ ] Mobil tarayıcıda menüler, formlar ve PWA kurulumu denendi.
- [ ] Yanlış origin, süresi dolan oturum, hatalı dosya ve büyük yükleme durumları kontrol edildi.
- [ ] Yönetici yedeği alındı; ayrı test ortamında geri yükleme denendi.
- [ ] Kullanıcılara sağlayıcılar, veri saklama ve silme uygulaması açıklandı.

Yerel testlerin geçmesi canlı bağlantı doğrulaması değildir. Yukarıdaki canlı kontroller bitmeden sürümü doğrulanmış üretim olarak adlandırma.

## Yedekleme ve kurtarma

Ücretsiz plandaki otomatik yedek varsayımına güvenme. Haftalık ve önemli aktarımlar öncesinde:

1. Kullanıcı ZIP dışa aktarımını indir; finansal veri içerdiği için şifreli diskte sakla. ZIP otomatik geri yüklenmez.
2. Yönetici PostgreSQL `pg_dump` ile `budgie_private` şemasını dışa aktarır. Veritabanı bağlantısını komut satırında yazmak yerine `PGSERVICEFILE`/güvenli ortam kullan. Üretilen dosyaları public repo veya Actions artifact içine koyma.
3. Storage objelerini Supabase Storage API/S3 uyumlu dışa aktarım aracıyla ayrıca yedekle. SQL dump gerçek fotoğrafları içermez. Tutarlı tam yedek için uygulama yazmalarını bakım penceresinde durdur.
4. Ayrı test projesinde veritabanını ve aynı obje yollarını geri yükle; kayıt adetlerini, toplamları ve örnek fişleri kontrol et.

Önerilen pilot saklama süresi: 30 gün; kullanıcı silme talebinden sonra eski yedekler bu sürede döner. Bu bir işletim kararıdır; yönetici uygulamalıdır. Veritabanı ve Storage işlemleri tek dağıtık transaction değildir: bağlantı kesintisinde sahipsiz fotoğraf veya eksik dosya kalabilir. Başarısız yükleme/silme sonrası kayıtlar ve Storage objeleri kontrol edilmelidir. Tam arka plan temizleyicisi sonraki sürümdedir.

## Güncelleme ve geri dönüş

Bu sürüm şema v2'dir (OCR tabloları eklenir), tablolar `IF NOT EXISTS` ile kurulur. Bundan sonraki şema değişiklikleri için versiyonlu migration eklenmelidir; mevcut kolonları sessizce değiştirme. Yayın öncesi yedek al. Frontend için önceki commit'e dön; Render için önceki başarılı deployment'ı seç. Şema değiştiyse kod geri dönüşünün tek başına yeterli olacağını varsayma.
