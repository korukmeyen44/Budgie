# Budgie — Teknik Mimari Sunum Metni

**Hazırlayan:** Atagün Körükmez  
**Kurum:** Karadeniz Teknik Üniversitesi · Fen Fakültesi, Bilgisayar Bilimleri  
**Dönem:** 2026–2027 Güz Dönemi  
**Toplam Slayt:** 15 Slayt  
**Tahmini Süre:** ~12–15 dakika (canlı demo hariç)

---

## Slayt 1 — Kapak: Budgie Teknik Mimari Sunumu *(~30 sn)*

> Merhaba hocam, değerli dinleyiciler. Ben Atagün Körükmez. Bugün dönem projem olan **Budgie**’nin teknik mimarisini, veri modelini, geliştirme sürecindeki kritik tasarım kararlarını, çoklu ajan yapay zekâ asistanını ve salt-okunur MCP entegrasyon katmanını aktaracağım.
>
> Budgie; kullanıcının birden fazla banka, nakit ve kredi hesabını tek merkezde birleştiren, FastAPI ve React tabanlı modüler monolit mimari üzerine kurulu, LangGraph çoklu ajan asistanı ve standart MCP desteği sunan bir kişisel finans uygulamasıdır. Projeyi 10 ana modül, 10 ilişkisel veritabanı tablosu, 11 yapay zekâ aracı ve 159 otomatik test ile uçtan uca tamamladım.

*(Sonraki slayta geçmek için `→` veya `Space` tuşuna basılır — kapaktaki Budgie kuşu parayı bırakıp kanat çırparak uçar, para düşer ve 2. slayta geçilir.)*

---

## Slayt 2 — Problem: Dağınık Finansal Veri ve Manuel Takip Yükü *(~45 sn)*

> Öncelikle hangi problemi çözdüğümüzle başlayalım. Günlük hayatta kişisel finans takibini zorlaştıran dört temel sorun var:
>
> 1. **Dağınık hesap ekosistemi:** Banka hesapları, kredi kartları ve nakit harcamalar farklı uygulamalarda tutulduğu için gerçek net nakit akışını tek bakışta görmek zorlaşıyor.
> 2. **Standart dışı döküm dosyaları:** Her bankanın verdiği CSV veya Excel dökümü farklı sütun adlarına, tarih biçimlerine ve tutar formatlarına sahip; bunları elle birleştirmek hem zaman alıyor hem de hataya çok açık.
> 3. **Tekrarlayan ödemelerde çift sayım riski:** Kira, fatura veya abonelik gibi düzenli ödemeler hem kural olarak hem de banka dökümünden geldiğinde aynı harcama iki kez sayılabiliyor.
> 4. **Karar destek eksikliği:** Ham işlem satırlarına bakarak *"Ay sonunda bütçemi aşar mıyım?"* ya da *"Hedeflediğim tasarrufa kaç ayda ulaşırım?"* sorularına doğrudan yanıt almak mümkün olmuyor.
>
> Budgie’nin temel hedefi; tüm bu hareketleri tek bir güvenilir ilişkisel modelde toplamak, kuruş düzeyinde hatasız analiz etmek ve yapay zekâ katmanını kontrollü biçimde devreye almaktır.

---

## Slayt 3 — Çözüm: Tek Merkez, Analiz Ekranları ve AI Destekli Karar Alma *(~50 sn)*

> Budgie bu dört sorunu birbirine entegre üç katmanla çözüyor:
>
> - **İlk katman, tek merkezde hesap toplama:** Kullanıcı tüm nakit, banka ve kredi hesaplarını tek çatıda topluyor. CSV ve Excel dökümleri ayrıştırılıp önizlendikten sonra atomik olarak kaydediliyor; `dosya_sha256`, satır parmak izi ve tekrarlayan kural eşleştirmesiyle mükerrer kayıt engelleniyor.
> - **İkinci katman, otomatik analiz ekranları:** Gelir, gider, net durum ve kategori kırılımları tek SQL sorgusuyla hesaplanıyor. Bütçe doluluk çubukları tam **%80** eşiğinde turuncu uyarı, **%100** eşiğinde ise kırmızı aşım göstergesi veriyor. Eşlenen satırlar toplam dışı bırakılıyor ama denetim izi için silinmeden saklanıyor.
> - **Üçüncü katman, AI destekli karar alma:** Uygulama içi `/asistan` ekranında LangGraph çoklu ajan analizi, ay sonu projeksiyonu, tasarruf simülasyonu ve insan onaylı (HITL) kayıt akışı bulunuyor. Buna ek olarak `/mcp` üzerinden harici istemcilere %100 salt-okunur erişim açılıyor. Kritik bir kuralımız var: **LLM asla kendi başına aritmetik hesap yapmaz; tüm sayılar sunucudaki tam sayı kuruş verilerinden gelir.**
>
> Ayrıca gizlilik öncelikli rol ayrımı uyguladık: yönetici rolü dahi kullanıcıların kişisel işlemlerini göremez. Ve sistem `GEMINI_API_KEY` olmasa bile tüm çekirdek web modülleriyle ve MCP katmanıyla eksiksiz çalışır.

