# Budgie kullanıcı akışları ve kabul ölçütleri

Bu belge çekirdek kullanıcı akışlarının geliştirme sırasını ve tamamlanma ölçütlerini tanımlar. Gereksinim kimlikleri [ürün gereksinimlerine](urun-gereksinimleri.md) ve [teknik gereksinimlere](teknik-gereksinimler.md) dayanır. API ve arayüz senaryoları ayrı ayrı doğrulanır.

## Uygulama sırası

| Sıra | Akış | Ön koşul | Tamamlandığında |
| ---: | --- | --- | --- |
| 1 | Kayıt ve giriş | Yeni kullanıcı kaydı için anonim erişim | Kullanıcı kayıt olabilir, giriş yapabilir, sayfayı yenileyebilir ve çıkış yapabilir. Korumalı sayfalar oturum gerektirir. |
| 2 | Hesap ve banka hesabı profili oluşturma | Kullanıcı oturumu | Kullanıcı banka hesaplarına ayrı profiller açabilir ve her hesabın bakiyesini ayrı görür. |
| 3 | Elle işlem ekleme | Kullanıcıya ait hesap, en az bir erişilebilir gelir ve gider kategorisi | Kullanıcı gelir ve gider kaydeder. İşlemler kendi listesinde görünür ve hesabın bakiyesi değişir. |
| 4 | Banka hesap dökümü yükleme | Kullanıcıya ait banka hesabı profili ve bankadan alınan Excel veya CSV dökümü | Kullanıcı seçtiği profil üzerinden dosyayı yükler ve aktarılan hareketleri o hesabın işlem listesinde görür. |
| 5 | Aylık özet | Tarihli gelir ve gider kayıtları | Kullanıcı seçtiği aya ait toplamları ve kategori bazında harcamayı görür. Boş ay da görüntülenebilir. |
| 6 | Aylık bütçe | Erişilebilir kategori ve ay | Kullanıcı bir sınır tanımlar. Aylık özet, o kategorideki harcamanın sınıra oranını gösterir. |

Akış 3 için varsayılan gelir ve gider kategorileri tek komutla yüklenebilen tohum verisinden sağlanabilir. İlk geliştirme kontrolü, elle işlem ekleyerek hesap sahipliğini ve işlem kaydını uçtan uca doğrular. Banka kullanıcısı için akış, **giriş → banka hesabı profili oluşturma → o profilden dökümü yükleme → hesap hareketlerini görme** şeklindedir. Kullanıcı profilini açtığı anda yüklemeye geçebilir.

## 1. Kayıt ve giriş

Dayanak O1, O2, O7 ve demo teslim koşulları.

| Kimlik | Senaryo | Beklenen sonuç | Doğrulama |
| --- | --- | --- | --- |
| KG-01 | Yeni kullanıcı adı ve geçerli şifreyle `POST /auth/kayit` gönderilir. | `201` döner ve kullanıcı `kullanici` rolüyle oluşturulur. Şifre bcrypt ile özetlenir. Yanıtta şifre veya özeti bulunmaz. | API ve kayıt denetimi |
| KG-02 | Geçerli kimlik bilgileri form-encoded olarak `POST /auth/token` uç noktasına gönderilir. | `200` ve korumalı uç noktalarda kullanılabilen erişim belirteci döner. Arayüz korumalı sayfayı açar. | API ve arayüz |
| KG-03 | Oturum açıkken sayfa yenilenir, ardından kullanıcı çıkış yapar. | Yenilemeden sonra geçerli oturum korunur. Çıkış sonrası korumalı sayfa yeniden açıldığında giriş ekranına yönlendirilir ve kişisel içerik gösterilmez. | Arayüz |
| KG-04 | Yanlış şifreyle veya kayıtlı olmayan kullanıcı adıyla giriş istenir. | `401` döner, belirteç verilmez ve arayüz giriş hatasını gösterir. | API ve arayüz |
| KG-05 | Mevcut kullanıcı adıyla yeniden kayıt istenir veya zorunlu kayıt alanı eksik gönderilir. | Yinelenen kullanıcı adı `409`, eksik zorunlu alan `422` döndürür. Yeni kullanıcı kaydı oluşmaz. | API |
| KG-06 | Korumalı API’ye belirteçsiz, geçersiz veya süresi dolmuş belirteçle istek gönderilir. | Her durumda `401` döner ve kişisel veri sunulmaz. | API |
| KG-07 | Açık kayıt isteğinde `yonetici` rolü talep edilir. | İstek yönetici yetkisi kazandırmaz. Oluşan bir hesap varsa rolü `kullanici` olur. | API ve kayıt denetimi |

