# Budgie

Budgie, kullanıcıların hesaplarını, gelir ve giderlerini, aylık bütçelerini ve tekrarlayan ödemelerini takip edebileceği kişisel bir bütçe uygulamasıdır. Çekirdek zorunlu gereksinimler (Z1–Z8), ortak asgari koşullar (O1–O10) ve ek puan özellikleri (E1–E5) tamamlanmış olup proje ayrıca isteğe bağlı çoklu ajan finansal asistan (`/asistan`) ve salt-okunur MCP katmanı (`/mcp`) içerir.

## Proje yapısı

| Dizin / Dosya | İçerik |
| --- | --- |
| `sunucu/` | FastAPI uygulaması, SQLAlchemy 2 + SQLite veri katmanı, testler ve Python bağımlılıkları |
| `istemci/` | React 19, TypeScript, React Router 7, Vite ve düz CSS arayüz |
| `rapor.pdf` | WP (IST4017) teslim raporu (PDF, kaynak HTML: [docs/rapor.html](docs/rapor.html)) |
| `docs/` | [Ürün gereksinimleri](docs/urun-gereksinimleri.md), [akışlar ve kabul ölçütleri](docs/akislar-ve-kabul-olcutleri.md), [modül mimarisi](docs/budgie-modul-mimarisi.md), [ER diyagramı](docs/er-diyagrami.md), [tehdit modeli](docs/tehdit-modeli.md), [teknik gereksinimler](docs/teknik-gereksinimler.md), [teslim ve değerlendirme](docs/teslim-ve-degerlendirme.md) ve rapor ekran görüntüleri (`docs/rapor-gorselleri/`) |
| `sunum/` | Çevrimdışı 15 slaytlık teknik mimari sunumu ve SVG diyagramlar |
| `docker-compose.yml` | `sunucu` ve Nginx ters vekilli `istemci` konteyner dağıtımı (E2) |
| `.github/workflows/ci.yml` | Her `push` ve `pull_request` olayında `pytest`, `typecheck`, `lint`, `build` ve Docker doğrulaması (E2) |

## Yerel kurulum

Python 3.12 ve Node.js 24 LTS gerekir. Komutları deponun kök dizininden başlayarak iki ayrı PowerShell oturumunda çalıştır. Python 3.12, `python` komutuyla açılıyorsa sanal ortamı `python -m venv .venv` ile de oluşturabilirsin.

### Sunucu