---

## Slayt 4 — Teknoloji Yığını ve Katman Yapısı *(~50 sn)*

> Teknoloji seçiminde güncel, tip güvenli ve sürdürülebilir standartları tercih ettik:
>
> - **Ön yüzde** TypeScript 5.9, React 19, React Router 7 ve Vite 8 kullandık. Oturum yönetimini Context API ile kurduk, canlı asistan akışı için SSE ayrıştırıcısı yazdık ve XSS riskine karşı `react-markdown` içinde ham HTML render’ını kapalı tuttuk.
> - **Arka yüzde** Python 3.12, FastAPI, modern `select(...)` ve `Mapped` sözdizimiyle SQLAlchemy 2 ve Pydantic 2 yer alıyor. Kimlik doğrulamada PyJWT (HS256) ve bcrypt, Excel ayrıştırmada `openpyxl` kullandık.
> - **AI ve MCP katmanında** LangGraph 1.3, resmi `mcp 2.4.0` SDK’sı ve iki farklı Gemini modelini görev ayrımıyla kullandık: hızlı yönlendirme ve araç çağrılarında **Gemini Hydrogen**, derin analiz sentezinde **Gemini Helium**. LangGraph durumlarını ise ayrı bir SQLite checkpoint veritabanında izole ettik.
> - **Veri, dağıtım ve test tarafında** iki ayrı SQLite dosyası, `proxy_buffering off` yapılandırmalı Nginx ters vekil, Docker Compose, 3 aşamalı GitHub Actions CI hattı ve 159 pytest testimiz bulunuyor.

---

## Slayt 5 — Uçtan Uca Çalışma Mantığı *(~50 sn)*

> Bu diyagramda bir verinin sisteme girişinden yapay zekâ çıktısına kadar nasıl aktığını uçtan uca görüyoruz.
>
> Kullanıcı bir banka dökümü yüklediğinde önce `dosya_sha256` ve satır parmak izi ile mükerrerlik denetlenir; aynı dosya tekrar yüklenirse `409 Conflict` ile reddedilir. Ardından mevcut tekrarlayan kurallarla çakışan satırlar önizlemede işaretlenir ve kullanıcı onayladığında `eslendi=true` bayrağıyla kaydedilir.
>
> Tüm analiz ekranları — `OzetSayfasi` ve `ButcelerSayfasi` — yalnızca `eslendi=False` kayıtlarını tek SQL sorgusuyla okuyarak çift sayımı önler. En sağda ise mimarimizin en önemli yeniden kullanım noktası var: tek bir **`FinansalAracServisi`**, hem uygulama içi `/asistan` kanalını hem de harici `/mcp` kanalını sıfır kod tekrarıyla besler.

---

## Slayt 6 — Klasör Yapısı ve Katmanlı Dizin Düzeni *(~40 sn)*

> Depo organizasyonunda sorumluluk sınırlarını klasör yapısına doğrudan yansıttık.
>
> Sol tarafta `sunucu/app` altında her iş alanı kendi modülünde duruyor: kimlik, hesaplar, kategoriler, içe aktarma, işlemler, bütçeler, tekrarlayan ve yönetim. Yapay zekâ asistanı `app/asistan/` altında 9 dosyada, MCP sunucusu ise `app/mcp_sunucu/` altında 4 dosyada tamamen izole edildi. Testler `sunucu/tests/` altında 20 modül ve 159 testten oluşuyor.
>
> Sağ tarafta `istemci/src` içinde 12 tipli API istemcisi, oturum bağlamı, 6 ortak bileşen — özellikle `AnalizIziPaneli`, `EylemOnayKarti` ve `McpAnahtarlariKarti` — ve 12 sayfa rotası temiz bir katmanlama izliyor.

---

## Slayt 7 — Katmanlı Sistem Mimarisi ve Dağıtım Topolojisi *(~50 sn)*