Kayıtta `201`, yinelenen kullanıcı adında `409` ve açık kayıtta yalnızca kullanıcı rolü, bu planın önerdiği API sözleşmesi kararlarıdır. Normal kullanıcı yönetici uç noktasına geldiğinde `403` denetimi o uç nokta geliştirildiğinde eklenir.

## 2. Hesap ve banka hesabı profili oluşturma

Dayanak Z1, Z5, O3 ve O5.

| Kimlik | Senaryo | Beklenen sonuç | Doğrulama |
| --- | --- | --- | --- |
| HS-01 | A kullanıcısı ad, tür ve örneğin 100.000 kuruş açılış bakiyesiyle `POST /hesaplar` gönderir. | `201` döner. Hesap A’ya aittir ve `GET /hesaplar` listesinde görünür. İşlem yokken güncel bakiye açılış bakiyesine eşittir. Geçerli türler nakit, banka ve kredidir. | API ve arayüz |
| HS-02 | Hesap adı eksik, tür geçersiz veya açılış bakiyesi tam sayı yerine kesirli gönderilir. | Her geçersiz istekte `422` döner ve hesap oluşmaz. | API |
| HS-03 | A ve B’nin ayrı hesapları vardır. A hesap listesini açar. | A yalnızca kendi hesaplarını ve bakiyelerini görür. B’nin hesabı yanıtta ve ekranda bulunmaz. | API ve arayüz |
| HS-04 | A, B’nin hesap kimliğiyle hesabı güncellemeyi veya silmeyi dener. | `PUT` ve `DELETE /hesaplar/{hesap_id}` ayrı ayrı `404` döner. B’nin kaydı değişmez. Uygulamada tekil hesap okuması sunulursa onun için de aynı kural test edilir. | API |
| HS-05 | A, aynı bankadaki iki ayrı hesabı için `banka` türünde “Maaş” ve “Günlük” profillerini oluşturur. | Her iki profil ayrı hesap kimliği ve bakiyeyle kaydedilir. Kullanıcı her profili ayrı ayrı seçebilir. Her profil kendi hesap dökümünün yükleme hedefidir. | API ve arayüz |

## 3. Elle işlem ekleme

Dayanak Z1–Z5 ve Z8.

| Kimlik | Senaryo | Beklenen sonuç | Doğrulama |
| --- | --- | --- | --- |
| İŞ-01 | A, 100.000 kuruş açılış bakiyeli kendi hesabına varsayılan gelir kategorisinde `2000,00` TL ve kendi gider kategorisinde `12,50` TL tutarında birer işlem ekler. | Her `POST /islemler` isteği `201` döner. Hesap, kategori, tarih ve girilmiş açıklama doğru kaydedilir. `12,50` tutarı API’ye 1.250 kuruş olarak gider ve ekranda `12,50 TL` görünür. Her iki işlem A’nın listesinde yer alır. Güncel bakiye sunucuda 298.750 kuruş olarak hesaplanır. | API ve arayüz |
| İŞ-02 | Kullanıcı kontrollü formda `12,` yazar, ardından `50` ekler. Ayrı denemelerde `12,505`, `abc` veya `1.200,50` girer. | Yazım sırasında `12,` korunur ve tamamlanan `12,50` gönderilebilir. Geçersiz örneklerde alan hatası görünür ve istek gönderilmez. | Arayüz |
| İŞ-03 | API’ye elle sıfır, negatif veya kesirli kuruş tutarı gönderilir. | Her denemede `422` döner. İşlem oluşmaz ve bakiye değişmez. | API |
| İŞ-04 | A, işlemi B’nin hesabında veya A’nın kendi hesabında B’nin özel kategorisiyle oluşturmaya çalışır. | Her iki denemede `404` döner. İşlem oluşmaz ve bakiyeler değişmez. | API |
| İŞ-05 | A işlem listesini tarihe, hesaba, kategoriye ve türe göre süzer ve sayfalar arasında geçer. | Yanıt yalnızca A’nın seçime uyan işlemlerini tarih sırasıyla ve istenen sayfa boyutuyla döndürür. Süzgeçler URL’de görünür. | API ve arayüz |
| İŞ-06 | A, B’nin işlem kimliğiyle düzenleme veya silme yapmaya çalışır. | `PUT` ve `DELETE /islemler/{islem_id}` ayrı ayrı `404` döner. B’nin işlemi değişmez. Uygulamada tekil işlem okuması sunulursa onun için de aynı kural test edilir. | API |