```powershell
Set-Location sunucu
py -3.12 -m venv .venv
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m app.tohum
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

`python -m app.tohum` komutu varsayılan gelir/gider kategorilerini ve iki deneme hesabını idempotent biçimde oluşturur:
- Kullanıcı (`kullanici`): `demo` / `Demo1234!`
- Yönetici (`yonetici`): `yonetici` / `Yonetici123!`

Test ve geliştirme bağımlılıklarını da kurmak için `.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt` komutunu çalıştır.

`GET /saglik` SQLite bağlantısını denetler. Bağlantı başarılıysa `200` ve `{"durum":"hazir"}`, bağlantı kurulamazsa `503` döner. API belgeleri [localhost:8000/docs](http://localhost:8000/docs) adresinde açılır.

### Testler

```powershell
Set-Location sunucu
.\.venv\Scripts\python.exe -m pytest -v
```

> **Not (Windows):** Önceki bir koşudan kalan `.pytest_cache/tmp` dosyalarında izin veya kilit hatası görülürse geçici dizini dışarı vererek çalıştırın:
> ```powershell
> .\.venv\Scripts\python.exe -m pytest -v --basetemp="$env:TEMP\budgie_pytest"
> ```

Varsayılan `pytest` çalıştırması (`sunucu/pytest.ini` içindeki `addopts = -m "not canli_llm"` ayarı sayesinde) gerçek `GEMINI_API_KEY` olmadan `test_asistan_*` birim, API ve deterministik AI eval testlerini çalıştırır; canlı LLM duman testlerini atlar.

- Sadece asistan birim, API ve eval testlerini çalıştırmak için:
  ```powershell
  .\.venv\Scripts\python.exe -m pytest -k asistan -v
  ```
- Gerçek Gemini API anahtarı tanımlıyken opsiyonel canlı duman testlerini çalıştırmak için:
  ```powershell
  .\.venv\Scripts\python.exe -m pytest -m canli_llm -v
  ```

### İstemci

```powershell
Set-Location istemci
npm ci
npm run dev
```

Kilit dosyası olmadan sıfırdan kurulum gerekiyorsa `npm ci` yerine `npm install` çalıştırılabilir. Vite, geliştirme adresini terminalde gösterir. Varsayılan adres [localhost:5173](http://localhost:5173/).

## Kontroller

Komutları `istemci/` içinde çalıştır.

```powershell
npm run typecheck
npm run lint
npm run build
```

## Uç nokta özeti

Kimlik doğrulama ve sağlık dışında tüm REST uç noktaları JWT Bearer (`Authorization: Bearer <token>`) gerektirir. Başka kullanıcıya ait kişisel kaynaklarda bilgi sızdırmamak için HTTP `404` döndürülür (Z5).

| Grup | Metot | Yol | Erişim / Rol | Açıklama ve temel kodlar |
| --- | --- | --- | --- | --- |
| **Sistem** | `GET` | `/saglik` | Açık | SQLite bağlantı denetimi (`200`, `503`) |
| **Kimlik** | `POST` | `/auth/kayit` | Açık | Yeni `kullanici` hesabı (`201`, `409`, `422`) |
| | `POST` | `/auth/token` | Açık | OAuth2 form-encoded giriş; IP hız sınırlı (`200`, `401`, `429`) |
| | `GET` | `/auth/ben` | JWT | Oturumdaki kullanıcı bilgisi (`200`, `401`) |
| | `DELETE` | `/auth/ben` | JWT | Hesabı ve tüm kullanıcı verilerini siler (`204`, `401`, `409`) |
| **MCP Anahtarları** | `GET` | `/auth/mcp-anahtarlari` | JWT | `bg_mcp_` PAT listesi, ham anahtar gizli (`200`, `401`) |
| | `POST` | `/auth/mcp-anahtarlari` | JWT | Tek seferlik `bg_mcp_` anahtarı üretir (`201`, `401`, `409`, `422`) |
| | `DELETE` | `/auth/mcp-anahtarlari/{anahtar_id}` | Sahibi | Anahtarı iptal eder (`204`, `401`, `404`) |
| **Hesaplar** | `GET` / `POST` | `/hesaplar` | Kullanıcı | Kendi hesapları (güncel bakiye hesaplı) / oluştur (`200`/`201`, `401`, `422`) |
| | `GET` / `PUT` / `DELETE` | `/hesaplar/{hesap_id}` | Sahibi | Tekil okuma, güncelleme, silme (`200`/`204`, `401`, `404`, `422`) |
| **Banka Dökümü (E4)** | `GET` | `/hesaplar/{hesap_id}/dokumler` | Sahibi | Yüklenmiş döküm geçmişi (`200`, `401`, `404`) |
| | `POST` | `/hesaplar/{hesap_id}/dokumler/onizle` | Sahibi | CSV/XLSX önizleme ve çakışma uyarısı (`200`, `401`, `404`, `409`, `422`) |
| | `POST` | `/hesaplar/{hesap_id}/dokumler` | Sahibi | Dökümü toplu içe aktarma (`201`, `401`, `404`, `409`, `422`) |
| **Kategoriler** | `GET` / `POST` | `/kategoriler` | Kullanıcı | Varsayılan + özel kategoriler / özel kategori ekle (`200`/`201`, `401`, `409`, `422`) |
| | `DELETE` | `/kategoriler/{kategori_id}` | Sahibi | Kendi özel kategorisini sil (`204`, `401`, `403`, `404`, `409`) |
| **İşlemler** | `GET` | `/islemler` | Kullanıcı | Süzgeç (`baslangic`, `bitis`, `hesapId`, `kategoriId`, `tur`, `eslendi`) + sayfalama (`sayfa`, `boyut`) (`200`, `401`, `422`) |
| | `POST` | `/islemler` | Kullanıcı | Yeni işlem; tutar kuruş `StrictInt > 0` (`201`, `401`, `404`, `422`) |
| | `GET` | `/islemler/disa-aktar` | Kullanıcı | Süzgeçli UTF-8 BOM CSV (`text/csv`) (`200`, `401`, `422`) |
| | `GET` / `PUT` / `DELETE` | `/islemler/{islem_id}` | Sahibi | İşlem detayı, güncelleme, silme (`200`/`204`, `401`, `404`, `422`) |
| | `PATCH` | `/islemler/{islem_id}/eslesme` | Sahibi | Tekrarlayan kural eşleşme durumu (`200`, `401`, `404`, `422`) |
| **Bütçeler** | `GET` / `POST` | `/butceler` | Kullanıcı | Aylık bütçeler (`?ay=YYYY-AA`) / oluştur (`200`/`201`, `401`, `404`, `409`, `422`) |
| | `GET` / `PUT` / `DELETE` | `/butceler/{butce_id}` | Sahibi | Bütçe detayı, sınır güncelleme, silme (`200`/`204`, `401`, `404`, `422`) |
| **Raporlar** | `GET` | `/raporlar/aylik` | Kullanıcı | Tek SQL sorgulu aylık özet ve bütçe doluluğu (`200`, `401`, `422`) |
| | `GET` | `/raporlar/grafikler` | Kullanıcı | Aylık trend ve günlük kümülatif grafik verisi (`200`, `401`, `422`) |
| **Tekrarlayan (E5)** | `GET` / `POST` | `/tekrarlayan-islemler` | Kullanıcı | Kuralları listele / yeni kural (`200`/`201`, `401`, `404`, `409`, `422`) |
| | `POST` | `/tekrarlayan-islemler/uret` | Kullanıcı | Eksik dönem işlemlerini manuel üret (`200`, `401`, `422`) |
| | `GET` / `PUT` / `DELETE` | `/tekrarlayan-islemler/{kural_id}` | Sahibi | Kural detayı, güncelleme, silme (`200`/`204`, `401`, `404`, `409`, `422`) |
| **Yönetim** | `GET` | `/yonetim/ozet` | `yonetici` | Anonim sistem özeti; kişisel işlem verisi yok (`200`, `401`, `403`) |
| | `GET` / `POST` | `/yonetim/kategoriler` | `yonetici` | Varsayılan kategoriler listele / ekle (`200`/`201`, `401`, `403`, `409`, `422`) |
| | `PUT` / `DELETE` | `/yonetim/kategoriler/{kategori_id}` | `yonetici` | Varsayılan kategori güncelle / sil (`200`/`204`, `401`, `403`, `404`, `409`, `422`) |
| **Asistan** | `GET` / `POST` | `/asistan/oturumlar` | JWT | Sohbet oturumlarını listele / aç (`200`/`201`, `401`, `422`) |
| | `GET` / `DELETE` | `/asistan/oturumlar/{oturum_id}` | Sahibi | Oturum mesajları / silme (`200`/`204`, `401`, `404`) |
| | `POST` | `/asistan/oturumlar/{oturum_id}/mesajlar` | Sahibi | SSE mesaj akışı (`200`, `401`, `404`, `409`, `422`, `429`, `503`) |
| | `POST` | `/asistan/oturumlar/{oturum_id}/eylem-karari` | Sahibi | HITL taslak onay/red (`200`, `401`, `404`, `409`, `422`, `429`) |
| **MCP** | `POST` / `GET` / `DELETE` | `/mcp` (ve `/mcp/`) | `bg_mcp_` PAT | Streamable HTTP salt-okunur 8 araç + 4 prompt (`200`, `401`, `429`, `503`) |

## Ek özellikler (E1–E5)

### E1 — Güvenlik sertleştirme

- **Tehdit modeli:** [docs/tehdit-modeli.md](docs/tehdit-modeli.md) dosyasında STRIDE tabanlı tehdit ve önlem matrisi yer alır.
- **Giriş hız sınırlama:** `POST /auth/token` IP bazlı kayan pencere sınırlaması uygular (`GIRIS_HIZ_SINIRI`, `GIRIS_HIZ_PENCERE_SANIYE`; aşılınca HTTP `429` + `Retry-After`).
- **Güvenlik başlıkları:** Tüm yanıtlarda `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, `Cross-Origin-Opener-Policy`, `Content-Security-Policy` (`/docs`, `/redoc`, `/openapi.json` hariç) ve `/auth/*` ile `/mcp` yollarında `Cache-Control: no-store` döndürülür.
- **Hesap ve veri silme:** `DELETE /auth/ben` (arayüzde sağ üstteki kullanıcı adına tıklayarak açılan **Profilim** ekranı) kullanıcıya ait tüm verileri tek transaction içinde siler.
- Doğrulama: `sunucu/` altında `pytest tests/test_guvenlik.py` komutunu çalıştırın.