> Dağıtım tarafında 5 katmanlı bir yapı kurduk. Docker ortamında tüm trafik önce Nginx ters vekilinden geçer. Burada önemli bir teknik detay var: `/api/asistan/` üzerinden akan SSE yanıtlarının ve `/api/mcp` Streamable HTTP akışlarının tamponlanmaması için Nginx’te `proxy_buffering off` tanımladık.
>
> FastAPI uygulama katmanında middleware sırası özellikle korunur. `_McpYolYonlendirici` sayesinde `/mcp` ve `/mcp/` istekleri `307` yönlendirmesi üretmeden doğrudan MCP ASGI alt uygulamasına geçer.
>
> Kalıcılık katmanında ise çekirdek finansal veriler `budgie.db` içinde, LangGraph konuşma ve kesinti durumları ise ayrı `budgie_asistan_checkpoint.db` dosyasında tutulur. Böylece yapay zekâ checkpoint yazımları ana finansal tabloları kilitlemez.

---

## Slayt 8 — Neden Modüler Monolit? 10 Modülün Sorumluluk Haritası *(~55 sn)*

> Mimaride sık sorulan bir soru: *"Neden mikroservis yerine modüler monolit tercih ettiniz?"*
>
> Bunun dört somut sebebi var:
> 1. **ACID tutarlılık:** Döküm yükleme, çakışma eşleştirme ve hesap silme gibi işlemler tek ilişkisel transaction içinde güvenle çalışıyor.
> 2. **Sıfır ağ gecikmesi:** Modüller HTTP yerine doğrudan Python servis arayüzleriyle haberleşiyor.
> 3. **Yalın operasyon:** Tek backend konteyneri, tek sağlık kontrolü ve düşük bakım maliyeti.
> 4. **Geleceğe hazırlık:** Her modül yalnızca kendi tablosuna yazar. Örneğin İçe Aktarma modülü doğrudan işlem tablosuna yazmaz; sahipliği *Hesaplar*’dan doğrular, kaydı *İşlemler* servisi üzerinden açar. İleride `asistan` veya `mcp_sunucu` bağımsız servise ayrılmak istenirse sınırları şimdiden hazır.
>
> Sağ tarafta bu sorumluluk paylaşımını 10 modül bazında özetledik: 8 çekirdek finans ve yönetim modülü ile 2 yapay zekâ / MCP modülü.

---

## Slayt 9 — Veritabanı ER Diyagramı *(~55 sn)*

> Veri modelimiz `budgie.db` içinde 10 ilişkisel tablodan oluşuyor ve bütünlük kurallarını sadece Python koduna bırakmayıp doğrudan SQLite düzeyinde zorladık:
>
> - **Bileşik yabancı anahtarlar (Composite FK):** Örneğin `(hesap_id, kullanici_id)` bağı sayesinde bir kullanıcının başka bir kullanıcının hesabına işlem yazması veritabanı seviyesinde imkânsız hale geliyor.
> - **Tam sayı kuruş (`*_kurus`):** Tüm parasal tutarlar `INTEGER` ve `CHECK > 0` kısıtıyla tutulur; kayan nokta yuvarlama hatası sıfırdır.
> - **Eşzamanlılık ve tekillik kısıtları:** `uq_butceler_kullanici_kategori_ay` ve `uq_islemler_tekrarlayan_ay` indeksleri aynı ay için çift bütçe veya çift tekrarlayan kayıt oluşmasını engeller.
> - **Silme politikaları:** Kullanımda olan kategori silinmek istenirse `RESTRICT` (`409`) döner; tekrarlayan kural silinirse geçmiş işlemler korunur ve referans `SET NULL` olur.
>
> Sağdaki kesikli çerçevede ise LangGraph’ın izole `checkpoint.db` dosyası ve MCP anahtarlarının bu şemayla ilişkisi görülüyor.

---

## Slayt 10 — Çoklu Ajan AI Asistan (LangGraph & HITL) *(~1 dk)*

