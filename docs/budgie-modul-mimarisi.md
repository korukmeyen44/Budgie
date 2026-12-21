# Budgie modül mimarisi

| Alan | Değer |
| --- | --- |
| Proje | Budgie · `school-project` |
| Mimari karar | Modüler monolit |
| Karar durumu | Modül sorumlulukları onaylandı |
| İlk geliştirme kontrolü | Kayıt → giriş → hesap oluşturma → elle işlem ekleme → işlemi listede görme |
| İlk banka aktarımı kontrolü | Giriş → banka hesabı profili oluşturma → CSV veya Excel dökümü yükleme → hesaba ait işlemleri görme |

## Mimari karar ve gerekçe

Budgie ilk sürümde tek backend olarak dağıtılır ve ortak bir ilişkisel veritabanı kullanır. İş kuralları modüllere göre ayrılır. Böylece küçük bir ekip tek uygulamayı geliştirip çalıştırırken dosya biçimi, işlem kaydı ve bütçe kuralları ayrı yerlerde değişebilir. Veritabanının paylaşılması, her modülün kendi verisindeki değişiklikleri yönetmesiyle uyumludur.

Bir kullanıcı birden fazla banka hesabı profili oluşturabilir. Bankadan aldığı dökümü seçtiği profile yükler. Dökümün hangi hesaba işleneceği bu seçimden ve Banka Hesapları modülünün yaptığı sahiplik kontrolünden belirlenir.

## Modül sorumlulukları

| Modül | Sorumluluğu ve yönettiği bilgi | Kararın gerekçesi |
| --- | --- | --- |
| **Kimlik** | Kullanıcı kaydı, giriş ve oturum yönetimi. Diğer modüllere oturumdaki kullanıcının kimliğini sağlar. | Giriş ve oturum yönetimi değiştiğinde finans akışları aynı kullanıcı kimliğiyle çalışabilir. |
| **Hesaplar** | Nakit, banka ve kredi hesaplarını ve sahiplik ilişkisini yönetir. Banka hesabı profili, banka türündeki hesaptır. | Döküm yükleme, elle işlem ekleme ve işlem listeleme aynı sahiplik kuralına dayanır. |
| **Kategoriler** | Kişisel ve varsayılan kategorileri yönetir. İşlemler ve Bütçeler, kategorinin erişilebilirliğini ve türünü buradan doğrular. | Kullanıcılar kendi kategorilerini, yöneticiler varsayılan kategorileri yönetir. |
| **İçe Aktarma** | Döküm dosyasını okur, dosyayı ve satırları doğrular, satırları ortak işlem biçimine dönüştürür. Yükleme sonucunu ve varsa satır hatalarını yönetir. | Bir bankanın sütunları, tarih veya tutar biçimi değiştiğinde uyarlama dosyayı yorumlayan modülde kalır. |
| **İşlemler** | Dökümden gelen ve elle girilen gelir ve gider kayıtlarını aynı iş kurallarıyla doğrular, ilgili hesaba kaydeder ve listeler. İlk sürümde aylık gelir ve gider toplamlarını sorgu olarak sunar. | Kayıt kurallarının tek sahibi olur. Aylık özet ve bütçeler aynı kaydedilmiş işlem verisine dayanır. |
| **Bütçeler** | Kullanıcıya ait bütçe limitlerini ve eşik kurallarını yönetir. Eşikleri değerlendirmek için İşlemler’den ilgili harcama toplamını alır. | Bütçe politikası değiştiğinde işlem kayıtlarına veya harcama toplamını üreten kurallara müdahale gerekmez. |
| **Tekrarlayan İşlemler** | Kira, abonelik veya maaş gibi aylık tekrarlayan kuralları yönetir, kesişen dönemli mükerrer kuralları `409` ile engeller ve `uq_islemler_tekrarlayan_ay` + savepoint ile eşzamanlı çift üretim olmadan işlemleri oluşturur. | Dönemsel üretim ve çakışma kuralları tek yerde toplanır. |
| **Yönetim** | Yalnızca `yonetici` rolü için ortak varsayılan kategorileri (`islemSayisi`, `butceSayisi`, `tekrarlayanSayisi` sayaçlarıyla) ve anonim sistem özetini sunar. | Kişisel işlem ve bakiye verilerine dokunmadan sistem düzeyinde bakım sağlar. |
| **Asistan** | `sunucu/app/asistan/` altında Adaptive Supervisor çoklu ajan grafını, HITL yazma onay akışını, oturum/mesaj geçmişini ve paylaşılan `FinansalAracServisi` araç katmanını yönetir. | Salt-okunur analiz ile yazma taslağını ayırarak yetki izolasyonu, deterministik kuruş/TL doğruluğu ve kullanıcı onaylı kayıt güvenliği sağlar. |
| **MCP Sunucu** | `sunucu/app/mcp_sunucu/` (`__init__.py`, `anahtarlar.py`, `kimlik.py`, `sunucu.py`) altında `bg_mcp_` PAT yönetimini (`/auth/mcp-anahtarlari`), ASGI kimlik/hız sınırlama katmanını (`McpKimlikAraKatmani`) ve Streamable HTTP `/mcp` salt-okunur sunucusunu (`McpYonetici`, `mcp==2.4.0`) barındırır. İstemcide `istemci/src/api/mcp.ts`, `istemci/src/tipler/mcp.ts` ve `ProfilSayfasi.tsx` içindeki **MCP Erişim Anahtarları (Salt-Okunur)** kartıyla yönetilir. | Harici MCP istemcilerine (Antigravity vb.) `GEMINI_API_KEY` gerektirmeden, %100 salt-okunur ve `FinansalAracServisi` ile sıfır kod tekrarlı erişim sağlar. |