## 4. Banka hesap dökümü yükleme

Dayanak banka hesabı profilleri ve hesap dökümü aktarımı talepleri ile Z1, Z3 ve Z5.

| Kimlik | Senaryo | Beklenen sonuç | Doğrulama |
| --- | --- | --- | --- |
| DA-01 | A, Maaş profiline bir Excel dökümü, Günlük profiline bir CSV dökümü yükler. Geçerli sentetik dosyalarda ayırt edilebilir hareketler bulunur. | Her aktarımın sonucu seçili profilde gösterilir. İşlemlerin tarih, tutar ve açıklama alanları dosyayla eşleşir. Dosyadan gelen her hareket yalnızca aktarıldığı hesabın işlem listesinde görünür. | API ve arayüz |
| DA-02 | Maaş ve Günlük profillerinin her birinde 100.000 kuruş açılış bakiyesi vardır. Yalnızca Maaş profiline 25.000 kuruş giriş ve 12.500 kuruş çıkış içeren bir döküm aktarılır. | Giriş ve çıkış gelir ve gider olarak işlenir, tutarlar pozitif tam sayı kuruş olarak kaydedilir. Maaş bakiyesi 112.500 kuruşa güncellenir ve Günlük bakiyesi 100.000 kuruş kalır. | API ve arayüz |
| DA-03 | Kullanıcı desteklenmeyen türde bir dosya, boş bir döküm veya açılamayan bir Excel/CSV dosyası yükler. | İşlem oluşturulmaz, bakiye değişmez ve arayüz dosyayla ilgili anlaşılır bir hata gösterir. | API ve arayüz |
| DA-04 | A, aktarım isteğini B’ye ait banka hesabı profiline gönderir. Ayrı denemede kimliksiz yükleme yapılır. | B’nin hesabına yönelik istek `404`, kimliksiz istek `401` döndürür. Hiçbir hesaba işlem eklenmez. | API |
| DA-05 | A, banka hesabı profili seçmeden ya da nakit hesabını yükleme hedefi olarak kullanmaya çalışır. | Arayüz yüklemeyi banka hesabı profilinden sunar. Geçerli banka hesabı hedefi olmadan gönderilen istekte aktarım gerçekleşmez. | API ve arayüz |

Aktarım tasarımında desteklenecek Excel uzantıları, ekstre şablonlarının alan eşlemeleri, kategori seçimi ve aynı ya da örtüşen döküm tekrar yüklendiğinde uygulanacak davranış belirlenecek.

## 5. Aylık özet

Dayanak Z5, Z7 ve teknik belgedeki aylık raporlama adımı.

| Kimlik | Senaryo | Beklenen sonuç | Doğrulama |
| --- | --- | --- | --- |
| AÖ-01 | A’nın Kasım 2026’da 200.000 kuruş geliri, Market kategorisinde 85.000 kuruş ve Ulaşım kategorisinde 1.250 kuruş gideri vardır. `GET /raporlar/aylik?ay=2026-11` istenir. | `200` döner. Gelir 200.000, gider 86.250, net 113.750 kuruştur. Harcama toplamları Market için 85.000, Ulaşım için 1.250 kuruştur. API bu sonuçları sunucuda hesaplar. Arayüz bunları TL cinsinden gösterir. | API ve arayüz |
| AÖ-02 | A’nın 1 Kasım ve 30 Kasım’da kayıtları vardır. 31 Ekim ve 1 Aralık’ta da kayıtları vardır. B aynı Kasım ayında ortak varsayılan Market kategorisine gider ekler. | A’nın Kasım raporu yalnızca A’nın 1–30 Kasım kayıtlarını toplar. Komşu aylar ve B’nin gideri A’nın toplamlarını değiştirmez. | API |
| AÖ-03 | İşlemsiz bir ay seçilir ve ardından işlem bulunan başka bir aya geçilir. | İşlemsiz ayda gelir, gider ve net sıfır, kategori harcama listesi boştur. Ay değişince URL’deki `?ay=...` ve ekrandaki toplamlar yeni aya göre değişir. | API ve arayüz |
| AÖ-04 | Ay `2026-14` veya `2026-1` olarak gönderilir. | Her denemede `422` ve “Ay biçimi YYYY-AA olmalı” ayrıntısı döner. | API |
| AÖ-05 | A’nın aynı ayda iki ayrı banka hesabından aktarılmış ve elle girilmiş geçerli işlemleri vardır. | Aylık özet her iki hesaptaki ve her iki kaynaktaki kayıtları gelir ve gider toplamına dahil eder. Her kayıt işleme ait tarihin ayında hesaba katılır. | API |

