# Budgie

Budgie, kullanıcıların hesaplarını, gelir ve giderlerini ve aylık bütçelerini takip edebileceği bir kişisel bütçe uygulamasıdır. Mevcut geliştirme aşamasında FastAPI ve SQLite altyapısı, React ve TypeScript ana ekranı ve veri modeli tasarımı hazır.

## Proje yapısı

| Dizin | İçerik |
| --- | --- |
| `sunucu/` | FastAPI uygulaması, SQLite bağlantısı ve Python bağımlılıkları |
| `istemci/` | React, TypeScript, React Router ve Vite |
| `docs/` | [Ürün gereksinimleri](docs/urun-gereksinimleri.md), [akışlar ve kabul ölçütleri](docs/akislar-ve-kabul-olcutleri.md), [modül mimarisi](docs/budgie-modul-mimarisi.md), [ER diyagramı](docs/er-diyagrami.md), [tehdit modeli](docs/tehdit-modeli.md) ve [teknik gereksinimler](docs/teknik-gereksinimler.md) |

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

Vite, geliştirme adresini terminalde gösterir. Varsayılan adres [localhost:5173](http://localhost:5173/).

## Kontroller

Komutları `istemci/` içinde çalıştır.

```powershell
npm run typecheck
npm run lint
npm run build
```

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