## Modül işbirliği

Modüller birbirinin işlemlerini tanımlı uygulama arayüzleri üzerinden kullanır. Kalıcı kayıtları, ilgili verinin sahibi olan modül değiştirir. İçe Aktarma, hesap sahipliğini Hesaplar üzerinden doğrular ve kayıt için İşlemler’i çağırır. İşlemler, doğrudan kullanıcıdan gelen elle ekleme ve listeleme taleplerinde de Hesaplar’ın sahiplik kontrolünü kullanır. Kimlik, bu giriş noktalarına oturumdaki kullanıcıyı sağlar. Bütçeler, İşlemler’in toplama sorgusunu kullanır.

```mermaid
sequenceDiagram
    actor U as Kullanıcı
    participant I as İçe Aktarma
    participant H as Hesaplar
    participant R as Tekrarlayan İşlemler
    participant T as İşlemler

    U->>I: Seçilen banka hesabına döküm önizle/yükle
    I->>H: Oturumdaki kullanıcı için sahipliği ve banka türünü doğrula
    H-->>I: Sahiplik sonucu
    alt Hesap kullanıcıya ait
        I->>I: Dosya SHA-256 ve satır parmak izi denetimi
        I->>R: Aynı yöndeki kurallarla tutar veya kelime çakışmasını ara
        R-->>I: Tekrarlayan aday listesi (eslesmeNedeni)
        alt Çakışma adayı var ve onay yok
            I-->>U: 409 / Önizleme uyarısı ve eşleştirme seçimi göster
            U->>I: Eşleşmeleri seç ve uyarilariOnayla=true gönder
        end
        I->>T: Normal ve eslendi=true satırlarını kaydet (toplamlara eşlenen katılmaz)
        T-->>I: Kayıt sonucu (eklenen, eşlenen, atlanan)
        I-->>U: Aktarım özeti (sonradan İşlemler'de eşleşme değiştirilebilir)
    else Hesap sahipliği doğrulanamadı
        I-->>U: Yüklemeyi reddet (404)
    end
```

Akış, kullanıcı oturumu doğrulandıktan sonra başlar. Örneğin Excel’deki bir tarih hücresini ortak biçime İçe Aktarma dönüştürür. Dönüştürülen işlemin kayıt kurallarını ve ilgili hesaba yazılmasını İşlemler yönetir. Dosyadan gelen bir satır hatasını kullanıcıya İçe Aktarma bildirir.

