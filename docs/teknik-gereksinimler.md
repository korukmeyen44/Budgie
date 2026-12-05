# Budgie teknik gereksinimleri

Kaynak: WP (IST4017) Dönem Projeleri, 2026–2027 Güz, §5.4–5.7 ve §7.1–7.2 (basılı s. 24–27 ve 33). Proje davranışları ve kullanıcının ek talepleri [ürün gereksinimlerinde](urun-gereksinimleri.md).

## Teknoloji yığını

| Katman | Araçlar |
| --- | --- |
| Önyüz | React 19, TypeScript, Vite, `react-router` |
| Stil | Düz CSS, Flexbox ve Grid |
| Arka uç | Python 3.12, FastAPI, Pydantic 2 |
| Kalıcılık | SQLAlchemy 2 (bildirimsel model ve `select()`), SQLite |
| Kimlik doğrulama | bcrypt, PyJWT, OAuth2 password akışı, pydantic-settings |
| Test | pytest, FastAPI `TestClient`, `npx tsc --noEmit` |
| Çalışma ortamı | Node.js 24 LTS (en az 22), npm, `venv` |

- Tarih biçimlendirme ve grafik gibi işlerde kullanılan ek kütüphaneler raporda gerekçeleriyle belirtilir.
- Kimlik doğrulama, veri erişimi, durum yönetimi ve yönlendirme için `passlib`, `python-jose`, SQLModel, Redux ve hazır yönetim paneli kütüphaneleri kullanılmaz.
- PDF kod örneklerindeki `mevcut_kullanici`, `TabanModel`, `useYukle` ve `istekGonder` gibi adlar öneridir. Projeye uygun adlar seçilebilir.

## Ortak asgari koşullar

| Kod | Koşul |
| --- | --- |
| O1 | Kayıt için `POST /auth/kayit`, giriş için form-encoded OAuth2 password akışıyla `POST /auth/token` kullanılır. Şifreler bcrypt ile özetlenir. Yanıtlarda şifre ve şifre özeti bulunmaz. |
| O2 | En az iki rol bulunur. Rol denetimi sunucuda yapılır. Kimliksiz istek `401`, yetkisiz istek `403` döndürür. Arayüzde gizleme tek başına yeterli değildir. Z5 kapsamındaki başka kullanıcıya ait kişisel kaynaklar için `404` uygulanır. |
| O3 | En az bir akışta sahiplik kontrolüyle kullanıcının yalnızca kendi kaydını değiştirebildiği doğrulanır. Kişisel bütçe projesinin Z5 kuralı tüm ilgili uç noktaları kapsar. |
| O4 | Kullanıcı tablosu dışında en az üç tablo, en az iki 1–N ilişki ve en az bir veri tabanı düzeyi kısıt (`unique=True` veya kısmi `UNIQUE` indeks) gerekir. |
| O5 | REST yolları kaynak adı taşır. Uygun HTTP metotları ve `200`, `201`, `204`, `401`, `403`, `404`, `409`, `422` durum kodları kullanılır. Hatalarda anlamlı `detail` mesajı döner. En az bir liste uç noktası `sayfa` ve `boyut` ile sayfalanır. |
| O6 | Her kaynak için ayrı Pydantic girdi ve çıktı modeli tanımlanır. JSON alanları `to_camel` takma ad üreteciyle camelCase düzenindedir. `Field(...)` ile doğrulama yapılır. ORM ve Pydantic modelleri ayrıdır. |
| O7 | React Router ile en az beş sayfa, giriş veya rol isteyen sayfalarda korumalı rota, yükleme/hata/boş durumları, en az iki kontrollü form ve en az bir Context ile özel hook bulunur. |
| O8 | En az 15 pytest testi bulunur. En az beşi 401, 403 veya sahiplik denetimini kapsar. `npx tsc --noEmit` ve `npm run build` hatasız tamamlanır. |
| O9 | Tek komutla (ör. `python -m app.tohum`) her rolden en az bir hesap ve örnek veri yüklenir. |
| O10 | `SECRET_KEY` `.env` üzerinden okunur. Depoda ortam dosyası olarak yalnızca `.env.example` bulunur. `*.db` dosyaları commit edilmez. |

## Önerilen veri modeli

Aşağıdaki tablo ders PDF’indeki öneriyi özetler. Budgie’nin ilişkileri, kısıtları ve banka aktarımı uzantısı [ER diyagramında](er-diyagrami.md) tanımlanır.