> Uygulama içi asistanımızda tek bir devasa ajan yerine **Adaptive Supervisor** mimarisi kurduk.
>
> Kullanıcı mesajı geldiğinde ilk olarak **Gemini Hydrogen** tabanlı yönlendirici soruyu dört yoldan birine ayırır:
> 1. Finans kapsamı dışındaysa kibarca reddeder.
> 2. Basit bir bakiye veya özet sorusuysa hızlı sorgu yolundan tek adımda yanıtlar.
> 3. Derin analiz gerekiyorsa **paralel fan-out** ile `harcama_analisti` ve `butce_planlayici` uzmanlarını ayrı kısa ömürlü SQLite oturumlarıyla eşzamanlı çalıştırır; ardından bulguları **Gemini Helium** sentezler.
> 4. İşlem, bütçe veya tekrarlayan kural oluşturma gibi bir yazma talebi varsa **HITL (Human-in-the-Loop)** akışına girer: LLM veritabanına doğrudan yazmaz, yalnızca doğrulanmış bir taslak üretir ve `interrupt()` ile grafı duraklatır. Kullanıcı arayüzde **[Onayla]** butonuna bastığında, LLM hiç devreye girmeden deterministik `eylem_yurut` fonksiyonu kaydı tamamlar.
>
> Son olarak yanıt, sayısal tutarlılığı denetleyen `dogrulayici` düğümünden geçtikten sonra SSE ile canlı akar ve hangi araçların kullanıldığı `AnalizIziPaneli` içinde kullanıcıya şeffafça gösterilir.

---

## Slayt 11 — Salt-Okunur MCP Katmanı (`/mcp`) ve Sıfır Kod Tekrarı *(~55 sn)*

> Uygulama içi asistanın yanında Budgie’yi standart **Model Context Protocol (MCP)** ile harici AI istemcilerine — örneğin Antigravity’ye — açtık.
>
> Burada üç temel güvenlik ve mimari ilkemiz var:
> - **Sıfır kod tekrarı:** `FinansalAracServisi` hiçbir LangChain veya LangGraph bağımlılığı taşımadığı için hem `/asistan` hem `/mcp` aynı iş mantığını doğrudan çağırır.
> - **Güvenli PAT yaşam döngüsü:** Kullanıcı Profil ekranından 256-bit rastgele `bg_mcp_` anahtarı üretir (kullanıcı başına en fazla 10 anahtar). Anahtar yalnız oluşturulduğu anda bir kez gösterilir; veritabanında sadece SHA-256 özeti ve 14 karakterlik öneki saklanır, doğrulama sabit süreli `hmac.compare_digest` ile yapılır.
> - **Kesin kimlik ayrımı ve sıfır LLM bağımlılığı:** Web JWT’si `/mcp` uç noktasında, MCP anahtarı ise REST API’de `401` ile reddedilir. Her istek `ContextVar` ile izole edilir ve `GEMINI_API_KEY` olmasa bile tüm MCP araçları doğrudan SQLite ve Python hesaplamalarıyla çalışır.

---

## Slayt 12 — MCP ve AI Asistan Araç Kataloğu *(~50 sn)*

> Bu slaytta geliştirdiğimiz 11 araç ve 4 hazır prompt şablonunu bir arada görüyoruz.
>
> Sol tarafta **8 ortak salt-okunur araç** yer alıyor: hesap bakiyeleri, kategoriler, aylık özet, dönem karşılaştırma, işlem arama, tekrarlayan işlemler, ay sonu projeksiyonu ve tasarruf simülasyonu. MCP tarafında bunların tamamı `readOnlyHint=True`, `destructiveHint=False` ve `idempotentHint=True` olarak işaretlidir.
>
> Sağ üstte yalnızca uygulama içi `/asistan` tarafından kullanılabilen **3 HITL taslak aracı** bulunuyor: işlem ekleme, bütçe ve tekrarlayan kural taslağı. Bunlar kesinlikle MCP’ye açılmaz ve doğrudan yazma yapmaz.
>
> Sağ altta ise harici MCP istemcilerinin tek tıkla kullanabileceği **4 Türkçe prompt şablonu** yer alıyor: aylık durum özeti, harcama trendi ve anomali, ay sonu bütçe riski ve tasarruf hedefi planı.

---

## Slayt 13 — Güvenlik Sertleştirme (STRIDE) *(~1 dk)*