### Asistan modülü işbirliği ve multi-agent akışı

**Asistan** modülü mevcut modüllerin iş kurallarını kopyalamaz; `FinansalAracServisi` (`sunucu/app/asistan/araclar.py`) üzerinden `HesapServisi`, `KategoriServisi`, `RaporServisi`, `IslemServisi`, `ButceServisi` ve `TekrarlayanIslemServisi` arayüzlerini kullanır. Okuma akışının başında `TekrarlayanIslemServisi(oturum, kullanici_id).vadesi_gelenleri_uret()` bir kez çağrılır ve tüm toplama sorguları `Islem.eslendi=False` koşuluna uyar. Paralel çalışan LangGraph düğümleri aynı SQLAlchemy `Session` örneğini paylaşmaz; her araç çağrısı `oturum_fabrikasi()` ile kendi kısa ömürlü `Session` nesnesini açıp kapatır.

```mermaid
flowchart TD
    START(("Başla")) --> R["yonlendirici (Hızlı Model · Structured Output)"]

    R -->|"kapsam_disi"| KD["kapsam_disi_yanit"]
    KD --> END(("Bitiş"))

    R -->|"hizli_sorgu"| HA["hizli_analist (Hızlı Model · Salt-Okunur · max 3 adım)"]
    HA --> VER

    R -->|"derin_analiz (Fan-Out)"| P1["harcama_analisti (Hızlı Model · Salt-Okunur · max 4 adım)"]
    R -->|"derin_analiz (Fan-Out)"| P2["butce_planlayici (Hızlı Model · Salt-Okunur + Simülasyon · max 4 adım)"]
    P1 --> SYN["sentezleyici (Güçlü Model)"]
    P2 --> SYN
    SYN --> VER

    VER{"dogrulayici (Deterministik + Derin Analizde Hafif LLM)"}
    VER -->|"Tutarsızlık var (duzeltme_sayaci < 1)"| SYN
    VER -->|"Onaylandı / limit doldu"| END

    R -->|"eylem"| EA["eylem_ajani (Hızlı Model · Liste + 3 Taslak Aracı)"]
    EA -->|"Eksik veya belirsiz bilgi"| END
    EA -->|"Taslak hazır"| HITL["insan_onayi (LangGraph interrupt)"]
    HITL -->|"onayla"| EXEC["eylem_yurutucu (LLM'siz Deterministik Kayıt)"]
    HITL -->|"reddet"| CANCEL["iptal_yaniti"]
    EXEC --> END
    CANCEL --> END
```

### Salt-okunur MCP sunucusu ve paylaşılan `FinansalAracServisi` akışı

`sunucu/app/asistan/araclar.py` içindeki `FinansalAracServisi` hiçbir `langchain*` veya `langgraph*` paketi import etmez; saf Python ve Pydantic v2 şemalarıyla yazılmıştır. Bu sayede hem **LangGraph çoklu ajan asistanı** (`sunucu/app/asistan/graf.py`, JWT ile `/asistan/*`) hem de **salt-okunur MCP sunucusu** (`sunucu/app/mcp_sunucu/sunucu.py`, `bg_mcp_` PAT ile `/mcp`) aynı iş kurallarını ve hesaplamaları sıfır kod tekrarıyla paylaşır:

```mermaid
flowchart LR
    subgraph Istemciler["İstemciler"]
        WEB["Web SPA (/asistan · JWT Bearer)"]
        EXT["Harici MCP İstemcisi (Antigravity · bg_mcp_ PAT)"]
    end

    subgraph Giris["API ve ASGI Katmanı"]
        AS_API["/asistan/* (mevcut_kullanici)"]
        MCP_MW["_McpYolYonlendirici (/mcp ve /mcp/ · 307'siz) → McpKimlikAraKatmani"]
    end

    subgraph Motorlar["Ajan ve Protokol Katmanı"]
        LG["LangGraph Adaptive Supervisor (Okuma + HITL Taslak/Yürütme)"]
        MCPS["MCPServer (mcp==2.4.0 · 8 Salt-Okunur Araç + 4 Prompt)"]
    end

    FAS["FinansalAracServisi (sunucu/app/asistan/araclar.py · Kısa Ömürlü Session)"]
    SERV["Çekirdek Modül Servisleri (Hesap, Kategori, Rapor, Islem, Butce, Tekrarlayan)"]

    WEB --> AS_API --> LG --> FAS
    EXT --> MCP_MW --> MCPS --> FAS
    FAS --> SERV
```