| Tablo | Alanlar | İlişki ve kısıt |
| --- | --- | --- |
| `kullanicilar` | `kullanici_adi`, `sifre_ozeti`, `rol` | Hesap, kategori ve bütçelerle 1–N ilişki. |
| `hesaplar` | `kullanici_id`, `ad`, `tur`, `acilis_kurus` | İşlemlerle 1–N ilişki, cascade. |
| `kategoriler` | `kullanici_id` (boşsa varsayılan), `ad`, `tur` | İşlemlerle 1–N ilişki. |
| `islemler` | `kullanici_id`, `hesap_id`, `kategori_id`, `tutar_kurus`, `tarih`, `aciklama` | Hesap ve kategoriyle N–1 ilişki. `kullanici_id` sahiplik süzgecini kolaylaştırır. |
| `butceler` | `kullanici_id`, `kategori_id`, `ay`, `sinir_kurus` | Kullanıcı + kategori + ay tekilliği uygulama kodunda denetlenir. Veri tabanında bileşik kısıt E3 ek puan kapsamındadır. |

## Önerilen REST uç noktaları

| Metot | Yol | Erişim | Davranış |
| --- | --- | --- | --- |
| GET, POST | `/hesaplar` | Kullanıcı | Kendi hesapları, güncel bakiye hesaplanmış olarak. |
| PUT, DELETE | `/hesaplar/{hesap_id}` | Sahip | Başkasının hesabı için `404`. |
| GET, POST | `/kategoriler` | Kullanıcı | Varsayılan kategoriler ve kullanıcının kendi kategorileri. |
| GET | `/islemler` | Kullanıcı | Sorgu parametreleri `baslangic`, `bitis`, `hesapId`, `kategoriId`, `tur`, `sayfa`, `boyut`. |
| POST | `/islemler` | Kullanıcı | Başarılı oluşturmada `201`, erişilemeyen hesap veya kategori için `404`. |
| PUT, DELETE | `/islemler/{islem_id}` | Sahip | Başkasının işlemi için `404`. |
| GET, POST | `/butceler` | Kullanıcı | Sorgu parametresi `ay`. Yinelenen bütçe için `409`. |
| GET | `/raporlar/aylik` | Kullanıcı | Sorgu parametresi `ay`. Toplamlar ve bütçe doluluğu. |
| POST, PUT | `/yonetim/kategoriler` | Yönetici | Varsayılan kategorilerin yönetimi. |
| GET | `/yonetim/ozet` | Yönetici | Kullanıcı sayısı gibi kişisel veri içermeyen anonim özetler. |

## Önerilen React yapısı

| Rota | Sayfa | İçerik |
| --- | --- | --- |
| `/` | `OzetSayfasi` | Ay seçici, gelir/gider kutuları ve `ButceCubugu` listesi. |
| `/islemler` | `IslemlerSayfasi` | URL’de saklanan süzgeçler, işlem tablosu ve sayfalama. |
| `/islemler/yeni`, `/islemler/:id` | `IslemFormuSayfasi` | Ekleme ve düzenleme için ortak bileşen. |
| `/hesaplar` | `HesaplarSayfasi` | Hesap kartları ve bakiyeler. |
| `/butceler` | `ButcelerSayfasi` | Kategori başına aylık sınır. |
| `/yonetim` | `YonetimPaneli` | Yalnızca yönetici erişimi. |

Kayıt ve giriş dışındaki sayfalar kimlik doğrulaması gerektirir. Ortak yerleşimi tek korumalı rotayla sarmak yeterlidir.

## PDF’teki geliştirme yol haritası

### 1. Tutarları kuruş olarak modelleme

- `acilis_kurus`, `tutar_kurus` ve `sinir_kurus` tam sayıdır. Pozitif olması gereken girdi alanlarında `Field(gt=0)` kullanılır. PDF’teki işlem girdisi örneğinde `hesap_id` ve `kategori_id` tam sayı, `tutar_kurus` pozitif tam sayı, `tarih` 10 karakter, `aciklama` varsayılanı boş metindir.
- Kayan noktalı toplamada yuvarlama hatası birikebilir (`0.1 + 0.2 == 0.3` ifadesi `False` döner). Tutar en küçük para biriminde saklanır ve gösterimde TL’ye çevrilir.
- ISO biçimli tarih metinlerinin (ör. `2026-11-23`) alfabetik sırası tarih sırasıyla örtüşür. PDF örneği aylık sorguyu `YYYY-AA-01` ve `YYYY-AA-31` metin sınırlarıyla kurar. `2026-11-31` yalnızca metin karşılaştırması için örnek üst sınırdır.

