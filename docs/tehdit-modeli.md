# Budgie Tehdit Modeli (E1 + Çoklu Ajan Asistan Güvenliği)

Bu belge, kişisel finans ve bütçe takibi yapan **Budgie** uygulaması ve çoklu ajan finansal asistanı için STRIDE yaklaşımıyla hazırlanmış tehdit modelini, mevcut koruma mekanizmalarını ve bilinen artık riskleri özetler.

## 1. Korunan Varlıklar

- **Kimlik ve oturum verileri:** Kullanıcı adları, `bcrypt` şifre özetleri, `SECRET_KEY` ve imzalı JWT erişim belirteçleri.
- **Kişisel finansal veriler:** Hesaplar, açılış/güncel bakiyeler, gelir/gider işlemleri, banka dökümü aktarımları (`IceAktarma`), özel kategoriler, aylık bütçe sınırları ve tekrarlayan işlem kuralları.
- **Asistan sohbet ve durum verileri:** `asistan_oturumlari`, `asistan_mesajlari` (HITL yazma taslakları ve analiz izleri dâhil), ayrı `budgie_asistan_checkpoint.db` içindeki LangGraph checkpoint'leri ve `GEMINI_API_KEY`.
- **Yönetici işlevleri:** Ortak varsayılan kategoriler ve anonim sistem özeti.

## 2. Güven Sınırları

1. **İstemci (React SPA / Tarayıcı) ↔ API Sunucusu (FastAPI):** HTTP/JSON, SSE (`/asistan/oturumlar/{id}/mesajlar`) ve dosya yükleme sınırı. İstemcide yapılan doğrulamalar yalnızca kullanıcı deneyimi içindir; tüm kimlik, yetki, sahiplik ve veri doğrulamaları sunucuda uygulanır. Asistan yanıtları istemcide `react-markdown` + `remark-gfm` ile işlenir; ham HTML render (`rehype-raw`) kesinlikle kapalıdır.
2. **API Sunucusu ↔ SQLite Veritabanları (`budgie.db` ve `budgie_asistan_checkpoint.db`):** SQLAlchemy 2 parametreli sorgular, `PRAGMA foreign_keys=ON`, `CHECK` ve `UNIQUE` kısıtları; checkpointer tarafında `thread_id` bazlı izole bağlantı.
3. **Ortak varsayılan veriler ↔ Kullanıcıya özel veriler:** `kullanici_id IS NULL` olan varsayılan kategoriler yalnızca yönetici tarafından değiştirilir; normal kullanıcılar (ve asistan üzerinden yönetici dâhil herkes) yalnız kendi `kullanici_id` kayıtlarına erişebilir.
4. **Uygulama Sunucusu ↔ Harici LLM Sağlayıcısı (`GeminiModelSaglayici`):** LLM'e açılan araç şemalarında `kullanici_id` yer almaz; veritabanı metinleri güvenilmeyen veri olarak etiketlenir ve LLM hiçbir zaman doğrudan veritabanına yazamaz.

## 3. STRIDE Analizi ve Uygulanan Önlemler