> Güvenliği sonradan eklenen bir yama değil, **STRIDE tehdit modeli** ile sistematik bir tasarım parçası olarak ele aldık:
>
> - **Spoofing:** PyJWT HS256, bcrypt parola özeti, kayıtta sunucu tarafında sabit `"kullanici"` rolü ve 256-bit PAT + `hmac.compare_digest`.
> - **Tampering:** Bileşik FK, Pydantic `StrictInt`, SQLite `CHECK` kısıtları, CSV dışa aktarmada formül enjeksiyonu (`=,+,-,@`) koruması ve MCP’de DNS rebinding engeli (`MCP_IZINLI_HOSTLAR`).
> - **Repudiation:** Dökümlerde `dosya_sha256` ve UTC zaman damgası, asistan taslak/onay kayıtları ve yapılandırılmış MCP olay günlükleri.
> - **Information Disclosure:** Başkasına ait her kaynakta istisnasız `404` (IDOR koruması), yönetici rolünde kişisel veri gizliliği, CSP, `X-Frame-Options: DENY` ve loglarda otomatik PAT maskeleme.
> - **Denial of Service:** 5 MB dosya limiti, kayan pencere hız sınırları (`429 + Retry-After`), asistan oturum kilidi (`409`), adım limiti ve 60 saniye zaman aşımı.
> - **Elevation of Privilege:** Kesin rol kontrolü (`403`), banka açıklamalarının `<kullanici_verisi>` ayraçlarıyla sarılarak **Indirect Prompt Injection**’a karşı izole edilmesi ve Markdown’da ham HTML’in kapalı olması.
>
> Ayrıca hesap silmede (`DELETE /auth/ben`) iki veritabanlı temizlik hijyeni uyguladık: önce checkpoint veritabanındaki konuşma izleri silinir, ardından tek transaction içinde ana veritabanındaki tüm kullanıcı kayıtları temizlenir.

---

## Slayt 14 — Geliştirme Adımları ve Kritik Yol Ayrımları *(~50 sn)*

> Projeyi 5 fazda artımlı olarak geliştirdik: çekirdek altyapı, temel finans modülleri, STRIDE güvenlik ve CI sertleştirmesi, LangGraph çoklu ajan asistanı ve son olarak salt-okunur MCP katmanı.
>
> Süreç boyunca verdiğimiz beş kritik mimari karar tablodaki gibi:
> 1. `float` yerine **tam sayı `*_kurus`** — sıfır yuvarlama hatası için.
> 2. Mikroservis yerine **modüler monolit** — ACID bütünlük ve yalın operasyon için.
> 3. Çakışan döküm satırını silmek yerine **`eslendi=true` bayrağı** — denetim izini korumak ve geri alınabilirlik için.
> 4. Tek veritabanı yerine **ayrı `checkpoint.db`** — şema izolasyonu ve SQLite kilit çakışmasını önlemek için.
> 5. MCP’ye yazma yetkisi vermek yerine **%100 salt-okunur + ortak servis** — harici ajan güvenliği ve sıfır kod tekrarı için.

---

## Slayt 15 — Canlı Demo Senaryosu ve Kapanış *(~35 sn)*

> Şimdi dilerseniz canlı demo ile dört kısa adımda sistemi göstereyim:
> 1. JWT ile giriş yapıp bir banka profiline CSV/Excel dökümü yükleyeceğiz ve tekrarlayan kural çakışma eşleştirmesini göreceğiz.
> 2. Tek-SQL Aylık Özet ekranı ile `%80 / %100` eşikli bütçe çubuklarını inceleyeceğiz.
> 3. `/asistan` sayfasında derin harcama analizi, canlı SSE akışı, Analiz İzi paneli ve insan onaylı (HITL) kayıt akışını göstereceğiz.
> 4. Son olarak `/profil` ekranından bir `bg_mcp_` anahtarı üretip harici istemciden salt-okunur MCP araç çağrısı çalıştıracağız.
>
> Dinlediğiniz için teşekkür ederim. Mimari, veri modeli, güvenlik kararları, çoklu ajan akışı veya MCP katmanı hakkında sorularınızı alabilirim.

---

## Olası Soru-Cevap (Jüri İçin Kısa Notlar)

- **Neden SQLite seçtiniz, PostgreSQL’e geçilebilir mi?**  
  Akademik dönem projesi ve tek sunuculu kişisel finans kullanımı için sıfır kurulum maliyetiyle ideal. Tüm sorgular SQLAlchemy 2 ORM + standart SQL kısıtlarıyla yazıldığı için bağlantı dizesi değiştirilerek PostgreSQL’e geçiş minimum eforla mümkündür.
- **LLM yanlış sayı uydurursa (halüsinasyon) nasıl önleniyor?**  
  Araçların tamamı deterministik `*_kurus` verisi döner; yanıt kullanıcıya SSE ile akmadan önce `dogrulayici` düğümünden geçer ve kullanılan araç izi `AnalizIziPaneli`’nde gösterilir. Yazma işlemleri ise LLM tarafından değil, kullanıcı onayından sonra deterministik `eylem_yurut` fonksiyonuyla yapılır.
- **MCP neden sadece salt-okunur?**  
  Harici AI istemcilerinde (IDE veya sohbet ajanları) dolaylı prompt injection ya da yanlış araç çağrısıyla finansal kayıtların değiştirilmesini önlemek için yazma yetkisi tamamen kapatıldı; yazma yalnızca uygulama içi HITL onay akışına bırakıldı.
