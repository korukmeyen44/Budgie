# Budgie teknik gereksinimleri

Kaynak: WP (IST4017) Dönem Projeleri, 2026–2027 Güz, §5.4–5.7 ve §7.1–7.2 (basılı s. 24–27 ve 33). Proje davranışları ve kullanıcının ek talepleri [ürün gereksinimlerinde](urun-gereksinimleri.md).

## Teknoloji yığını

| Katman | Araçlar |
| --- | --- |
| Önyüz | React 19, TypeScript, Vite, `react-router`, `recharts`, `react-markdown`, `remark-gfm` |
| Stil | Düz CSS, Flexbox ve Grid |
| Arka uç | Python 3.12, FastAPI, Pydantic 2, `openpyxl`, LangGraph, `langchain-core`, `langchain-google-genai`, `mcp`, `opentelemetry-api` |
| Kalıcılık | SQLAlchemy 2 (bildirimsel model ve `select()`), SQLite (`budgie.db` + `langgraph-checkpoint-sqlite` ile `budgie_asistan_checkpoint.db`) |
| Kimlik doğrulama | bcrypt, PyJWT, OAuth2 password akışı, pydantic-settings |
| Test | pytest, FastAPI `TestClient`, `npx tsc --noEmit` |
| Çalışma ortamı | Node.js 24 LTS (en az 22), npm, `venv` |

- Tarih biçimlendirme ve grafik gibi işlerde kullanılan ek kütüphaneler raporda gerekçeleriyle belirtilir. Aşağıdaki **"Çoklu Ajan Asistan Uzantısı ve Ek Kütüphane Gerekçeleri"** bölümünde asistan katmanı için eklenen Python ve JavaScript paketleri sabitlenmiş sürümleriyle açıklanmıştır.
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

## Çoklu ajan asistan uzantısı ve ek kütüphane gerekçeleri

Budgie, ürün gereksinimlerinde yer alan yapay zekâ destekli kişisel finans asistanı için çekirdek yığına ek olarak aşağıdaki Python ve JavaScript paketlerini kullanır.

### Eklenen Python kütüphaneleri (`sunucu/requirements.txt`)

| Paket ve sabitlenmiş sürüm | Kullanım amacı ve gerekçesi |
| --- | --- |
| `langgraph==1.3.5` | Adaptive Supervisor multi-agent grafını (`yonlendirici`, paralel `harcama_analisti`/`butce_planlayici`, `sentezleyici`, `dogrulayici`, `eylem_ajani`) ve yazma eylemleri için yerleşik `interrupt()` / `Command(resume=...)` HITL akışını yönetir. |
| `langgraph-checkpoint-sqlite==3.2.0` | `SqliteSaver` (`CheckpointYoneticisi`) ile oturum durumunu ve askıdaki HITL onaylarını ana `budgie.db` şemasından izole biçimde `budgie_asistan_checkpoint.db` dosyasında kalıcı saklar. |
| `langchain-core==1.9.5` | Standart `BaseMessage` mesaj tipleri, `StructuredTool` araç bağlama arayüzü ve `RunnableConfig` soyutlamasıyla graf ve testlerdeki sahte model (`FakeChatModel`) arayüzünü tek biçimde taşır. |
| `langchain-google-genai==4.6.0` | `GeminiModelSaglayici` içinde `ChatGoogleGenerativeAI` üzerinden hızlı (`gemini-2.5-flash`) ve güçlü (`gemini-2.5-pro`) Google Gemini modellerini tembel (lazy) biçimde başlatır; `GEMINI_API_KEY` yokken sunucu açılışını engellemez. |
| `openpyxl==3.1.5` | E4 banka dökümü içe aktarma kapsamında `.xlsx` Excel ekstrelerini okuyup ayrıştırmak (`sunucu/app/dokum_ayristirici.py`) için kullanılır. |
| `opentelemetry-api==1.46.1` | Asistan grafı ve araç çağrılarında yapısal izleme ve gözlemlenebilirlik (`sunucu/app/asistan/gunluk.py`) için hafif API katmanı olarak kullanılır. |

### Eklenen JavaScript kütüphaneleri (`istemci/package.json`)