## 6. Aylık bütçe

Dayanak Z5–Z7 ve teknik belgedeki bütçe doluluğu adımı.

| Kimlik | Senaryo | Beklenen sonuç | Doğrulama |
| --- | --- | --- | --- |
| BT-01 | A, Market kategorisine Kasım 2026 için 100.000 kuruş sınır tanımlar. | `POST /butceler` için `201` döner. Bütçe Kasım listesinde doğru kategori ve sınırla görünür. Henüz harcama yoksa aylık özette %0 doluluk gösterilir. | API ve arayüz |
| BT-02 | A, aynı ay ve kategori için ikinci bütçeyi gönderir. Ardından aynı kategoriye başka ayda ve aynı ayda başka kategoriye bütçe açar. | Yalnızca yinelenen bütçe `409` döndürür. İlk kayıt değişmez. Farklı ay veya kategoriyle oluşturma başarılıdır. | API |
| BT-03 | B, A’nın da kullandığı varsayılan Market kategorisine aynı ay için kendi bütçesini açar. İki kullanıcı kendi aylık listesini ve özetini görüntüler. | B’nin bütçesi kaydedilir. Her kullanıcı yalnızca kendi sınırını ve kendi harcamalarını görür. Tekil bütçe erişimi sunulursa yabancı bütçe kimliği için her ilgili uç nokta `404` döndürür. | API ve arayüz |
| BT-04 | Pozitif olmayan sınır veya `2026-14` ayı gönderilir. A ayrıca B’ye özel bir kategoriyi bütçede kullanmayı dener. | Geçersiz sınır ve ay `422`, B’ye özel kategori `404` döndürür. Bütçe kaydı oluşmaz. | API |
| BT-05 | 1.000 TL Market bütçesinde önce 850 TL Market harcaması vardır. Ardından aynı ay ve kategoriye 200 TL daha gider eklenir. | Çubuk önce turuncu ve %85, sonra kırmızı ve %105 gösterir. %105 durumunda görsel genişlik %100’de kalır. Harcama/sınır tutarları ve erişilebilir yüzde etiketi de güncellenir. | API ve arayüz |
| BT-06 | Market bütçesi açıkken başka kategoriye veya başka aya harcama yazılır. | Ekrandaki Market bütçesinin seçili aya ait harcaması ve doluluk yüzdesi değişmez. | API ve arayüz |

Bütçe oluşturma için `201` ve başka kullanıcıya özel bütçe kategorisi için `404`, bu planın genel oluşturma ve sahiplik kurallarından çıkardığı API sözleşmesi kararlarıdır.

### Karar · Tam %80 ve %100’de çubuk rengi

| Senaryo | Z7 metnindeki “üstü” ifadesi | PDF’teki örnek kod | Durum |
| --- | --- | --- | --- |
| BT-07 · 1.000 TL sınır, 800 TL harcama | Normal | Turuncu | Karar verildi (`>=` kuralı: Turuncu) |
| BT-08 · 1.000 TL sınır, 1.000 TL harcama | Turuncu | Kırmızı | Karar verildi (`>=` kuralı: Kırmızı) |