- **Modül yapısı (`sunucu/app/mcp_sunucu/`):**
  - `anahtarlar.py`: `McpAnahtarServisi`, `bg_mcp_` + `secrets.token_urlsafe(32)` PAT üretimi, SHA-256 + `hmac.compare_digest` doğrulama, kullanıcı başına en fazla `10` anahtar (`MAKS_KULLANICI_ANAHTARI`), `60` sn kısıtlı `son_kullanilma_zamani` güncellemesi ve `/auth/mcp-anahtarlari` (`GET`, `POST`, `DELETE/{anahtar_id}`) uç noktaları.
  - `kimlik.py`: `McpKimlikAraKatmani` ASGI ara katmanı, `mcp_kullanici_id_baglami` (`ContextVar`), IP bazlı başarısız kimlik deneme ve kullanıcı bazlı istek hız sınırlama (`mcp_kimlik_hiz_sinirlayici`, `mcp_hiz_sinirlayici`), güvenlik başlıkları ve `Cache-Control: no-store`.
  - `sunucu.py`: `mcp_sunucu_olustur()` ve `McpYonetici` (FastAPI `yasam_dongusu` içinde `stateless_http=True`, `json_response=True`, `TransportSecuritySettings` DNS rebinding koruması); `main.py` içindeki `_McpYolYonlendirici`, `/mcp` ve `/mcp/` isteklerini `307` yönlendirmesi üretmeden doğrudan ASGI katmanına iletir.
  - `__init__.py`: Paket dışa aktarımları (`mcp_anahtarlar_router`, `mcp_yoneticisi`, `McpKimlikAraKatmani`, `McpYonetici` vb.).
- **İstemci yönetimi:** `istemci/src/tipler/mcp.ts` ve `istemci/src/api/mcp.ts` (`/auth/mcp-anahtarlari` istemci çağrıları) ile `ProfilSayfasi.tsx` içindeki **MCP Erişim Anahtarları (Salt-Okunur)** kartı; anahtar oluşturulduğunda ham PAT ve hazır Antigravity `mcp_config.json` bloğu yalnızca bir kez gösterilir ve panoya kopyalanabilir.
- **8 salt-okunur araç** (tümü `ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)` ile işaretlidir; `GEMINI_API_KEY` olmadan çalışır):
  - `hesap_bakiyelerini_getir`, `kategorileri_listele`, `aylik_ozet_getir`, `donem_karsilastir`, `islem_ara`, `tekrarlayan_islemleri_getir`, `ay_sonu_projeksiyonu`, `tasarruf_simulasyonu`.
- **4 hazır Türkçe prompt şablonu:**
  - `aylik-durum-ozeti`, `harcama-trendi-ve-anomali`, `ay-sonu-butce-riski`, `tasarruf-hedefi-plani`.

## Karara bağlanan davranışlar