| Paket ve bildirim / kurulu sürüm | Kullanım amacı ve gerekçesi |
| --- | --- |
| `recharts@^3.11.3` | Özet sayfasındaki ek analiz grafiklerini (aylık trend, kategori dağılımı, günlük kümülatif harcama ve bütçe karşılaştırma) çizer. **Z7 kapsamında zorunlu olan bütçe doluluk çubuğu (`ButceCubugu.tsx`) `recharts` kullanmaz; tamamen düz CSS ile çizilir.** |
| `react-markdown@^10.1.0` (kurulu `10.1.0`) | Asistan yanıtlarındaki Markdown metinlerini güvenli React öğelerine dönüştürür. Ham HTML render etme (`rehype-raw`) kesinlikle kullanılmaz ve kapalıdır. |
| `remark-gfm@^4.0.1` (kurulu `4.0.1`) | Dönemsel karşılaştırma, kategori özeti ve projeksiyon yanıtlarındaki GitHub Flavored Markdown (GFM) tablolarını ve listelerini biçimlendirir. |

### Asistan REST uç noktaları (`/asistan/*`)

Tüm `/asistan/*` uç noktaları `mevcut_kullanici` (JWT Bearer) ile korunur, `CamelModel` camelCase şemaları kullanır ve başkasının oturumunda istisnasız `404` döner.

| Metot | Yol | İstek / Yanıt | Hata kodları |
| --- | --- | --- | --- |
| `GET` | `/asistan/oturumlar` | Oturum listesi (`id`, `baslik`, `olusturulmaZamani`, `guncellenmeZamani`, `bekleyenOnayVarMi`, `sonMesajOzeti`). | `401` |
| `POST` | `/asistan/oturumlar` | İsteğe bağlı `{ baslik? }` ile yeni oturum açar (`201`). | `401`, `422` |
| `GET` | `/asistan/oturumlar/{oturum_id}` | Oturum bilgisi ve kronolojik `mesajlar` (`izOzeti`, `eylemTaslagi`, `eylemDurumu` dâhil). | `401`, `404` |
| `DELETE` | `/asistan/oturumlar/{oturum_id}` | Oturumu, mesajlarını ve checkpointer `thread_id` kayıtlarını siler (`204`). | `401`, `404` |
| `POST` | `/asistan/oturumlar/{oturum_id}/mesajlar` | `{ mesaj }` (`1..2000` karakter) alıp `text/event-stream` (buffered SSE: `durum`, `arac`, `metin`, `eylem_onayi`, `tamamlandi`, `hata`) döndürür. | `401`, `404`, `409`, `422`, `429` (`Retry-After`), `503` (`GEMINI_API_KEY` yoksa) |
| `POST` | `/asistan/oturumlar/{oturum_id}/eylem-karari` | `{ karar: "onayla" \| "reddet" }` ile bekleyen HITL taslağını yürütür veya iptal eder; güncellenen taslağı ve sonuç mesajını döndürür (`200`). | `401`, `404`, `409`, `422`, `429` (`Retry-After`) |

### Asistan React rotası ve ek veritabanı tabloları

| Bileşen / Tablo | Konum / Amaç |
| --- | --- |
| `/asistan` (`AsistanSayfasi`) | `istemci/src/App.tsx` içinde korumalı tam sayfa rota; sol sütunda oturum listesi, sağda güvenli Markdown sohbet akışı, canlı SSE durum şeridi, HITL onay kartları (`EylemOnayKarti`) ve açılır `AnalizIziPaneli`. |
| `asistan_oturumlari` | `budgie.db` içinde kullanıcıya ait sohbet oturumları (`id` UUID = LangGraph `thread_id`, `ON DELETE CASCADE`). |
| `asistan_mesajlari` | `budgie.db` içinde kullanıcı/asistan mesajları, `iz_ozeti_json`, `eylem_taslagi_json` ve `eylem_durumu` (`CHECK` + `ON DELETE CASCADE`). |

## Salt-okunur MCP katmanı uzantısı ve ek kütüphane gerekçeleri

Budgie, harici MCP istemcilerinin (Antigravity vb.) kişisel finans verilerini salt-okunur sorgulayabilmesi için çekirdek yığına ek olarak resmi MCP Python SDK'sını ekler.

### Eklenen Python ve JavaScript kütüphaneleri

