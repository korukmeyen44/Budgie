# Budgie Salt-Okunur MCP Katmanı Uygulama Planı

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Budgie'ye FastAPI içine gömülü, %100 salt-okunur, çok kullanıcılı PAT korumalı Streamable HTTP MCP katmanı (`/mcp`), `Profilim` anahtar yönetimi arayüzü ve güncel proje belgeleri kazandırmak.

**Architecture:** Resmi Python `mcp` SDK 2.x (`MCPServer`, `stateless_http=True`, `json_response=True`) mevcut FastAPI uygulamasına `/mcp` ve `/mcp/` yollarında `307` yönlendirmesiz bağlanır; ASGI Bearer PAT ara katmanı SHA-256 doğrulaması, çift katmanlı hız sınırı ve `ContextVar` ile `kullanici_id` enjekte eder; 8 salt-okunur araç mevcut `FinansalAracServisi`'ni `anyio.to_thread.run_sync` üzerinden sıfır kod tekrarıyla sarar.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy 2 (SQLite), Pydantic v2 (`CamelModel`), `mcp` SDK 2.x, OpenTelemetry API, React + TypeScript + Vite, Nginx, pytest.

**Spec:** [2026-12-20-budgie-mcp-katmani-design.md](../specs/2026-12-20-budgie-mcp-katmani-design.md)

## Global Constraints

- %100 salt-okunur MCP yüzeyi: hesap, işlem, bütçe ve tekrarlayan kurallarda sıfır yazma/güncelleme/silme MCP aracı; tüm araçlar `ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)` taşır.
- Kesin belirteç ayrımı: `/mcp` ve `/mcp/` yalnız `bg_mcp_` önekli PAT kabul eder (JWT → `401`); REST API uç noktaları yalnız JWT kabul eder (PAT → `401`).
- Tüm yeni REST şemaları ve MCP araç JSON çıktıları `CamelModel` (camelCase, `model_dump(mode="json", by_alias=True)`) ve tam sayı `*_kurus` kullanır.
- Tüm veri/rapor araçları `Islem.eslendi.is_(False)` uyumludur; `kategorileri_listele` dışındaki 7 araç çağrı başında `vadesi_gelenleri_hazirla()` çalıştırır.
- Hiçbir MCP araç şemasında `kullanici_id` parametresi bulunmaz; `GEMINI_API_KEY=""` iken tüm MCP ve PAT akışları çalışır.
- Ham PAT anahtarı DB'de, loglarda veya oluşturma sonrası `GET` yanıtlarında asla yer almaz; `/auth/*`, `/mcp` ve `/mcp/` yanıtlarında `Cache-Control: no-store` bulunur.
- SQLite `DateTime` sütunları naive `datetime` döndürdüğü için tüm UTC karşılaştırmaları `utc_normallestir(dt)` yardımcısıyla normalize edilerek yapılır.
- Depoda önceki çalışmalardan bekleyen unstaged değişiklikler bulunduğundan commit adımlarında asla `git add -A` veya `git add .` kullanılmaz; yalnızca ilgili görevin dosyaları eklenir.
- İstemciye yeni npm paketi eklenmez; yalnızca `sunucu/requirements.txt` içine resmi `mcp` 2.x sürümü sabitlenir.
- Tüm kabuk komutları Windows PowerShell 5.1 uyumlu çalıştırılır (`sunucu\.venv\Scripts\python.exe`, `Set-Location`, `;` ile ayırma; `&&` kullanılmaz).

## Review Focus

1. `POST /mcp` (trailing slash olmadan) isteğinde `307 Temporary Redirect` yanıtının `Authorization` başlığını düşürmemesi → Task 3 (`test_mcp_ve_mcp_slash_307_olmadan_calisir`).
2. `pytest` içinde birden çok `TestClient(app)` açılışında `StreamableHTTPSessionManager` tek-kullanım hatasının (`can only be run once`) oluşmaması → Task 3 (`McpYonetici` her `lifespan` açılışında taze `streamable_http_app` üretir; `test_ardisik_lifespan_oturumu_sorunsuz_calisir`).
3. Geçerli `/mcp` isteklerinin IP bazlı başarısız kimlik doğrulama kotasını (`MCP_KIMLIK_HIZ_SINIRI`) tüketmemesi → Task 1 (`test_hiz_sinirlayici_salt_kontrol_ve_kayit_ayrimi`) + Task 3 (`test_gecerli_istekler_basarisiz_kimlik_kotasi_tuketmez`).
4. `tasarruf_simulasyonu.kategori_kisinti_yuzdeleri` JSON string anahtarlarının (`{"3": 20}`) pozitif `int` kategori kimliğine dönüştürülmesi ve geçersiz anahtar/tarih/ay girdilerinde `500` yerine güvenli `isError=True` dönmesi → Task 3 (`test_tasarruf_simulasyonu_ve_islem_ara_girdi_dogrulamasi`).
5. SQLite'dan dönen naive `DateTime` değerlerinin `son_gecerlilik_zamani` denetiminde ve 60 sn `son_kullanilma_zamani` throttle'ında `TypeError` fırlatmaması → Task 2 (`test_suresi_dolmus_anahtar_ve_naive_utc_karsilastirmasi`) + Task 3 (`test_son_kullanilma_throttle_ve_naive_utc`).

## File Structure