Tam %80 ve %100 eşikleri için PDF örnek kodundaki `>=` kuralı seçilmiştir: `%80` ve üstü turuncu (`uyari`), `%100` ve üstü kırmızı (`asim`) gösterilir. Ayrıntı için [teknik gereksinimlerdeki bütçe doluluğu](teknik-gereksinimler.md#5-bütçe-doluluğu) bölümüne bakın.

## 7. Tekrarlayan işlemler ve çakışma korumaları

Dayanak E4, E5, Z5 ve veri tutarlılığı iyileştirmeleri.

| Kimlik | Senaryo | Beklenen sonuç | Doğrulama |
| --- | --- | --- | --- |
| ÇK-01 | Kullanıcının `30.000 TL` “Ev kira getirisi” (gelir) tekrarlayan kuralı vardır; banka dökümünde `30.000 TL` “Ev kira ödemesi” gelir satırı gelir. | Önizleme satırı `tutar_ve_aciklama` nedeni ile uyarır. Doğrudan `uyarilariOnayla=false` aktarımı `409` döner ve kayıt yazmaz. | API ve arayüz |
| ÇK-02 | Kullanıcının `40.000 TL` “Ofis kira getirisi” (gelir) kuralı vardır; dökümde açıklama alanı **boş** `40.000 TL` gelir satırı vardır. | Önizleme satırı `tutar` nedeni ile uyarır. Aynı tutardaki ters yönlü (`gider`) satır bu gelir kuralıyla eşleşmez. | API ve arayüz |
| ÇK-03 | Kullanıcı çakışan döküm satırını tekrarlayan kuralla eşleştirip onaylı aktarır. | İşlem `eslendi=true` ve `eslesenTekrarlayanId` ile kaydedilir; **İşlemler** ekranında “Eşlendi” rozetiyle görünür ancak aktarım toplamlarına, hesap bakiyesine, aylık rapora ve bütçe doluluğuna katılmaz. | API ve arayüz |
| ÇK-04 | Eşleştirilmiş bir döküm satırının bağlı olduğu tekrarlayan kural silinir. | `eslesenTekrarlayanId` boşalır (`ON DELETE SET NULL`), ancak `eslendi=true` korunur ve bakiye/rapor değişmez. | API ve DB |
| ÇK-05 | Kullanıcı **İşlemler** sayfasından `PATCH /islemler/{id}/eslesme` ile eşleşmeyi kaldırır veya normal bir işlemi sonradan tekrarlayan kuralla eşleştirir. | Eşlenme durumu güncellenir; hesap bakiyesi ve aylık rapor anında güncellenir. Otomatik üretilen işlemde (`tekrarlayanIslemId != null`) ve ters tür eşleştirmesinde `422`, yabancı işlem/kuralda `404` döner. | API ve arayüz |
| ÇK-06 | Kullanıcı aynı hesap, kategori, gün, tutar, normalleştirilmiş açıklama ve kesişen dönemle ikinci tekrarlayan kural ekler veya günceller. | `409` döner ve ikinci kural oluşmaz. Kesişmeyen dönemler kabul edilir (`201`). | API |
| ÇK-07 | Paralel isteklerde aynı tekrarlayan kural ve ay için ikinci otomatik üretim denenir. | `uq_islemler_tekrarlayan_ay` tekilliği ve savepoint (`begin_nested()` + `IntegrityError`) sayesinde çift işlem oluşmaz ve `500` dönmez. | API ve DB |
| ÇK-08 | Kullanıcı aynı türde ve `casefold()` adla mevcut varsayılan veya özel kategori açmayı dener; yönetici yalnızca tekrarlayan kuralda kullanılan varsayılan kategoriyi silmeye/türünü değiştirmeye çalışır. | Her iki işlemde de `409` döner; yönetim listesinde `tekrarlayanSayisi` doğru gösterilir ve `silinebilir=false` olur. | API ve arayüz |

## Akışları tamamlanmış sayma

- API senaryoları iki farklı kullanıcı ve gerektiği yerde ortak varsayılan kategoriyle doğrulanır. Hatalı mutasyonların kayıtları değiştirmediği ayrıca sınanır.
- Arayüz senaryolarında ilgili sayfalardaki yükleme, boş ve hata durumları gözlemlenir. Başarılı kayıt hem API yanıtında hem de kullanıcının gördüğü listede veya özette doğrulanır.
- İlk geliştirme kontrolünde yeni kullanıcı kayıt olur, giriş yapar, hesap açar, elle işlem ekler ve işlemi listede görür. Banka akışının kontrolünde aynı kullanıcı iki banka hesabı profili oluşturur, birine Excel ve diğerine CSV dökümü yükler ve hareketleri iki profil üzerinden ayrı ayrı görür. Her iki kontrolde ikinci kullanıcıyla sahiplik doğrulanır.
- Tam teslim için O8’deki en az 15 pytest testi, en az beş yetki testi, `npx tsc --noEmit` ve `npm run build` koşulları geçerlidir.