### 2. Sahiplik denetimi

- Veri katmanı, kimliği doğrulanan kullanıcının kimliğiyle kurulur ve kişisel veri sorgularını o kimliğe göre süzer. PDF örneğinde FastAPI bağımlılığı, oturum ve mevcut kullanıcı ile `ButceServisi` oluşturur.
- Kaynak bulunamadığında ve başka kullanıcıya ait olduğunda aynı `404` yanıtı verilir. Bunun amacı kayıt varlığının kimlik numaraları denenerek anlaşılmasını önlemektir. PDF’in hesap örneğindeki hata ayrıntısı “Hesap bulunamadı”dır.
- İşlem eklerken hem hesap hem kategori denetlenir. Başka bir kullanıcının hesap numarası girilerek o hesabın bakiyesi değiştirilememelidir. Varsayılan kategorinin `kullanici_id` alanı boştur.

### 3. Aylık raporlama

- İstek yapan kullanıcının o aya ait işlemleri, tarih aralığı ve `kullanici_id` koşullarıyla tek sorguda çekilir. Sunucuda Python sözlüğüyle kategori kimliğine göre toplanır.
- Rota, `ay` parametresini `YYYY-AA` biçiminde elle doğrular. Biçim 7 karakter, ayırıcı tire, yıl sayısal, ay 01–12 aralığındadır. Geçersiz giriş `422` ve “Ay biçimi YYYY-AA olmalı” ayrıntısıyla reddedilir.
- Rapor testlerinde en az iki kullanıcının verisi bulunur. Böylece bir sorguda sahiplik süzgeci eksikse diğer kullanıcının tutarlarının rapora karıştığı saptanır.

### 4. Türkçe ondalık tutar girişi

- Kontrollü form, tutarı metin olarak tutar ve yalnızca gönderimde kuruşa çevirir. Böylece yazım sırasında `12,` değeri korunur.
- PDF örneği kenar boşluklarını temizler, virgülden önceki TL bölümünü ve en çok iki haneli kuruş bölümünü işler, eksik kuruş hanelerini sağdan sıfırla tamamlar ve yalnızca pozitif tam sayı sonucu kabul eder. Binlik ayırıcı kullanılmaz.
- Geçersiz tutarda dönüşüm `null` verir, form gönderilmez ve alan altında “Geçerli bir tutar girin (ör. 1200,50)” mesajı gösterilir. İstemci kontrolü ve sunucunun `422` doğrulaması birlikte gerekir.
- Gösterimde kuruş TL’ye çevrilir ve iki ondalık hane virgülle biçimlenir (ör. `12,50 TL`).

### 5. Bütçe doluluğu

- `ButceCubugu`, harcanan tutar ve sınırdan aşağı yuvarlanan bir tam sayı yüzdesi hesaplar. Yüzdeye göre CSS sınıfı seçilir. Dış kutu gri, iç kutu yüzdeye göre genişler ve görsel genişlik %100’de kalır. Metin gerçek yüzdeyi ve harcanan/sınır tutarlarını gösterir. Erişilebilir ad yüzdeyi belirtir.
- PDF’in Z7 metni “%80 üstü turuncu, %100 üstü kırmızı” der. Yol haritasındaki örnek kod `>= 80` ile turuncu, `>= 100` ile kırmızı, altındaki değerlerde normal sınıf seçer. Tam %80 ve %100 davranışı için PDF iki farklı ifade içerir. Her iki ifade burada korunmuştur.

### Yol haritasının doğrulama senaryoları

| Senaryo | Beklenen sonuç |
| --- | --- |
| A kullanıcısı B’nin işlemini okumaya, düzenlemeye veya silmeye çalışır. | Her istekte `404`. |
| A kullanıcısı B’nin hesabına işlem eklemeye çalışır. | `404`. |
| A kullanıcısı aylık raporunu açar. | Rapor B’nin tutarlarını içermez. |
| Aynı kategori ve ay için ikinci bütçe eklenir. | `409`. |
| Tutar sıfırdır veya ay `2026-14` gönderilir. | Her iki durumda `422`. |
| 1.000 TL bütçede 850 TL harcanır, ardından 200 TL daha harcanır. | İlk durumda turuncu ve %85, ikinci durumda kırmızı ve %105 gösterilir. |
| Ay seçici değiştirilir. | Adres (ör. `?ay=2026-10`) ve tutarlar değişir. İkinci kullanıcı bu tutarları göremez. |