| Paket ve sabitlenmiş sürüm | Konum | Kullanım amacı ve gerekçesi |
| --- | --- | --- |
| `mcp==2.4.0` | `sunucu/requirements.txt` | Resmi Model Context Protocol Python SDK 2.x (`MCPServer`, `TransportSecuritySettings`, `ToolAnnotations`, `CallToolResult`, `TextContent`). Streamable HTTP (`/mcp` ve `/mcp/`) üzerinden 8 salt-okunur aracı ve 4 Türkçe prompt şablonunu sunar; `FinansalAracServisi` ile sıfır kod tekrarı sağlar ve `GEMINI_API_KEY` gerektirmeden çalışır. |
| *(Ek npm paketi yok)* | `istemci/package.json` | İstemciye yeni bir JavaScript paketi eklenmemiştir; `ProfilSayfasi.tsx` içindeki MCP anahtarı yönetimi mevcut React 19 + `fetch` (`istemci/src/api/mcp.ts`) ve TypeScript (`istemci/src/tipler/mcp.ts`) altyapısını kullanır. |

### MCP ortam değişkenleri (`sunucu/.env` / `docker-compose.yml`)

| Değişken | Varsayılan değer | Açıklama |
| --- | --- | --- |
| `MCP_ETKIN` | `true` | `false` yapıldığında FastAPI lifespan'inde MCP sunucusu başlatılmaz ve `/mcp` yolu devre dışı bırakılır. |
| `MCP_HIZ_SINIRI` | `60` | Doğrulanmış kullanıcı (`kullanici:{id}`) başına pencere içi en fazla `/mcp` isteği. |
| `MCP_HIZ_PENCERE_SANIYE` | `60` | MCP kullanıcı ve kimlik doğrulama hız sınırlaması için kayan pencere süresi (saniye). |
| `MCP_KIMLIK_HIZ_SINIRI` | `20` | IP başına pencere içi en fazla başarısız `/mcp` kimlik doğrulama denemesi. |
| `MCP_IZINLI_HOSTLAR` | `localhost,localhost:*,127.0.0.1,127.0.0.1:*,sunucu,sunucu:*` | `TransportSecuritySettings.allowed_hosts` ile DNS rebinding koruması için izinli `Host` başlıkları listesi. |

### MCP yönetim ve protokol uç noktaları

| Metot | Yol | Kimlik / Davranış | Hata kodları |
| --- | --- | --- | --- |
| `GET` | `/auth/mcp-anahtarlari` | JWT Bearer (`mevcut_kullanici`). Kullanıcının PAT kayıtlarını ham anahtar ve özet olmadan en yeniden eskiye listeler. | `401` |
| `POST` | `/auth/mcp-anahtarlari` | JWT Bearer (`mevcut_kullanici`). `{ ad, gecerlilikGunu? }` alır; `bg_mcp_` PAT üretip ham anahtarı yalnız bu `201` yanıtında 1 kez döndürür (kullanıcı başına en fazla `10` anahtar). | `401`, `409`, `422` |
| `DELETE` | `/auth/mcp-anahtarlari/{anahtar_id}` | JWT Bearer (`mevcut_kullanici`). Kullanıcıya ait PAT kaydını kalıcı olarak siler (`204`); başkasının anahtarında `404` döner. | `401`, `404` |
| `POST` / `GET` / `DELETE` | `/mcp` (ve `/mcp/`) | `bg_mcp_` PAT Bearer (`McpKimlikAraKatmani`). `_McpYolYonlendirici` `307` yönlendirmesi üretmeden Streamable HTTP (`stateless_http=True`, `json_response=True`) katmanına iletir. | `401`, `429` (`Retry-After`), `503` |
| `POST` / `GET` / `DELETE` | `/api/mcp` (`istemci/nginx.conf`) | Nginx ters vekili `^/api/mcp/?$` yolunu `/mcp` olarak yeniden yazar (`proxy_buffering off`, `proxy_cache off`, `proxy_read_timeout 120s`). | `401`, `429`, `502`/`503` |

### MCP istemci görünümü ve veritabanı tablosu

| Bileşen / Tablo | Konum / Amaç |
| --- | --- |
| `/profil` (`ProfilSayfasi`) | `istemci/src/sayfalar/ProfilSayfasi.tsx` içinde korumalı rota; **MCP Erişim Anahtarları (Salt-Okunur)** kartıyla anahtar oluşturma, tek seferlik ham anahtar ve hazır Antigravity `mcp_config.json` kopyalama ve anahtar iptali sunar. |
| `mcp_anahtarlari` | `budgie.db` içinde PAT kayıtları (`id`, `kullanici_id`, `ad`, `anahtar_oneki`, `anahtar_ozeti` `UNIQUE`, `olusturulma_zamani`, `son_kullanilma_zamani`, `son_gecerlilik_zamani`; `ON DELETE CASCADE`). |