### Oluşturulacak Dosyalar
- `sunucu/app/mcp_sunucu/__init__.py` — Paket dışa aktarımları (`mcp_anahtarlar_router`, `mcp_yoneticisi`).
- `sunucu/app/mcp_sunucu/anahtarlar.py` — PAT üretimi/özetleme, UTC yardımcıları, `McpAnahtarServisi`, `CamelModel` şemaları ve `/auth/mcp-anahtarlari` router'ı.
- `sunucu/app/mcp_sunucu/kimlik.py` — `McpKimlikAraKatmani` ASGI ara katmanı, `ContextVar` kullanıcı enjeksiyonu, oturum fabrikası ve `son_kullanilma_zamani` throttle güncellemesi.
- `sunucu/app/mcp_sunucu/sunucu.py` — `MCPServer("budgie")`, sunucu `instructions`, 8 salt-okunur araç, 4 prompt şablonu, OpenTelemetry/log sarmalayıcı ve `McpYonetici`.
- `sunucu/tests/test_mcp_altyapi.py` — Task 1 testleri (ayarlar, `HizSinirlayici` salt-kontrol/kayıt ayrımı, `bg_mcp_` günlük maskeleme ve `app.mcp_sunucu` logger'ı).
- `sunucu/tests/test_mcp_anahtarlari.py` — Task 2 testleri (`McpAnahtari` CRUD, limit, IDOR, `no-store`, belirteç ayrımı, naive UTC süre dolumu, `DELETE /auth/ben` temizliği).
- `sunucu/tests/test_mcp_katmani.py` — Task 3 testleri (protokol `initialize`/`tools`/`prompts`, `307`'siz `/mcp` ve `/mcp/`, ardışık lifespan, çok kullanıcılı izolasyon, yönetici kişisel kapsamı, `eslendi=False`, `<kullanici_verisi>`, hız sınırı, `GEMINI_API_KEY=""`).
- `istemci/src/tipler/mcp.ts` — `McpAnahtari`, `YeniMcpAnahtariCiktisi`, `McpAnahtariOlusturGirdisi` tip tanımları.
- `istemci/src/api/mcp.ts` — `mcpAnahtarlariniListele`, `mcpAnahtariOlustur`, `mcpAnahtariSil` REST istemci yardımcıları.

### Güncellenecek Dosyalar
- `sunucu/requirements.txt`, `sunucu/.env.example`, `docker-compose.yml` — `mcp` 2.x sabit sürümü ve yeni `MCP_*` ortam değişkenleri.
- `sunucu/app/ayarlar.py` — `mcp_etkin`, `mcp_hiz_siniri`, `mcp_hiz_pencere_saniye`, `mcp_kimlik_hiz_siniri`, `mcp_izinli_hostlar`, `mcp_izinli_host_listesi`.
- `sunucu/app/guvenlik.py` — `HizSinirlayici.engelli_mi()` / `kaydet()`, `mcp_hiz_sinirlayici`, `mcp_kimlik_hiz_sinirlayici`.
- `sunucu/app/asistan/gunluk.py` — `bg_mcp_` maskeleme deseni ve `app.mcp_sunucu` logger yapılandırması.
- `sunucu/app/modeller.py` — `McpAnahtari` (`mcp_anahtarlari`) tablosu ve `Kullanici.mcp_anahtarlari` ilişkisi.
- `sunucu/app/kimlik.py` — `DELETE /auth/ben` transaction silme listesine `McpAnahtari` eklenmesi.
- `sunucu/app/main.py` — `mcp_anahtarlar_router`, `lifespan` içinde `AsyncExitStack` + `mcp_yoneticisi.calistir()`, `/mcp` & `/mcp/` yönlendirmesi, `no-store` başlığı.
- `sunucu/tests/conftest.py` — `mcp_hiz_sinirlayici` / `mcp_kimlik_hiz_sinirlayici` sıfırlama ve `mcp_oturum_fabrikasi_ayarla` bağlantısı.
- `istemci/nginx.conf` — `location ~ ^/api/mcp/?$` tamponlamasız ters vekil bloğu.
- `istemci/src/sayfalar/ProfilSayfasi.tsx`, `istemci/src/index.css` — **MCP Erişim Anahtarları (Salt-Okunur)** kartı ve hazır Antigravity `mcp_config.json` bloğu.
- `docs/budgie-modul-mimarisi.md`, `docs/er-diyagrami.md`, `docs/tehdit-modeli.md`, `docs/teknik-gereksinimler.md`, `README.md` — Belge güncellemeleri.

---

### Task 1: Altyapı — `mcp` SDK 2.x Kurulumu, MCP Ayarları, `HizSinirlayici` ve Günlük Maskeleme

**Files:**
- Modify: `sunucu/requirements.txt`
- Modify: `sunucu/.env.example`
- Modify: `docker-compose.yml`
- Modify: `sunucu/app/ayarlar.py`
- Modify: `sunucu/app/guvenlik.py`
- Modify: `sunucu/app/asistan/gunluk.py`
- Test: `sunucu/tests/test_mcp_altyapi.py`

**Interfaces:**
- Consumes: Mevcut `sunucu/app/ayarlar.py:Ayarlar`, `sunucu/app/guvenlik.py:HizSinirlayici`, `sunucu/app/asistan/gunluk.py:asistan_gunluklemesini_yapilandir` ve `hassas_metin_maskele`.
- Produces:
  - `ayarlar.mcp_etkin: bool = True`
  - `ayarlar.mcp_hiz_siniri: int = 60` (`ge=1`)
  - `ayarlar.mcp_hiz_pencere_saniye: int = 60` (`ge=1`)
  - `ayarlar.mcp_kimlik_hiz_siniri: int = 20` (`ge=1`)
  - `ayarlar.mcp_izinli_hostlar: str = "localhost,localhost:*,127.0.0.1,127.0.0.1:*,sunucu,sunucu:*"`
  - `ayarlar.mcp_izinli_host_listesi: list[str]` (property)
  - `HizSinirlayici.engelli_mi(self, anahtar: str, sinir: int, pencere_saniye: int) -> tuple[bool, int]` (`(engelli_mi, retry_after_saniye)`)
  - `HizSinirlayici.kaydet(self, anahtar: str, pencere_saniye: int) -> None`
  - `mcp_hiz_sinirlayici: HizSinirlayici`
  - `mcp_kimlik_hiz_sinirlayici: HizSinirlayici`
  - `hassas_metin_maskele(metin: str) -> str` (`bg_mcp_[A-Za-z0-9_\-]+` → `[GIZLI_MCP_ANAHTARI]`)
  - `asistan_gunluklemesini_yapilandir(seviye: str = "INFO") -> logging.Logger` (`app.asistan` ve `app.mcp_sunucu` logger'larını aynı biçimleyici/seviye ile yapılandırır)

- [ ] **Step 1: `mcp` SDK 2.x paketini kur ve sürümünü sabitle**

Run:
```powershell
Set-Location sunucu
.\.venv\Scripts\python.exe -m pip install "mcp>=2,<3"
.\.venv\Scripts\python.exe -c "import importlib.metadata, mcp.server; from mcp.server.transport_security import TransportSecuritySettings; print(importlib.metadata.version('mcp'), mcp.server.MCPServer)"
```
Expected: Çakışma olmadan kurulum tamamlanır ve `2.x.x <class 'mcp.server...MCPServer'>` basılır.
Çıkan kesin sürümü `sunucu/requirements.txt` içine alfabetik sırayla `mcp==<surum>` olarak ekle.

- [ ] **Step 2: Başarısız altyapı testlerini yaz (`sunucu/tests/test_mcp_altyapi.py`)**

```python
import logging
from app.asistan.gunluk import asistan_gunluklemesini_yapilandir, hassas_metin_maskele
from app.ayarlar import Ayarlar
from app.guvenlik import HizSinirlayici, mcp_hiz_sinirlayici, mcp_kimlik_hiz_sinirlayici


def test_mcp_ayar_varsayilanlari_ve_host_listesi():
    yeni = Ayarlar(
        secret_key="test-gizli-anahtar-en-az-32-karakter-0123",
        mcp_izinli_hostlar="localhost, api.ornek.com , ",
    )
    assert yeni.mcp_etkin is True
    assert yeni.mcp_hiz_siniri == 60
    assert yeni.mcp_hiz_pencere_saniye == 60
    assert yeni.mcp_kimlik_hiz_siniri == 20
    assert yeni.mcp_izinli_host_listesi == ["localhost", "api.ornek.com"]


def test_hiz_sinirlayici_salt_kontrol_ve_kayit_ayrimi():
    sinirlayici = HizSinirlayici()
    assert sinirlayici.engelli_mi("ip:1.2.3.4", 2, 60) == (False, 0)
    assert sinirlayici.engelli_mi("ip:1.2.3.4", 2, 60) == (False, 0)
    sinirlayici.kaydet("ip:1.2.3.4", 60)
    assert sinirlayici.engelli_mi("ip:1.2.3.4", 2, 60) == (False, 0)
    sinirlayici.kaydet("ip:1.2.3.4", 60)
    engelli, bekle = sinirlayici.engelli_mi("ip:1.2.3.4", 2, 60)
    assert engelli is True
    assert bekle >= 1
    assert isinstance(mcp_hiz_sinirlayici, HizSinirlayici)
    assert isinstance(mcp_kimlik_hiz_sinirlayici, HizSinirlayici)


def test_bg_mcp_anahtari_maskeleme_ve_logger_yapilandirmasi():
    ham = "hatali anahtar bg_mcp_AbCdEf123456_-xyz algilandi"
    maskeli = hassas_metin_maskele(ham)
    assert "bg_mcp_AbCdEf123456_-xyz" not in maskeli
    assert "[GIZLI_MCP_ANAHTARI]" in maskeli

    asistan_gunluklemesini_yapilandir("DEBUG")
    mcp_logger = logging.getLogger("app.mcp_sunucu")
    assert mcp_logger.level == logging.DEBUG
    assert len(mcp_logger.handlers) >= 1
```

- [ ] **Step 3: Testlerin başarısız olduğunu doğrula**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_mcp_altyapi.py -v`
Expected: FAIL (`mcp_hiz_sinirlayici` / `mcp_etkin` / `engelli_mi` tanımsız).

- [ ] **Step 4: `ayarlar.py`, `guvenlik.py`, `gunluk.py`, `.env.example` ve `docker-compose.yml` dosyalarını güncelle**

- `sunucu/app/ayarlar.py`: `mcp_etkin`, `mcp_hiz_siniri`, `mcp_hiz_pencere_saniye`, `mcp_kimlik_hiz_siniri`, `mcp_izinli_hostlar` alanlarını ve `mcp_izinli_host_listesi` property'sini ekle.
- `sunucu/app/guvenlik.py`: `HizSinirlayici` içine pencere temizleyen ortak yardımcıyla `engelli_mi()` ve `kaydet()` metotlarını ekle; modül düzeyinde `mcp_hiz_sinirlayici` ve `mcp_kimlik_hiz_sinirlayici` örneklerini tanımla.
- `sunucu/app/asistan/gunluk.py`: `_MCP_ANAHTAR_RE = re.compile(r"bg_mcp_[A-Za-z0-9_\-]+")` ile `hassas_metin_maskele()` güncelle; `asistan_gunluklemesini_yapilandir()` içinde `app.mcp_sunucu` logger'ını da yinelenen handler eklemeden yapılandır (mevcut `_BUDGIE_ISLEYICI_BAYRAGI` deseniyle).
- `sunucu/.env.example` ve `docker-compose.yml` (`sunucu.environment`): `MCP_ETKIN`, `MCP_HIZ_SINIRI`, `MCP_HIZ_PENCERE_SANIYE`, `MCP_KIMLIK_HIZ_SINIRI`, `MCP_IZINLI_HOSTLAR` satırlarını ekle.

- [ ] **Step 5: Testlerin geçtiğini doğrula**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_mcp_altyapi.py tests/test_asistan_gunluk_ve_hatalar.py -v`
Expected: PASS

- [ ] **Step 6: Commit**

```powershell
git add sunucu/requirements.txt sunucu/.env.example docker-compose.yml sunucu/app/ayarlar.py sunucu/app/guvenlik.py sunucu/app/asistan/gunluk.py sunucu/tests/test_mcp_altyapi.py
git commit -m "feat(mcp): add sdk dependency, settings, rate limit helpers, and token masking"
```

---

### Task 2: Veri Modeli (`McpAnahtari`), `/auth/mcp-anahtarlari` CRUD API ve `DELETE /auth/ben` Temizliği

**Files:**
- Modify: `sunucu/app/modeller.py`
- Create: `sunucu/app/mcp_sunucu/__init__.py`
- Create: `sunucu/app/mcp_sunucu/anahtarlar.py`
- Modify: `sunucu/app/kimlik.py`
- Modify: `sunucu/app/main.py`
- Modify: `sunucu/tests/conftest.py`
- Test: `sunucu/tests/test_mcp_anahtarlari.py`

**Interfaces:**
- Consumes: `TabanModel`, `Kullanici`, `CamelModel`, `mevcut_kullanici`, `veritabani_oturumu`, `olay_logla`.
- Produces:
  - `app.modeller.McpAnahtari` (`__tablename__ = "mcp_anahtarlari"`, `UniqueConstraint("anahtar_ozeti", name="uq_mcp_anahtarlari_anahtar_ozeti")`, `Index("ix_mcp_anahtarlari_kullanici_id", "kullanici_id")`)
  - `MCP_ANAHTAR_ONEKI = "bg_mcp_"`
  - `MAKS_KULLANICI_ANAHTARI = 10`
  - `SON_KULLANILMA_ARALIGI_SANIYE = 60`
  - `utc_simdi() -> datetime` (UTC-aware)
  - `utc_normallestir(deger: datetime) -> datetime` (naive SQLite değerini `tzinfo=UTC` olarak normalize eder)
  - `mcp_anahtari_uret() -> tuple[str, str, str]` (`(ham_anahtar, onek_14_karakter, sha256_hex)`)
  - `mcp_anahtari_ozetle(ham_anahtar: str) -> str`
  - `McpAnahtarServisi(oturum: Session, kullanici_id: int)` (`listele()`, `olustur(girdi)`, `sil(anahtar_id)`)
  - `pat_dogrula_ve_kayit_getir(oturum: Session, ham_anahtar: str) -> tuple[int, int, datetime | None] | None` (`(anahtar_id, kullanici_id, son_kullanilma_zamani)`)
  - `son_kullanilma_guncelle_en_iyi_caba(oturum_fabrikasi: Callable[[], AbstractContextManager[Session]], anahtar_id: int, onceki_zaman: datetime | None) -> None`
  - `router: APIRouter` (`prefix="/auth/mcp-anahtarlari"`, `GET ""`, `POST ""` → `201`, `DELETE "/{anahtar_id}"` → `204`)
  - Şemalar (`CamelModel`): `McpAnahtariOlusturGirdisi(ad: str, gecerlilik_gunu: StrictInt | None = None)`, `McpAnahtariCiktisi(id, ad, anahtar_oneki, olusturulma_zamani, son_kullanilma_zamani, son_gecerlilik_zamani)`, `YeniMcpAnahtariCiktisi(id, ad, anahtar_oneki, anahtar, olusturulma_zamani, son_gecerlilik_zamani)`

- [ ] **Step 1: Başarısız PAT CRUD, güvenlik ve hesap silme testlerini yaz (`sunucu/tests/test_mcp_anahtarlari.py`)**

Test fonksiyonları ve doğrulamaları:
- `test_mcp_anahtar_crud_ve_tek_seferlik_gosterim`: `GET`/`POST`/`DELETE` kimliksiz `401`; `POST` `201` ile `bg_mcp_` başlayan `anahtar` ve `Cache-Control: no-store` döner; `DB`'de ham anahtar bulunmaz, yalnız 64 hex karakter SHA-256 `anahtar_ozeti` ve 14 karakter `anahtar_oneki` saklanır; sonraki `GET` yanıtında `anahtar` ve `anahtarOzeti` yoktur; `DELETE` `204` döner ve kayıt DB'den silinir (*hard-delete*).
- `test_mcp_anahtar_dogrulama_ve_10_limit`: Boş/whitespace `ad`, `ad > 80`, `gecerlilikGunu = 0`, `366` veya `True` → `422`; 10 anahtardan sonra 11.'si → `409`.
- `test_mcp_anahtar_idor_ve_belirtec_ayrimi`: A kullanıcısı B'nin anahtarını `DELETE` ettiğinde `404`; üretilen `bg_mcp_` PAT ile `GET /hesaplar`, `GET /auth/ben`, `GET /auth/mcp-anahtarlari` → `401`.
- `test_suresi_dolmus_anahtar_ve_naive_utc_karsilastirmasi`: SQLite'a doğrudan naive `datetime` (geçmiş ve gelecek) `son_gecerlilik_zamani` yazılarak `pat_dogrula_ve_kayit_getir` çağrılır; `TypeError` çıkmadan geçmiş olan `None`, gelecek olan `(anahtar_id, kullanici_id, ...)` döner.
- `test_hesap_silinince_mcp_anahtarlari_silinir`: `DELETE /auth/ben` sonrasında kullanıcının `mcp_anahtarlari` satırları `0` olur, başka kullanıcının anahtarları korunur.

- [ ] **Step 2: Testlerin başarısız olduğunu doğrula**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_mcp_anahtarlari.py -v`
Expected: FAIL (`McpAnahtari` / `app.mcp_sunucu.anahtarlar` bulunamadı).

- [ ] **Step 3: `McpAnahtari` modelini ve `anahtarlar.py` modülünü uygula**

- `sunucu/app/modeller.py`: `McpAnahtari` sınıfını spec Bölüm 5'teki sütun/kısıt/indekslerle ekle ve `Kullanici.mcp_anahtarlari` ilişkisini (`cascade="all, delete-orphan"`, `passive_deletes=True`) tanımla.
- `sunucu/app/mcp_sunucu/anahtarlar.py`: `secrets.token_urlsafe(32)`, SHA-256 hex, `hmac.compare_digest`, `utc_normallestir`, `McpAnahtarServisi`, `pat_dogrula_ve_kayit_getir`, `son_kullanilma_guncelle_en_iyi_caba` (60 sn throttle, `SQLAlchemyError` yakalanıp uyarı loglanır) ve `/auth/mcp-anahtarlari` router'ını uygula (`olay_logla` ile `mcp_anahtari_olusturuldu` / `mcp_anahtari_iptal_edildi`; ham anahtar/özet loglanmaz).
- `sunucu/app/mcp_sunucu/__init__.py`: `mcp_anahtarlar_router` dışa aktar.
- `sunucu/app/kimlik.py`: `DELETE /auth/ben` silme listesine `McpAnahtari`'yi `AsistanOturumu` ile `Islem` arasına ekle.
- `sunucu/app/main.py`: `app.include_router(mcp_anahtarlar_router)`.
- `sunucu/tests/conftest.py`: `hiz_sinirlayici_sifirla` fixture'ına `mcp_hiz_sinirlayici.sifirla()` ve `mcp_kimlik_hiz_sinirlayici.sifirla()` ekle.

- [ ] **Step 4: Testlerin geçtiğini doğrula**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_mcp_anahtarlari.py tests/test_guvenlik.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```powershell
git add sunucu/app/modeller.py sunucu/app/mcp_sunucu/__init__.py sunucu/app/mcp_sunucu/anahtarlar.py sunucu/app/kimlik.py sunucu/app/main.py sunucu/tests/conftest.py sunucu/tests/test_mcp_anahtarlari.py
git commit -m "feat(mcp): add McpAnahtari model, PAT CRUD API, and account deletion cleanup"
```

---

### Task 3: MCP ASGI Kimlik Katmanı, 8 Salt-Okunur Araç, 4 Prompt, `/mcp` Bağlantısı ve Nginx

**Files:**
- Create: `sunucu/app/mcp_sunucu/kimlik.py`
- Create: `sunucu/app/mcp_sunucu/sunucu.py`
- Modify: `sunucu/app/mcp_sunucu/__init__.py`
- Modify: `sunucu/app/main.py`
- Modify: `sunucu/tests/conftest.py`
- Modify: `istemci/nginx.conf`
- Test: `sunucu/tests/test_mcp_katmani.py`

**Interfaces:**
- Consumes: Task 1 (`ayarlar.mcp_*`, `mcp_hiz_sinirlayici`, `mcp_kimlik_hiz_sinirlayici`), Task 2 (`MCP_ANAHTAR_ONEKI`, `pat_dogrula_ve_kayit_getir`, `son_kullanilma_guncelle_en_iyi_caba`), `FinansalAracServisi`, `AracHatasi`, `olay_logla`, `veritabani.motor`.
- Produces:
  - `mcp_kullanici_id_baglami: ContextVar[int | None]`
  - `aktif_mcp_kullanici_id_getir() -> int` (`None` ise `RuntimeError` fırlatır)
  - `mcp_oturum_fabrikasi_ayarla(fabrika: OturumFabrikasi | None) -> None`
  - `mcp_oturum_fabrikasi_getir() -> OturumFabrikasi`
  - `McpKimlikAraKatmani(uygulama: ASGIApp)`
  - `mcp_sunucu_olustur() -> MCPServer` (`"budgie"`, `instructions`, 8 salt-okunur araç, 4 prompt)
  - `McpYonetici`: `calistir()` (async context manager; her `lifespan` açılışında taze `streamable_http_app` + `McpKimlikAraKatmani` üretip `session_manager.run()` çalıştırır) ve `asgi_uygula(scope, receive, send)` (`scope["path"] = "/"` ve `scope["raw_path"] = b"/"` normalize ederek `307`'siz yönlendirir)
  - `mcp_yoneticisi: McpYonetici`

- [ ] **Step 1: Başarısız MCP protokol, izolasyon, hız sınırı ve güvenlik testlerini yaz (`sunucu/tests/test_mcp_katmani.py`)**

`TestClient(app, base_url="http://localhost")` + MCP Streamable HTTP başlıkları (`Accept: application/json, text/event-stream`, `Content-Type: application/json`, `Authorization: Bearer <pat>`) ile şu testleri yaz:
- `test_mcp_ve_mcp_slash_307_olmadan_calisir`: Hem `/mcp` hem `/mcp/` yollarına `initialize`, `tools/list`, `prompts/list` ve `prompts/get` çağrıları `follow_redirects=False` ile `200` döner; `tools/list` tam 8 araç ve hepsinde `annotations.readOnlyHint is True`, `destructiveHint is False`, `idempotentHint is True`, `openWorldHint is False` ve hiçbir şemada `kullanici_id` yok; `prompts/list` 4 prompt (`aylik-durum-ozeti`, `harcama-trendi-ve-anomali`, `ay-sonu-butce-riski`, `tasarruf-hedefi-plani`) döner.
- `test_mcp_kimlik_reddi_ve_jwt_ayrimi`: Başlıksız, yanlış şemalı, JWT'li, iptal edilmiş PAT'lı ve süresi dolmuş PAT'lı `/mcp` istekleri `401`, `WWW-Authenticate: Bearer` ve `Cache-Control: no-store` döner.
- `test_ardisik_lifespan_oturumu_sorunsuz_calisir`: Aynı süreçte iki ayrı `with TestClient(app, base_url="http://localhost")` bloğu peş peşe `initialize` çağırıp `200` alır.
- `test_mcp_cok_kullanicili_izolasyon_ve_yonetici_kapsami`: A ve B kullanıcısı (ve bir `yonetici`) kendi PAT'larıyla yalnız kendi hesap/işlemlerini görür; `Islem.eslendi=True` kayıtları toplam/arama sonuçlarından hariç tutulur; `islem_ara` çıktısında `aciklamaGuvenli` `<kullanici_verisi>...</kullanici_verisi>` ile sarılır; araç JSON çıktıları camelCase döner.
- `test_tasarruf_simulasyonu_ve_islem_ara_girdi_dogrulamasi`: `tasarruf_simulasyonu` string anahtarlı `kategori_kisinti_yuzdeleri={"<kat_id>": 20}` ile başarılı sonuç döner; geçersiz kategori anahtarı (`"abc"`, `"-1"`) veya geçersiz tarih (`"2026-99-99"`) `500` yerine `isError=True` ile güvenli Türkçe mesaj döner.
- `test_gecerli_istekler_basarisiz_kimlik_kotasi_tuketmez`: `mcp_kimlik_hiz_siniri=2` iken 5 geçerli `tools/list` isteği `200` döner; ardından 2 geçersiz PAT isteği `401`, 3.'sü `429` + `Retry-After` döner; ayrıca `mcp_hiz_siniri=2` iken 3. geçerli istek `429` + `Retry-After` döner.
- `test_son_kullanilma_throttle_ve_naive_utc`: İlk başarılı çağrı `son_kullanilma_zamani` değerini yazar; hemen sonraki çağrı SQLite naive değerle hata vermeden geçer ve 60 sn içindeki çağrı zaman damgasını değiştirmez.
- `test_gemini_anahtari_bosken_mcp_calisir`: `monkeypatch.setattr(ayarlar, "gemini_api_key", "")` iken `initialize` ve `hesap_bakiyelerini_getir` `200` döner.

- [ ] **Step 2: Testlerin başarısız olduğunu doğrula**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_mcp_katmani.py -v`
Expected: FAIL (`mcp_yoneticisi` / `/mcp` bulunamadı).

- [ ] **Step 3: `kimlik.py`, `sunucu.py`, `main.py`, `conftest.py` ve `nginx.conf` dosyalarını uygula**

- `sunucu/app/mcp_sunucu/kimlik.py`:
  - `McpKimlikAraKatmani` ASGI ara katmanı: `scope["type"] != "http"` ise doğrudan geçirir; önce `mcp_kimlik_hiz_sinirlayici.engelli_mi(f"ip:{ip}", ...)` kontrolü (`429`); `Authorization: Bearer bg_mcp_...` çıkarıp `anyio.to_thread.run_sync` ile `pat_dogrula_ve_kayit_getir` çağırır; başarısızsa `mcp_kimlik_hiz_sinirlayici.kaydet(...)` + `olay_logla("mcp_kimlik_basarisiz", ...)` + `401` (`WWW-Authenticate: Bearer`, `Cache-Control: no-store`); başarılıysa `mcp_hiz_sinirlayici.kontrol_et(f"kullanici:{kullanici_id}", ...)` (`429`); `son_kullanilma_guncelle_en_iyi_caba` (60 sn throttle, *best-effort*) çalıştırır; `mcp_kullanici_id_baglami.set(kullanici_id)` → `await self._uygulama(...)` → `finally: reset(token)`.
- `sunucu/app/mcp_sunucu/sunucu.py`:
  - Spec Bölüm 8.2'deki kurallarla `MCPServer("budgie", instructions=...)`.
  - Spec Bölüm 8.1'deki 8 salt-okunur araç (`hesap_bakiyelerini_getir`, `kategorileri_listele`, `aylik_ozet_getir`, `donem_karsilastir`, `islem_ara`, `tekrarlayan_islemleri_getir`, `ay_sonu_projeksiyonu`, `tasarruf_simulasyonu`): `kategorileri_listele` hariç diğer 7'si başında `vadesi_gelenleri_hazirla()`, tümü `anyio.to_thread.run_sync`, `model_dump(mode="json", by_alias=True)`, `AracHatasi` → `CallToolResult(isError=True, ...)` (veya SDK 2.x `ToolError`), OpenTelemetry `budgie.mcp.arac.<ad>` span + `olay_logla("mcp_arac_cagrildi", ...)`.
  - Spec Bölüm 8.3'teki 4 prompt (`aylik-durum-ozeti`, `harcama-trendi-ve-anomali`, `ay-sonu-butce-riski`, `tasarruf-hedefi-plani`).
  - `McpYonetici`: `calistir()` içinde her seferinde taze `MCPServer` + `streamable_http_app(streamable_http_path="/", stateless_http=True, json_response=True, transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=True, allowed_hosts=ayarlar.mcp_izinli_host_listesi))` + `McpKimlikAraKatmani` sarıp `session_manager.run()` başlatır.
  - `sunucu/app/mcp_sunucu/__init__.py`: `mcp_yoneticisi`'ni de dışa aktar.
- `sunucu/app/main.py`:
  - `yasam_dongusu`: `AsyncExitStack` ile `ayarlar.mcp_etkin` ise `await yigin.enter_async_context(mcp_yoneticisi.calistir())`.
  - `guvenlik_basliklari_ekle`: `istek.url.path.startswith("/auth/") or istek.url.path in ("/mcp", "/mcp/")` için `Cache-Control: no-store`.
  - `app.router.routes` içine Starlette `Route` eklemek yerine `main.py`'de `scope["path"] in ("/mcp", "/mcp/")` isteklerini `307` üretmeden doğrudan `mcp_yoneticisi.asgi_uygula(scope, receive, send)`'a yönlendiren küçük bir ASGI sarmalayıcı (veya `app` içi `Mount` öncesi yol-normalizasyon ara katmanı) kullan; `mcp_yoneticisi.asgi_uygula` alt çağrıda `scope["path"] = "/"` ve `scope["raw_path"] = b"/"` ayarlasın. (`Route` fonksiyonları Starlette tarafından `request_response` ile sarıldığından doğrudan ASGI app için kullanılmaz.)
- `sunucu/tests/conftest.py`: `api_istemcisi` içinde `mcp_oturum_fabrikasi_ayarla(test_oturum_fabrikasi)` ve `finally` içinde `mcp_oturum_fabrikasi_ayarla(None)`.
- `istemci/nginx.conf`: Spec Bölüm 4.7'deki `location ~ ^/api/mcp/?$` bloğunu `location /api/` öncesine ekle.

- [ ] **Step 4: Testlerin geçtiğini doğrula**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_mcp_katmani.py tests/test_mcp_anahtarlari.py tests/test_mcp_altyapi.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```powershell
git add sunucu/app/mcp_sunucu/__init__.py sunucu/app/mcp_sunucu/kimlik.py sunucu/app/mcp_sunucu/sunucu.py sunucu/app/main.py sunucu/tests/conftest.py istemci/nginx.conf sunucu/tests/test_mcp_katmani.py
git commit -m "feat(mcp): add stateless Streamable HTTP /mcp server with 8 read-only tools and 4 prompts"
```

---

### Task 4: İstemci `Profilim` Ekranı — MCP Erişim Anahtarları Kartı

**Files:**
- Create: `istemci/src/tipler/mcp.ts`
- Create: `istemci/src/api/mcp.ts`
- Modify: `istemci/src/sayfalar/ProfilSayfasi.tsx`
- Modify: `istemci/src/index.css` (yalnız gerekirse mevcut tasarım diline uygun minimal sınıflar)

**Interfaces:**
- Consumes: `istemci/src/api/istemci.ts` (`API_TABANI`, `ApiHatasi`, `istekGonder`), `useOturum()` (`belirtec`).
- Produces:
  - `McpAnahtari`, `McpAnahtariOlusturGirdisi`, `YeniMcpAnahtariCiktisi` (`istemci/src/tipler/mcp.ts`)
  - `mcpAnahtarlariniListele(belirtec: string): Promise<McpAnahtari[]>`
  - `mcpAnahtariOlustur(belirtec: string, veri: McpAnahtariOlusturGirdisi): Promise<YeniMcpAnahtariCiktisi>`
  - `mcpAnahtariSil(belirtec: string, anahtarId: number): Promise<void>`
  - `ProfilSayfasi` içinde **MCP Erişim Anahtarları (Salt-Okunur)** kartı: oluşturma formu (`ad` + süre seçici: `Süresiz` / `30 gün` / `90 gün` / `365 gün`), tek seferlik ham anahtar kutusu + kopyala, hazır Antigravity `~/.gemini/config/mcp_config.json` bloğu + kopyala (`API_TABANI` `/api` ise `${window.location.origin}/api/mcp`, aksi halde `${API_TABANI}/mcp`), aktif liste (`N / 10`), satır-içi onaylı iptal (`İptal et` → `Onayla` / `Vazgeç`).

- [ ] **Step 1: `istemci/src/tipler/mcp.ts` ve `istemci/src/api/mcp.ts` dosyalarını oluştur**

Task 2'deki `CamelModel` alan adlarıyla birebir eşleşen camelCase TypeScript arayüzlerini (`id`, `ad`, `anahtarOneki`, `olusturulmaZamani`, `sonKullanilmaZamani`, `sonGecerlilikZamani`, `anahtar`, `gecerlilikGunu`) ve `istekGonder` kullanan 3 API fonksiyonunu ekle (`/auth/mcp-anahtarlari`).

- [ ] **Step 2: `istemci/src/sayfalar/ProfilSayfasi.tsx` ve gerekirse `istemci/src/index.css` dosyalarını güncelle**

Mevcut **Kullanıcı bilgileri** kartı ile **Tehlikeli alan** kartı arasına **MCP Erişim Anahtarları (Salt-Okunur)** kartını ekle. Kopyalama düğmelerinde `navigator.clipboard.writeText(...)` kullan ve kopyalandı geri bildirimini göster; hata durumunda Türkçe `role="alert"` mesajı göster; `tehlike-alani` ve mevcut `kart` tasarım dilini koru.

- [ ] **Step 3: İstemci doğrulamalarını çalıştır**

Run:
```powershell
Set-Location istemci
npm run typecheck; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
npm run lint; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
npm run build
```
Expected: Üç komut da hata olmadan exit code `0` ile biter.

- [ ] **Step 4: Commit**

```powershell
git add istemci/src/tipler/mcp.ts istemci/src/api/mcp.ts istemci/src/sayfalar/ProfilSayfasi.tsx istemci/src/index.css
git commit -m "feat(istemci): add read-only MCP access key management card to profile page"
```

---

### Task 5: Proje Belgeleri Güncellemesi ve Tam Doğrulama

**Files:**
- Modify: `docs/budgie-modul-mimarisi.md`
- Modify: `docs/er-diyagrami.md`
- Modify: `docs/tehdit-modeli.md`
- Modify: `docs/teknik-gereksinimler.md`
- Modify: `README.md`

**Interfaces:**
- Consumes: Task 1–4'te tamamlanan tüm modül, tablo, uç nokta, ortam değişkeni ve UI adları.
- Produces: Güncel mimari, ER, tehdit modeli, teknik gereksinimler ve Antigravity kurulum dokümantasyonu.

- [ ] **Step 1: 5 belgeyi gerçek uygulamayla birebir örtüşecek şekilde güncelle**

- `docs/budgie-modul-mimarisi.md`: Yeni `mcp_sunucu` modülü, PAT akışı ve `FinansalAracServisi` yeniden kullanım diyagramı.
- `docs/er-diyagrami.md`: `MCP_ANAHTARLARI` tablosu ve `KULLANICILAR` (1-N) ilişkisi.
- `docs/tehdit-modeli.md`: Streamable HTTP `/mcp`, PAT hash/entropi, kesin JWT/PAT ayrımı, DNS rebinding, hız sınırlama, `%100 salt-okunur` kapsam ve `DELETE /auth/ben` temizliği.
- `docs/teknik-gereksinimler.md`: `mcp` SDK 2.x bağımlılık gerekçesi, `MCP_*` ortam değişkenleri, `/auth/mcp-anahtarlari` ve `/mcp` uç noktaları.
- `README.md`: MCP katmanı bölümü, `Profilim` üzerinden anahtar üretimi, yerel (`http://localhost:8000/mcp`) ve Docker (`http://localhost:8080/api/mcp`) Antigravity `mcp_config.json` örneği ve test komutu.

- [ ] **Step 2: Tüm sunucu ve istemci doğrulama paketini çalıştır**

Run:
```powershell
Set-Location sunucu
.\.venv\Scripts\python.exe -m pytest -v; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Set-Location ..\istemci
npm run typecheck; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
npm run lint; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
npm run build
```
Expected: Tüm sunucu testleri ve istemci kontrolleri `0` çıkış koduyla geçer.

- [ ] **Step 3: Commit**

```powershell
git add docs/budgie-modul-mimarisi.md docs/er-diyagrami.md docs/tehdit-modeli.md docs/teknik-gereksinimler.md README.md
git commit -m "docs: document read-only MCP layer, PAT schema, threat model, and Antigravity setup"
```