### E2 — Docker Compose ve GitHub Actions CI

- **Konteyner dağıtımı:** Kök dizindeki `docker-compose.yml` dosyası `sunucu` (`8000`) ve Nginx ters vekilli `istemci` (`8080`, `/api/` → `sunucu:8000`, `/api/asistan/` ve `/api/mcp` için `proxy_buffering off` desteği) servislerini `budgie_veri` kalıcı birimiyle (`budgie.db` ve `budgie_asistan_checkpoint.db`) başlatır:
  ```powershell
  docker compose up --build
  ```
  - Arayüz: [http://localhost:8080](http://localhost:8080) · API belgeleri: [http://localhost:8000/docs](http://localhost:8000/docs)
  - Örnek tohum verisini yüklemek için: `docker compose exec sunucu python -m app.tohum`
  - Üretimde `SECRET_KEY` ortam değişkenini en az 32 karakterli güçlü bir değerle geçersiz kılın.
- **GitHub Actions CI:** `.github/workflows/ci.yml` her `push` ve `pull_request` olayında `sunucu` (`pytest -v`), `istemci` (`typecheck`, `lint`, `build`) ve `docker` (`docker compose config -q` + `docker compose build`) işlerini çalıştırır.

### E3 — SQL ile toplama ve bütçe tekilliği

- `GET /raporlar/aylik` uç noktası (`RaporServisi.aylik_ozet`), aylık gelir/gider toplamlarını, kategori harcamalarını ve bütçe doluluklarını `func.sum` ve `group_by` kullanarak tek SQL sorgusunda hesaplar.
- `butceler` tablosu `(kullanici_id, kategori_id, ay)` üzerinde `uq_butceler_kullanici_kategori_ay` bileşik `UniqueConstraint` taşır ve veritabanı çakışmasında HTTP `409` döndürür.
- Doğrulama: `sunucu/` altında `pytest -k "tek_sql or unique_constraint"` komutunu çalıştırın.

### E4 — CSV dışa ve içe aktarma

- **CSV dışa aktarma:** `GET /islemler/disa-aktar` (süzgeç parametreleriyle uyumlu) FastAPI `Response(..., media_type="text/csv")` ile UTF-8 BOM'lu CSV indirir; arayüzde **İşlemler** sayfasındaki **CSV indir** düğmesiyle doğrudan kullanılabilir.
- **CSV / Excel banka dökümü içe aktarma:** `POST /hesaplar/{hesap_id}/dokumler/onizle` ve `POST /hesaplar/{hesap_id}/dokumler` uç noktaları banka profillerine toplu hareket aktarır; **Hesaplar** ekranından döküm yüklenebilir. Aynı dosya (`dosya_sha256`) `409` ile engellenir, yinelenen satırlar (`satir_parmak_izi`) atlanır. Tekrarlayan kurallarla aynı yönde **birebir tutar** (açıklama boş olsa bile) veya **açıklama/kategori anahtar kelimesi** örtüşen satırlar aktarım öncesi uyarılır (`uyarilariOnayla=false` ise `409`). Kullanıcının eşleştirdiği satırlar **İşlemler** listesinde **Eşlendi** olarak görünür, bakiye/rapor/özet ve aktarım toplamlarına katılmaz ve `PATCH /islemler/{id}/eslesme` ile sonradan değiştirilebilir.
- Doğrulama: `sunucu/` altında `pytest tests/test_islemler.py tests/test_ice_aktarma.py` komutunu çalıştırın.

### E5 — Tekrarlayan işlemler

- `/tekrarlayan-islemler` uç noktaları (`GET`, `POST`, `PUT /{id}`, `DELETE /{id}`, `POST /uret`) kira/abonelik gibi aylık kuralları yönetir.
- `GET /islemler`, `GET /raporlar/aylik` ve `GET /hesaplar` çağrılarında vadesi gelmiş etkin kurallar eksik aylar için `uq_islemler_tekrarlayan_ay` tekilliği ve savepoint korumasıyla çift kayıt oluşturmadan kendiliğinden üretilir; kesişen dönemli mükerrer kurallar `409` ile engellenir; arayüzde **Tekrarlayan** sayfasından yönetilir.
- Doğrulama: `sunucu/` altında `pytest tests/test_tekrarlayan.py` komutunu çalıştırın.

## Çoklu Ajan Finansal Asistan (`/asistan`)

- **Adaptive Supervisor Multi-Agent mimarisi:** `sunucu/app/asistan/` altında LangGraph (`langgraph`), ayrı SQLite checkpoint (`langgraph-checkpoint-sqlite` → `budgie_asistan_checkpoint.db`) ve Google Gemini (`langchain-google-genai`) ile çalışan yönlendirici, hızlı analist, paralel harcama/bütçe uzmanları, sentezleyici, hibrit doğrulayıcı ve insan onaylı (HITL) yazma akışı bulunur.
- **Güvenli araç ve onay akışı:** `FinansalAracServisi` (`sunucu/app/asistan/araclar.py`) `langchain*`/`langgraph*` bağımlılığı olmadan tüm hesaplamaları tam sayı `*_kurus` ve `Islem.eslendi=False` üzerinden yapar; işlem, bütçe ve tekrarlayan kural ekleme taslakları ancak kullanıcı arayüzde **[Onayla]** dedikten sonra LLM'siz deterministik olarak kaydedilir.
- **Arayüz (`/asistan`):** Sol sütunda oturum listesi, sağda `react-markdown` + `remark-gfm` (ham HTML render kapalı) sohbet akışı, canlı SSE durum şeridi, HITL onay kartları ve açılır **Analiz İzi** paneli yer alır.
- **Ortam değişkenleri (`sunucu/.env` / `docker-compose.yml`):**
  - `LLM_SAGLAYICI` (varsayılan: `gemini`)
  - `GEMINI_API_KEY` (varsayılan: `""` — boşken sunucu normal açılır ve mevcut Budgie uç noktaları çalışır; yalnızca asistan mesaj gönderiminde `503` döner)
  - `GEMINI_HIZLI_MODEL` (varsayılan: `gemini-2.5-flash`)
  - `GEMINI_GUCLU_MODEL` (varsayılan: `gemini-2.5-pro`)
  - `ASISTAN_CHECKPOINT_DB_YOLU` (varsayılan: `./budgie_asistan_checkpoint.db`; Docker'da `/app/veri/budgie_asistan_checkpoint.db`)
  - `ASISTAN_HIZ_SINIRI` (`15`), `ASISTAN_HIZ_PENCERE_SANIYE` (`60`), `ASISTAN_ZAMAN_ASIMI_SANIYE` (`60`)
- **Doğrulama:** `sunucu/` altında `.\.venv\Scripts\python.exe -m pytest -k asistan -v` (API anahtarsız birim/API/eval testleri) veya anahtar tanımlıyken `.\.venv\Scripts\python.exe -m pytest -m canli_llm -v`.

## Salt-Okunur MCP Katmanı (`/mcp`)

- **`GEMINI_API_KEY` olmadan çalışma:** `sunucu/app/mcp_sunucu/` (`mcp==2.4.0`) paylaşılan `FinansalAracServisi` (`sunucu/app/asistan/araclar.py`) üzerinden doğrudan SQLite ve Python hesaplamalarını kullanır; harici LLM API anahtarı tanımlı olmasa bile `/mcp` (ve `/mcp/`) tam işlevseldir.
- **Anahtar üretme (Profilim ekranı):** Sağ üstteki kullanıcı adına tıklayarak açılan **Profilim** (`/profil`) sayfasındaki **MCP Erişim Anahtarları (Salt-Okunur)** kartından en fazla `10` adet `bg_mcp_` önekli kişisel erişim anahtarı (PAT) oluşturulabilir. Ham anahtar ve hazır yapılandırma bloğu yalnızca oluşturma anında **tek seferlik** gösterilip kopyalanabilir; sonrasında yalnızca ilk 14 karakterlik önek, son kullanım ve son geçerlilik bilgisi listelenir ve tek tıkla iptal edilebilir.
- **Kesin kimlik ve yetki ayrımı:** `/mcp` yalnızca `bg_mcp_` PAT belirteçlerini kabul eder; REST API ise yalnızca JWT oturum belirteçlerini kabul eder. Tüm MCP araçları `readOnlyHint=True` ile %100 salt-okunurdur.
- **Antigravity (`~/.gemini/config/mcp_config.json`) örnekleri:**
  - Yerel geliştirme (`uvicorn` ile `8000` portunda):
    ```json
    {
      "mcpServers": {
        "budgie": {
          "serverUrl": "http://localhost:8000/mcp",
          "headers": {
            "Authorization": "Bearer bg_mcp_BURAYA_ANAHTARINIZI_YAZIN"
          }
        }
      }
    }
    ```
  - Docker Compose (`istemci` Nginx ters vekili üzerinden `8080` portunda):
    ```json
    {
      "mcpServers": {
        "budgie": {
          "serverUrl": "http://localhost:8080/api/mcp",
          "headers": {
            "Authorization": "Bearer bg_mcp_BURAYA_ANAHTARINIZI_YAZIN"
          }
        }
      }
    }
    ```
- **8 salt-okunur araç:** `hesap_bakiyelerini_getir`, `kategorileri_listele`, `aylik_ozet_getir`, `donem_karsilastir`, `islem_ara`, `tekrarlayan_islemleri_getir`, `ay_sonu_projeksiyonu`, `tasarruf_simulasyonu`.
- **4 hazır Türkçe prompt şablonu:** `aylik-durum-ozeti`, `harcama-trendi-ve-anomali`, `ay-sonu-butce-riski`, `tasarruf-hedefi-plani`.
- **Ortam değişkenleri (`sunucu/.env` / `docker-compose.yml`):**
  - `MCP_ETKIN` (varsayılan: `true`)
  - `MCP_HIZ_SINIRI` (varsayılan: `60`), `MCP_HIZ_PENCERE_SANIYE` (varsayılan: `60`), `MCP_KIMLIK_HIZ_SINIRI` (varsayılan: `20`)
  - `MCP_IZINLI_HOSTLAR` (varsayılan: `localhost,localhost:*,127.0.0.1,127.0.0.1:*,sunucu,sunucu:*`)
- **Doğrulama:** `sunucu/` altında:
  ```powershell
  .\.venv\Scripts\python.exe -m pytest -k mcp -v
  ```

## Ek kütüphane gerekçeleri

- **`recharts` (`istemci/`):** Özet sayfasındaki ek analiz grafikleri (aylık trend, kategori dağılımı, günlük harcama ve bütçe karşılaştırma) için kullanılır. Z7 kapsamındaki zorunlu bütçe doluluk çubuğu (`ButceCubugu.tsx`) ek kütüphane olmadan saf CSS ile çizilir.
- **`openpyxl` (`sunucu/`):** E4 banka dökümü içe aktarma kapsamında `.xlsx` Excel ekstrelerini ayrıştırmak için kullanılır.
- **`langgraph`, `langgraph-checkpoint-sqlite`, `langchain-core`, `langchain-google-genai` (`sunucu/`):** Adaptive Supervisor çoklu ajan finansal asistan (`/asistan`) grafı, ayrı checkpoint veritabanı ve HITL onay mekanizması için kullanılır.
- **`mcp` (`sunucu/`):** Resmi Model Context Protocol Python SDK ile salt-okunur `/mcp` Streamable HTTP sunucusu için kullanılır.
- **`opentelemetry-api` (`sunucu/`):** Asistan grafı ve araç çağrılarında yapısal gözlemlenebilirlik API katmanıdır.
- **`react-markdown`, `remark-gfm` (`istemci/`):** Asistan yanıtlarındaki Markdown tablolarını ham HTML render kapalı biçimde güvenli React öğelerine dönüştürür.
- Yasaklanan kütüphaneler (`passlib`, `python-jose`, `SQLModel`, `Redux`, hazır yönetim paneli) projede **kullanılmamıştır**. Sürüm ve ayrıntılar için [docs/teknik-gereksinimler.md](docs/teknik-gereksinimler.md) ve `rapor.pdf` belgelerine bakın.

## Bilinen eksikler ve sınırlar

- **Demo videosu:** 3–5 dakikalık sesli demo videosu depo dışında ayrı bir bağlantı olarak ders teslim formuna eklenecektir.
- **Bellek içi hız sınırlama:** `HizSinirlayici` bellek içi (in-memory) çalıştığından tek worker süreçli dağıtıma uygundur; çok worker'lı üretim ortamında Redis gibi paylaşımlı bir depo kullanılmalıdır.
- **Harici LLM anahtarı:** `/asistan` uç noktasında gerçek model yanıtları `GEMINI_API_KEY` gerektirir. Anahtar boşken çekirdek uygulama, E1–E5 özellikleri ve salt-okunur `/mcp` katmanı eksiksiz çalışır; yalnız asistan mesaj gönderimi `503` döndürür.
- **İstemci paket boyutu uyarısı:** `npm run build` çıktısında grafik ve Markdown bağımlılıkları nedeniyle `>500 kB` tek chunk uyarısı görülür; işlevselliği etkilemez, ileride rota bazlı kod bölmeyle azaltılabilir.
- **SQLite ölçeği:** Tek yazarlı (single-writer) yapısı bireysel/okul projesi ölçeği için uygundur; yoğun eşzamanlı yazmalı çok kullanıcılı üretimde PostgreSQL'e geçiş önerilir.