| Konu | Uygulanan karar |
| --- | --- |
| Aynı dosyanın yeniden yüklenmesi | Aynı hesap için aynı `dosya_sha256` özetli dosya ikinci kez yüklendiğinde `409 Conflict` döndürülür. |
| Çakışan döküm satırları | Önceki döküm satırlarıyla `satir_parmak_izi` eşleşenler önizlemede **Mükerrer (atlanacak)** olarak işaretlenir ve aktarımda atlanır. |
| Döküm ↔ tekrarlayan çakışması | Aynı yönde birebir tutar (açıklama boş olsa bile) veya açıklama/kategori kelime örtüşmesi varsa aktarım öncesi uyarı verilir (`uyarilariOnayla=false` iken `409`). Eşlenen satırlar `eslendi=true` kaydedilir, bakiye/rapor/özet/aktarım toplamlarına katılmaz ve `PATCH /islemler/{id}/eslesme` ile sonradan değiştirilebilir. |
| Yinelenen tekrarlayan kural ve kategori | Kesişen dönemli aynı tekrarlayan kural ve aynı ad (`casefold`)+türde özel/varsayılan kategori oluşturma `409 Conflict` döndürür. |
| Karışık geçerlilikte satırlar | Hatalı satır bulunduğunda yükleme atomik olarak reddedilir (`422`), hiçbir satır yazılmaz. |
| Bütçe eşikleri | Tam **%80** turuncu (`uyari`), tam **%100** kırmızı (`asim`) olacak biçimde `>=` kuralı uygulanır. |
| Asistan HITL ve SSE akışı | Yazma eylemleri yalnızca `interrupt()` → kullanıcı **[Onayla]** kararı sonrası `eylem_yurut` ile LLM'siz yürütülür; oturumda `onay_bekliyor` kartı varken yeni mesaj `409` ile engellenir. Yanıt metni yalnızca `dogrulayici` onayından sonra SSE `metin` olaylarıyla aktarılır; `GEMINI_API_KEY` boşken sunucu normal açılır ve mesaj gönderiminde `503` döner. |
| Salt-okunur MCP katmanı (`/mcp`) | `/mcp` ve `/mcp/` yolları yalnız `bg_mcp_` önekli PAT ile erişilen %100 salt-okunur 8 araç ve 4 prompt sunar; JWT belirteçleri `/mcp`'de, PAT belirteçleri ise REST API'de reddedilir. Ham PAT yalnız `POST /auth/mcp-anahtarlari` (`201`) yanıtında 1 kez döndürülür; `GEMINI_API_KEY` tanımlı olmadan çalışır. |

## Değerlendirme ölçütleri

| Senaryo | Beklenen gözlemlenebilir sonuç |
| --- | --- |
| Aynı kullanıcı iki hesap profili oluşturur. | İki profil ayrı ayrı seçilebilir ve her birinin işlemleri kendi hesabında görüntülenir. |
| Kullanıcı hesabına geçerli CSV veya Excel dökümü yükler. | Desteklenen iki dosya türü için başarılı yüklemenin ardından işlemler seçilen hesapta görünür. |
| Kullanıcıya ait olmayan hesaba yükleme veya listeleme istenir. | Yükleme kayıt oluşturmaz ve listeleme diğer hesabın işlemlerini döndürmez. |
| Bir banka dökümünün sütun veya tarih biçimi değişir. | Uyarlama İçe Aktarma’da yapılabilir. İşlem kaydetme ve toplam sorgulama kuralları aynı biçimde çalışır. |
| Aylık özet ve bütçe harcamaları hesaplanır. | Her iki hesaplamanın veri kaynağı kaydedilmiş işlemlerdir. Bütçe eşiğini Bütçeler değerlendirir. |
| Kullanıcı asistana harcama veya bütçe yazma sorusu yöneltir. | Tüm parasal hesaplar `*_kurus` tam sayıları ve `eslendi=False` üzerinden yapılır; yazma taslağı kullanıcı onayı olmadan veritabanına kaydedilmez. |
| Harici MCP istemcisi `bg_mcp_` PAT ile `/mcp` araçlarını çağırır. | Yalnız kendi `kullanici_id` verisi salt-okunur sorgulanır; yazma/silme aracı sunulmaz ve her araç çıktısı `FinansalAracServisi` kuruş doğruluğuyla döner. |

[ER diyagramı](er-diyagrami.md) kalıcı veri kurallarını, [kabul ölçütleri](akislar-ve-kabul-olcutleri.md) uygulama sırasını tanımlar. Her akışın API sözleşmesi ilgili modül geliştirilirken netleştirilir.
