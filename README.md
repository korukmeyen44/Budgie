# Budgie

Budgie, kullanıcıların hesaplarını, gelir ve giderlerini ve aylık bütçelerini takip edebileceği bir kişisel bütçe uygulamasıdır. Mevcut geliştirme aşamasında FastAPI ve SQLite altyapısı, React ve TypeScript ana ekranı ve veri modeli tasarımı hazır.

## Proje yapısı

| Dizin | İçerik |
| --- | --- |
| `sunucu/` | FastAPI uygulaması, SQLite bağlantısı ve Python bağımlılıkları |
| `istemci/` | React, TypeScript, React Router ve Vite |
| `docs/` | [Ürün gereksinimleri](docs/urun-gereksinimleri.md), [akışlar ve kabul ölçütleri](docs/akislar-ve-kabul-olcutleri.md), [modül mimarisi](docs/budgie-modul-mimarisi.md) ve [ER diyagramı](docs/er-diyagrami.md) |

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
- **Güvenlik başlıkları:** Tüm yanıtlarda `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, `Cross-Origin-Opener-Policy`, `Content-Security-Policy` (`/docs`, `/redoc`, `/openapi.json` hariç) ve `/auth/*` yollarında `Cache-Control: no-store` döndürülür.
- **Hesap ve veri silme:** `DELETE /auth/ben` (arayüzde sağ üstteki kullanıcı adına tıklayarak açılan **Profilim** ekranı) kullanıcıya ait tüm verileri tek transaction içinde siler.
- Doğrulama: `sunucu/` altında `pytest tests/test_guvenlik.py` komutunu çalıştırın.

### E2 — Docker Compose ve GitHub Actions CI

- **Konteyner dağıtımı:** Kök dizindeki `docker-compose.yml` dosyası `sunucu` (`8000`) ve Nginx ters vekilli `istemci` (`8080`, `/api/` → `sunucu:8000`) servislerini `budgie_veri` kalıcı birimiyle başlatır:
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