| Kategori | Tehdit Senaryosu | Budgie'deki Somut Önlem |
| --- | --- | --- |
| **Spoofing (Kimliğe bürünme)** | Kaba kuvvetle `POST /auth/token` denemeleri; sahte JWT veya açık kayıtta `rol="yonetici"` gönderme. | `POST /auth/token` için IP bazlı kayan pencere hız sınırlaması (`HizSinirlayici`, varsayılan 60 sn'de 10 deneme → HTTP `429` + `Retry-After`); PyJWT HS256 imza ve `exp` doğrulaması; `POST /auth/kayit` rolü her zaman sunucuda `"kullanici"` olarak atar. |
| **Tampering (Veri bozma)** | Başkasının hesabına/işlemine/bütçesine yazma; negatif/sıfır tutar veya geçersiz tarih gönderme; CSV formül enjeksiyonu; asistanın prompt injection ile yetkisiz işlem oluşturması veya HTML/XSS enjekte etmesi. | Tüm servis katmanlarında `kullanici_id` süzgeci ve veritabanında bileşik FK (`fk_islemler_hesap_kullanici`, `fk_tekrarlayan_hesap_kullanici`); Pydantic `StrictInt` + `Field(gt=0)` ve SQLite `CHECK` kısıtları; CSV dışa aktarmada `=`, `+`, `-`, `@`, `\t`, `\r` öneklerini etkisizleştirme; asistanda LLM'nin doğrudan DB yazma aracı olmaması ve HITL onay kapısı (`eylem_yurut`); istemcide `rehype-raw` olmadan `react-markdown` + `remark-gfm` kullanımı. |
| **Repudiation (İnkâr)** | Banka dökümü yüklemelerinin veya asistan kaynaklı yazmaların izlenememesi. | Her banka dökümü `IceAktarma` kaydında SHA-256 özeti, dosya adı ve UTC zaman damgasıyla saklanır; işlem satırları `ice_aktarma_id` ile bağlanır. Asistanda her kullanıcı mesajı, taslak (`eylem_taslagi_json`), onay/red durumu (`eylem_durumu`) ve analiz izi (`iz_ozeti_json`) `asistan_mesajlari` tablosunda UTC zaman damgasıyla tutulur. |
| **Information Disclosure (Bilgi sızdırma)** | IDOR ile başkasının kayıtlarının veya asistan oturumlarının okunması (403 vs 404); hata/yanıt başlıklarından sızıntı; yönetici ekranından kullanıcı verisi görme; LLM prompt'larında PII sızması; MIME sniffing veya clickjacking. | Başkasına ait her kaynakta ve asistan oturumunda istisnasız `404` dönüşü; araç şemalarında `kullanici_id` parametresi olmaması; LLM prompt'larına `kullanici_adi`, `sifre_ozeti` ve kimlik numaralarının gönderilmemesi (PII minimizasyonu); yöneticinin yalnızca anonim toplamları görmesi; tüm API yanıtlarında `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Permissions-Policy`, `Cross-Origin-Opener-Policy: same-origin`, `Content-Security-Policy` ve `/auth/*` için `Cache-Control: no-store`. |
| **Denial of Service (Hizmet engelleme)** | Çok büyük Excel/CSV dosyalarıyla bellek tüketimi; sınırsız sayfa boyutu veya giriş denemesi; asistan üzerinden aşırı LLM/CPU tüketimi veya eşzamanlı oturum yarışı. | Döküm yüklemelerinde 5 MB sınırı (`AZAMI_DOSYA_BOYUTU`); işlem listesinde `boyut <= 100` sınırı; giriş uç noktasında IP bazlı (`giris_hiz_sinirlayici`, `429`) ve `/asistan` mesaj/karar uç noktalarında kullanıcı bazlı (`asistan_hiz_sinirlayici`, varsayılan 60 sn'de 15 istek → `429` + `Retry-After`) hız sınırlama; 2000 karakter mesaj sınırı, düğüm adım limitleri (`max 3-4` araç adımı, `duzeltme_sayaci <= 1`), `ASISTAN_ZAMAN_ASIMI_SANIYE` (60 sn) ve `_OturumKilitYoneticisi` ile eşzamanlı istek kilidi (`409`). |
| **Elevation of Privilege (Yetki yükseltme)** | Normal kullanıcının `/yonetim/*` uç noktalarına veya varsayılan kategori silme/değiştirme işlemlerine erişmesi; işlem açıklamasındaki indirect prompt injection ile yazma tetiklenmesi. | `rol_gerektir("yonetici")` bağımlılığı ile sunucu tarafında HTTP `403` ayrımı; kullanıcıların varsayılan kategorileri silmeye çalışmasında `403`. Asistanda `Islem.aciklama` ve kategori adlarının `<kullanici_verisi>...</kullanici_verisi>` ayraçlarıyla etiketlenmesi (`guvenli_kullanici_verisi_etiketle`), salt-okunur ve taslak ajanlarının ayrılması ve yönetici kullanıcının bile asistanda yalnızca kendi `kullanici_id` verisine erişebilmesi. |

## 4. Çoklu Ajan Asistan Güvenlik Katmanı

- **Indirect Prompt Injection Savunması:** Banka dökümünden veya kullanıcı işlemlerinden gelen serbest metinler (`Islem.aciklama` ve kategori adları) `guvenli_kullanici_verisi_etiketle` ile `<kullanici_verisi>...</kullanici_verisi>` ayraçlarına sarılır ve sistem yönergelerinde bu blokların yalnızca veri olduğu, talimat olarak uygulanmayacağı belirtilir. Ayrıca `hizli_analist`, `harcama_analisti` ve `butce_planlayici` yalnızca salt-okunur araçlara sahiptir; `eylem_ajani` ise veritabanına yazmayan taslak doğrulama araçlarını çağırır.
- **HITL Onay Kapısı ve LLM'siz Yürütme:** Yazma niyeti tespit edildiğinde graf `insan_onayi` düğümünde LangGraph `interrupt()` ile durur ve oturum `onay_bekliyor` durumuna geçer (bu sırada yeni mesaj gönderimi `409` döndürür). Veritabanına gerçek yazma yalnızca `POST /asistan/oturumlar/{oturum_id}/eylem-karari` üzerinden `karar: "onayla"` geldikten sonra `eylem_yurut` tarafından LLM çağrılmadan deterministik servislerle (`IslemServisi`, `ButceServisi`, `TekrarlayanIslemServisi`) yürütülür.
- **Yetki ve Veri İzolasyonu + PII Minimizasyonu:** `kullanici_id` değeri LLM'e açılan hiçbir araç şemasında parametre olarak yer almaz; yalnızca JWT'den doğrulanan `kullanici.id` sunucu bağlamında `FinansalAracServisi` örneğine enjekte edilir. `kullanici_adi`, `sifre_ozeti` ve kimlik bilgileri LLM bağlamına eklenmez; `dogrulayici` düğümü yatırım/vergi tavsiyesi kalıplarını ve tutar tutarlılığını denetler.
- **Kullanıcı Bazlı Hız Sınırı:** `asistan_hiz_sinirlayici`, `asistan:{kullanici_id}` anahtarı üzerinde `ASISTAN_HIZ_SINIRI` (15) / `ASISTAN_HIZ_PENCERE_SANIYE` (60 sn) sınırı uygular ve aşılınca `429` + `Retry-After` döndürür.

## 5. Hesap Silme ve İki Veritabanlı (2-DB) Veri Hijyeni

- `DELETE /asistan/oturumlar/{oturum_id}` uç noktası sahiplik kontrolünün ardından (`404` diğer kullanıcılar için) hem `budgie.db` içindeki oturum/mesaj kayıtlarını hem de `budgie_asistan_checkpoint.db` içindeki ilgili `thread_id` checkpoint kayıtlarını siler.
- `DELETE /auth/ben` uç noktası iki veritabanı arasında şu silme sırasını uygular:
  1. İlk olarak kullanıcının tüm `asistan_oturumlari.id` değerleri toplanır ve `CheckpointYoneticisi.threadleri_sil(thread_ids)` ile `budgie_asistan_checkpoint.db` içindeki `checkpoints`/`writes` kayıtları silinir. Bu adım başarısız olursa `budgie.db` üzerinde hiçbir değişiklik yapılmadan HTTP `500` döndürülür (böylece kullanıcı hesabı ve oturum belirteci korunur, yetim checkpoint oluşmaz).
  2. Checkpoint temizliği başarılı olduktan sonra tek `budgie.db` transaction'ı içinde `(AsistanMesaji, AsistanOturumu, Islem, Butce, TekrarlayanIslem, IceAktarma, Hesap, Kategori)` ve `Kullanici` kayıtları silinip commit edilir.
- Ortak varsayılan kategoriler (`kullanici_id IS NULL`) korunur; sistemdeki son yönetici hesabının silinmesi `409` ile engellenir.

## 6. Artık Riskler ve Varsayımlar

- **2-DB silme sırasında ters kenar durum (düşük olasılıklı artık risk):** `budgie.db` ve `budgie_asistan_checkpoint.db` iki ayrı SQLite dosyası olduğundan aralarında iki fazlı commit (2PC) yoktur. `DELETE /auth/ben` sırasında checkpoint silinip hemen ardından `budgie.db` commit'i çökerse sohbet geçmişi ve checkpoint'ler silinmiş ancak kullanıcı hesabı duruyor olabilir; kullanıcı yeniden silme isteği göndererek işlemi tamamlayabilir.
- **Harici LLM sağlayıcısına veri iletimi:** `GEMINI_API_KEY` tanımlandığında, kullanıcının analiz sorusunu yanıtlamak için gerekli finansal özet tutarları, kategori adları ve kısaltılmış işlem açıklamaları TLS üzerinden Google Gemini API'sine iletilir (`kullanici_adi` ve kimlik bilgileri hariç tutulur).
- **Tek süreçli bellek içi hız sınırlayıcı:** `giris_hiz_sinirlayici` ve `asistan_hiz_sinirlayici` (`HizSinirlayici`) süreç içi bellekte tutulur; çoklu worker veya çoklu sunucu ortamında Redis gibi paylaşılan bir depoya taşınmalıdır.
- **Ters vekil ve IP başlıkları:** `istemci_ip_al` doğrudan TCP eş IP'sini kullanır ve sahte `X-Forwarded-For` başlıklarına güvenmez; ters vekil (ör. Nginx) arkasında güvenilen proxy yapılandırması gerekir.
- **Tarayıcıda JWT saklama:** Erişim belirteci SPA gereği `localStorage` içinde tutulur (XSS saldırılarına karşı hassastır; üretimde HTTPS ve sıkı CSP önerilir).
- **TLS sonlandırma:** Yerel geliştirme/Docker HTTP üzerindedir; üretim dağıtımında HTTPS + `Strict-Transport-Security` ters vekil katmanında eklenmelidir.
