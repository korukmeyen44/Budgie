"""Asistan günlükleme, gizli veri maskeleme ve hata sınıflandırma testleri."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime, UTC
import json
import logging
from pathlib import Path
import sqlite3
import time
from typing import Any

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, BaseMessage, ToolMessage
from pydantic import ValidationError
from sqlalchemy import Engine
from sqlalchemy.exc import OperationalError as SAOperationalError
from sqlalchemy.orm import Session

from app.asistan.araclar import (
    AracHatasi,
    FinansalAracServisi,
    guvenli_kullanici_verisi_etiketle,
)
from app.asistan.depolama import CheckpointYoneticisi
from app.asistan.dogrulayici import dogrula_deterministik, dogrula_llm
from app.asistan.graf import AsistanGrafi, GrafOlayi, RotaKarari
from app.asistan.gunluk import (
    asistan_gunluklemesini_yapilandir,
    hassas_metin_maskele,
    olay_logla,
)
from app.asistan.hatalar import (
    AsistanBaglantiHatasi,
    AsistanCiktiHatasi,
    AsistanDepolamaHatasi,
    AsistanGrafHatasi,
    AsistanGuvenlikEngeliHatasi,
    AsistanKimlikHatasi,
    AsistanKotaHatasi,
    AsistanModelBulunamadiHatasi,
    AsistanYapilandirmaHatasi,
    AsistanZamanAsimiHatasi,
    llm_hatasini_siniflandir,
)
from app.asistan.llm import GeminiModelSaglayici
from app.asistan.semalar import EylemTaslagi
from app.asistan.yonlendirici import asistan_grafi_getir
from app.ayarlar import Ayarlar, ayarlar
from app.main import app
from app.modeller import AsistanMesaji, AsistanOturumu, Hesap, Kategori, Kullanici


def _oturum_fabrikasi(motor: Engine):
    @contextmanager
    def fabrika() -> Iterator[Session]:
        with Session(motor) as oturum:
            yield oturum

    return fabrika


class _EsnekModel:
    def __init__(self, model_adi: str, uretici, *, yapisal_sema: Any = None, araclar=None):
        self.model_name = model_adi
        self._uretici = uretici
        self._yapisal_sema = yapisal_sema
        self._araclar = list(araclar or [])

    def bind_tools(self, tools: list[Any], **_kwargs: Any) -> "_EsnekModel":
        return _EsnekModel(self.model_name, self._uretici, yapisal_sema=self._yapisal_sema, araclar=tools)

    def with_structured_output(self, schema: Any, **_kwargs: Any) -> "_EsnekModel":
        return _EsnekModel(self.model_name, self._uretici, yapisal_sema=schema, araclar=self._araclar)

    def invoke(self, messages: list[BaseMessage], **_kwargs: Any) -> Any:
        return self._uretici(messages=messages, yapisal_sema=self._yapisal_sema, araclar=self._araclar)


class _EsnekSaglayici:
    def __init__(self, hizli_uretici, guclu_uretici=None):
        self._hizli = _EsnekModel("test-hizli", hizli_uretici)
        self._guclu = _EsnekModel("test-guclu", guclu_uretici or hizli_uretici)

    def hizli_model_getir(self) -> _EsnekModel:
        return self._hizli

    def guclu_model_getir(self) -> _EsnekModel:
        return self._guclu


def _kullanici_olustur_ve_giris(istemci: TestClient, ad: str, sifre: str = "Sifre1234!") -> tuple[int, dict[str, str]]:
    kayit = istemci.post("/auth/kayit", json={"kullaniciAdi": ad, "sifre": sifre})
    assert kayit.status_code == 201
    giris = istemci.post("/auth/token", data={"username": ad, "password": sifre})
    assert giris.status_code == 200
    return kayit.json()["id"], {"Authorization": f"Bearer {giris.json()['access_token']}"}


def _sse_olaylari(ham_metin: str) -> list[tuple[str, dict[str, Any]]]:
    sonuc: list[tuple[str, dict[str, Any]]] = []
    for blok in ham_metin.strip().split("\n\n"):
        if not blok.strip():
            continue
        tur = ""
        satirlar: list[str] = []
        for satir in blok.splitlines():
            if satir.startswith("event:"):
                tur = satir.split(":", 1)[1].strip()
            elif satir.startswith("data:"):
                satirlar.append(satir.split(":", 1)[1].strip())
        if tur and satirlar:
            sonuc.append((tur, json.loads("\n".join(satirlar))))
    return sonuc


# ---------------------------------------------------------------------------
# 1. Günlükleme yapılandırması ve gizli veri maskeleme
# ---------------------------------------------------------------------------


def test_gunlukleme_yapilandirma_idempotent_ve_seviye_dogrulama() -> None:
    logger1 = asistan_gunluklemesini_yapilandir("debug")
    assert logger1.level == logging.DEBUG
    assert logger1.propagate is True
    sayac1 = len([h for h in logger1.handlers if getattr(h, "_budgie_asistan_isleyici", False)])
    assert sayac1 == 1

    logger2 = asistan_gunluklemesini_yapilandir("INFO")
    assert logger2 is logger1
    assert logger2.level == logging.INFO
    sayac2 = len([h for h in logger2.handlers if getattr(h, "_budgie_asistan_isleyici", False)])
    assert sayac2 == 1

    ayar = Ayarlar(secret_key="x" * 40, asistan_log_seviyesi="warning")
    assert ayar.asistan_log_seviyesi == "WARNING"

    with pytest.raises(ValidationError):
        Ayarlar(secret_key="x" * 40, asistan_log_seviyesi="TRACE")


def test_hassas_metin_maskele_ve_satir_sonu_temizligi(caplog: pytest.LogCaptureFixture) -> None:
    ham = (
        "Hata AIzaSyD1234567890abcdef123456 Bearer eyJhbGciOiJIUzI1NiJ9.abc.def "
        "api_key=gizli-deger-123 google_api_key:baska_gizli"
    )
    maskeli = hassas_metin_maskele(ham)
    assert "AIzaSyD1234567890" not in maskeli
    assert "[GIZLI_ANAHTAR]" in maskeli
    assert "eyJhbGciOiJIUzI1NiJ9" not in maskeli
    assert "Bearer [GIZLI_BELIRTEC]" in maskeli
    assert "gizli-deger-123" not in maskeli
    assert "baska_gizli" not in maskeli

    test_logger = logging.getLogger("app.asistan.test_maskeleme")
    with caplog.at_level(logging.INFO, logger="app.asistan.test_maskeleme"):
        olay_logla(
            test_logger,
            logging.INFO,
            "test_olay",
            "satir1\nsatir2 AIzaSySecretKey999999999",
            detay="deger1\r\ndeger2 Bearer token.123.456",
            bos_alan=None,
        )

    assert len(caplog.records) == 1
    cikti = caplog.records[0].getMessage()
    assert "[test_olay]" in cikti
    assert "\n" not in cikti
    assert "\r" not in cikti
    assert "AIzaSySecretKey999999999" not in cikti
    assert "token.123.456" not in cikti
    assert "bos_alan" not in cikti


# ---------------------------------------------------------------------------
# 2. Hata sınıflandırma
# ---------------------------------------------------------------------------


class _StatusHatasi(Exception):
    def __init__(self, mesaj: str, status_code: int) -> None:
        super().__init__(mesaj)
        self.status_code = status_code


class _ResourceExhausted(Exception):
    pass


class _BlockedPromptException(Exception):
    pass


@pytest.mark.parametrize(
    ("hata", "beklenen_sinif", "beklenen_kod", "beklenen_http", "yeniden"),
    [
        (TimeoutError("deadline exceeded"), AsistanZamanAsimiHatasi, "zaman_asimi", 504, True),
        (
            _StatusHatasi("API key not valid AIzaSyTest1234567890123", 401),
            AsistanKimlikHatasi,
            "llm_kimlik_hatasi",
            503,
            False,
        ),
        (_StatusHatasi("PERMISSION_DENIED", 403), AsistanKimlikHatasi, "llm_kimlik_hatasi", 503, False),
        (_ResourceExhausted("quota exceeded"), AsistanKotaHatasi, "llm_kota_asimi", 429, True),
        (
            _StatusHatasi("model is not found for api version", 404),
            AsistanModelBulunamadiHatasi,
            "llm_model_bulunamadi",
            503,
            False,
        ),
        (
            _BlockedPromptException("SAFETY block"),
            AsistanGuvenlikEngeliHatasi,
            "llm_guvenlik_engeli",
            422,
            False,
        ),
        (
            json.JSONDecodeError("bad json", "{", 1),
            AsistanCiktiHatasi,
            "llm_gecersiz_cikti",
            502,
            True,
        ),
        (
            sqlite3.OperationalError("database is locked"),
            AsistanDepolamaHatasi,
            "depolama_hatasi",
            500,
            True,
        ),
        (
            _StatusHatasi("service unavailable", 503),
            AsistanBaglantiHatasi,
            "llm_baglanti_hatasi",
            503,
            True,
        ),
        (RuntimeError("bilinmeyen ic hata"), AsistanGrafHatasi, "graf_hatasi", 500, False),
    ],
)
def test_llm_hatasini_siniflandir(
    hata: BaseException,
    beklenen_sinif: type[Exception],
    beklenen_kod: str,
    beklenen_http: int,
    yeniden: bool,
) -> None:
    sinifli = llm_hatasini_siniflandir(hata, model_adi="gemini-2.5-flash")
    assert isinstance(sinifli, beklenen_sinif)
    assert sinifli.kod == beklenen_kod
    assert sinifli.durum_kodu == beklenen_http
    assert sinifli.yeniden_denenebilir is yeniden
    if sinifli.detay:
        assert "AIzaSyTest1234567890123" not in sinifli.detay


# ---------------------------------------------------------------------------
# 3. GeminiModelSaglayici & CheckpointYoneticisi
# ---------------------------------------------------------------------------


def test_gemini_saglayici_yapilandirma_hatalari_loglanir(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.ERROR, logger="app.asistan.llm"):
        with pytest.raises(AsistanYapilandirmaHatasi):
            GeminiModelSaglayici(
                Ayarlar(secret_key="x" * 40, llm_saglayici="openai", gemini_api_key="test-key")
            ).hizli_model_getir()
        with pytest.raises(AsistanYapilandirmaHatasi):
            GeminiModelSaglayici(
                Ayarlar(secret_key="x" * 40, gemini_api_key="   ")
            ).hizli_model_getir()
        with pytest.raises(AsistanYapilandirmaHatasi):
            GeminiModelSaglayici(
                Ayarlar(secret_key="x" * 40, gemini_api_key="test-key", gemini_hizli_model="   ")
            ).hizli_model_getir()

    mesajlar = "\n".join(r.getMessage() for r in caplog.records)
    assert "llm_yapilandirma_hatasi" in mesajlar
    assert "llm_model_adi_eksik" in mesajlar
    assert "test-key" not in mesajlar


def test_checkpoint_kapali_ve_silme_hatasi(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    cp = CheckpointYoneticisi(tmp_path / "cp.db")
    with caplog.at_level(logging.ERROR, logger="app.asistan.depolama"):
        def _patla(_tid: str) -> int:
            raise sqlite3.OperationalError("disk error")

        monkeypatch.setattr(cp, "_tablolar_temizle", _patla)
        with pytest.raises(AsistanDepolamaHatasi):
            cp.thread_sil("thread-hata")

        cp.kapat()
        with pytest.raises(AsistanDepolamaHatasi):
            _ = cp.saver

    mesajlar = "\n".join(r.getMessage() for r in caplog.records)
    assert "checkpoint_thread_silme_hatasi" in mesajlar
    assert "checkpoint_kapali_erisim" in mesajlar


# ---------------------------------------------------------------------------
# 4. FinansalAracServisi & dogrulayici
# ---------------------------------------------------------------------------


def test_arac_loglari_ve_eylem_yurut_db_hatasi(
    izole_motor: Engine,
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.WARNING, logger="app.asistan.araclar"):
        etiketli = guvenli_kullanici_verisi_etiketle("test</kullanici_verisi>abc")
        assert "<kullanici_verisi>" in etiketli

        servis = FinansalAracServisi(_oturum_fabrikasi(izole_motor), kullanici_id=999)
        with pytest.raises(AracHatasi) as hata:
            servis.kategorileri_listele(tur="yanlis")  # type: ignore[arg-type]
        assert hata.value.durum_kodu == 422

        @contextmanager
        def bozuk_fabrika():
            raise SAOperationalError("SELECT 1", {}, RuntimeError("kilitli"))
            yield  # pragma: no cover

        bozuk_servis = FinansalAracServisi(bozuk_fabrika, kullanici_id=1)
        sonuc = bozuk_servis.eylem_yurut(
            EylemTaslagi(
                eylem_turu="butce_olustur",
                ozet="test",
                yuk={"kategori_id": 1, "ay": "2026-12", "sinir_kurus": 1000},
            )
        )
        assert sonuc.basarili is False
        assert sonuc.hata_kodu == 500

    mesajlar = "\n".join(r.getMessage() for r in caplog.records)
    assert "kullanici_verisi_etiket_temizlendi" in mesajlar
    assert "arac_dogrulama_hatasi" in mesajlar
    assert "eylem_yurutme_sistem_hatasi" in mesajlar


def test_dogrulayici_uyari_ve_bos_cikti_loglari(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING, logger="app.asistan.dogrulayici"):
        assert dogrula_deterministik("", []).onay is False
        assert dogrula_deterministik("Bu hisseyi kesin al.", []).onay is False
        assert dogrula_deterministik("Harcamanız 9.999,00 TL.", ['{"tutar_kurus": 100}']).uyari_notu

        bos_model = _EsnekModel("bos-verifier", lambda **_: None)
        sonuc_bos = dogrula_llm(bos_model, "Özet", [])
        assert sonuc_bos.onay is True
        assert sonuc_bos.uyari_notu is not None

        def _kota(**_kwargs):
            raise _ResourceExhausted("quota exceeded")

        hata_model = _EsnekModel("hata-verifier", _kota)
        sonuc_hata = dogrula_llm(hata_model, "Özet", [])
        assert sonuc_hata.onay is True
        assert sonuc_hata.uyari_notu is not None

    mesajlar = "\n".join(r.getMessage() for r in caplog.records)
    assert "dogrulama_bos_yanit" in mesajlar
    assert "dogrulama_yasak_kalip" in mesajlar
    assert "dogrulama_tutar_uyusmazligi" in mesajlar
    assert "dogrulama_llm_bos_cikti" in mesajlar
    assert "dogrulama_llm_hatasi" in mesajlar


# ---------------------------------------------------------------------------
# 5. AsistanGrafi hata kodları, zaman aşımı, yetkisiz araç ve korelasyon logları
# ---------------------------------------------------------------------------


def _graf_kullanicisi(motor: Engine) -> int:
    with Session(motor) as db:
        kullanici = Kullanici(
            kullanici_adi="log_graf_user",
            sifre_ozeti="$2b$12$ornek.ozet",
            rol="kullanici",
        )
        db.add(kullanici)
        db.commit()
        return kullanici.id


def test_graf_yonlendirici_bos_karar_ve_siniflandirilmis_hatalar(
    izole_motor: Engine,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    kullanici_id = _graf_kullanicisi(izole_motor)
    fabrika = _oturum_fabrikasi(izole_motor)

    senaryolar: list[tuple[Any, str]] = [
        (lambda **_: None, "llm_gecersiz_cikti"),
        (lambda **_: (_ for _ in ()).throw(_ResourceExhausted("quota")), "llm_kota_asimi"),
        (lambda **_: (_ for _ in ()).throw(_StatusHatasi("invalid api key", 401)), "llm_kimlik_hatasi"),
        (lambda **_: (_ for _ in ()).throw(_StatusHatasi("model not found", 404)), "llm_model_bulunamadi"),
        (lambda **_: (_ for _ in ()).throw(_BlockedPromptException("safety")), "llm_guvenlik_engeli"),
        (lambda **_: (_ for _ in ()).throw(_StatusHatasi("service unavailable", 503)), "llm_baglanti_hatasi"),
        (lambda **_: (_ for _ in ()).throw(TimeoutError("timed out")), "zaman_asimi"),
    ]

    for idx, (uretici, beklenen_kod) in enumerate(senaryolar):
        caplog.clear()
        cp = CheckpointYoneticisi(tmp_path / f"cp_{idx}.db")
        graf = AsistanGrafi(cp, _EsnekSaglayici(uretici), zaman_asimi_saniye=10)
        try:
            with caplog.at_level(logging.INFO, logger="app.asistan.graf"):
                olaylar = list(graf.calistir(f"oturum-{idx}", kullanici_id, fabrika, "Merhaba"))
        finally:
            cp.kapat()

        hata_olaylari = [o for o in olaylar if o.tur == "hata"]
        assert hata_olaylari
        assert hata_olaylari[-1].veri["kod"] == beklenen_kod
        log_metni = "\n".join(r.getMessage() for r in caplog.records)
        assert f"oturum_id=oturum-{idx}" in log_metni
        assert "calisma_id=" in log_metni
        assert f"hata_kodu={beklenen_kod}" in log_metni


def test_graf_zaman_asimi_yetkisiz_arac_ve_basari_loglari(
    izole_motor: Engine,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    kullanici_id = _graf_kullanicisi(izole_motor)
    fabrika = _oturum_fabrikasi(izole_motor)

    def _yavas(**_kwargs):
        time.sleep(0.4)
        return RotaKarari(rota="hizli_sorgu", gerekce="yavas")

    cp_timeout = CheckpointYoneticisi(tmp_path / "cp_timeout.db")
    graf_timeout = AsistanGrafi(cp_timeout, _EsnekSaglayici(_yavas), zaman_asimi_saniye=0.1)  # type: ignore[arg-type]
    try:
        with caplog.at_level(logging.INFO, logger="app.asistan.graf"):
            olaylar = list(graf_timeout.calistir("oturum-timeout", kullanici_id, fabrika, "Bekle"))
    finally:
        cp_timeout.kapat()

    assert any(o.tur == "hata" and o.veri["kod"] == "zaman_asimi" for o in olaylar)
    assert "graf_zaman_asimi" in "\n".join(r.getMessage() for r in caplog.records)

    caplog.clear()

    def _yetkisiz_arac(*, messages, yapisal_sema, araclar):
        if yapisal_sema is not None and yapisal_sema.__name__ == "RotaKarari":
            return RotaKarari(rota="hizli_sorgu", gerekce="test")
        if any(isinstance(m, ToolMessage) for m in messages):
            return AIMessage(content="Yetkisiz araç reddedildi.")
        return AIMessage(
            content="",
            tool_calls=[{"id": "c1", "name": "islem_ekleme_taslagi_hazirla", "args": {}}],
        )

    cp_ok = CheckpointYoneticisi(tmp_path / "cp_ok.db")
    graf_ok = AsistanGrafi(cp_ok, _EsnekSaglayici(_yetkisiz_arac), zaman_asimi_saniye=10)
    try:
        with caplog.at_level(logging.INFO, logger="app.asistan.graf"):
            olaylar_ok = list(graf_ok.calistir("oturum-ok", kullanici_id, fabrika, "Test"))
    finally:
        cp_ok.kapat()

    assert any(o.tur == "tamamlandi" for o in olaylar_ok)
    log_metni = "\n".join(r.getMessage() for r in caplog.records)
    assert "graf_calisma_basladi" in log_metni
    assert "yonlendirici_karari" in log_metni
    assert "yetkisiz_arac_cagrisi" in log_metni
    assert "graf_tamamlandi" in log_metni
    assert "rota=hizli_sorgu" in log_metni
    assert "sure_ms=" in log_metni


# ---------------------------------------------------------------------------
# 6. FastAPI /asistan/* bozuk JSON dayanıklılığı ve log doğrulaması
# ---------------------------------------------------------------------------


def test_api_bozuk_json_loglanir_ve_dayaniklidir(
    api_istemcisi: TestClient,
    api_oturumu: Session,
    izole_checkpoint: CheckpointYoneticisi,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    monkeypatch.setattr(ayarlar, "gemini_api_key", "sahte-test-anahtari")
    kullanici_id, baslik = _kullanici_olustur_ve_giris(api_istemcisi, "bozuk_json_user")

    oturum_id = api_istemcisi.post("/asistan/oturumlar", json={}, headers=baslik).json()["id"]
    api_oturumu.add(
        AsistanMesaji(
            oturum_id=oturum_id,
            kullanici_id=kullanici_id,
            rol="asistan",
            icerik="Bozuk kayıt testi",
            iz_ozeti_json="{bozuk-json",
            eylem_taslagi_json="{bozuk-taslak",
            eylem_durumu="onay_bekliyor",
            olusturulma_zamani=datetime.now(UTC).replace(tzinfo=None),
        )
    )
    api_oturumu.commit()

    with caplog.at_level(logging.WARNING, logger="app.asistan.yonlendirici"):
        detay = api_istemcisi.get(f"/asistan/oturumlar/{oturum_id}", headers=baslik)
        assert detay.status_code == 200
        mesaj = detay.json()["mesajlar"][0]
        assert mesaj["izOzeti"] is None
        assert mesaj["eylemTaslagi"] is None

        karar = api_istemcisi.post(
            f"/asistan/oturumlar/{oturum_id}/eylem-karari",
            json={"karar": "onayla"},
            headers=baslik,
        )
        assert karar.status_code == 409

        olmayan = api_istemcisi.get("/asistan/oturumlar/yok-boyle-oturum", headers=baslik)
        assert olmayan.status_code == 404

    log_metni = "\n".join(r.getMessage() for r in caplog.records)
    assert "iz_ozeti_cozme_hatasi" in log_metni
    assert "eylem_taslagi_cozme_hatasi" in log_metni
    assert "bekleyen_taslak_okunamadi" in log_metni
    assert "oturum_bulunamadi" in log_metni


def test_api_sse_siniflandirilmis_hata_ve_yapilandirma_loglari(
    api_istemcisi: TestClient,
    izole_checkpoint: CheckpointYoneticisi,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    _, baslik = _kullanici_olustur_ve_giris(api_istemcisi, "sse_hata_user")
    oturum_id = api_istemcisi.post("/asistan/oturumlar", json={}, headers=baslik).json()["id"]

    with caplog.at_level(logging.WARNING, logger="app.asistan"):
        monkeypatch.setattr(ayarlar, "gemini_api_key", "")
        anahtarsiz = api_istemcisi.post(
            f"/asistan/oturumlar/{oturum_id}/mesajlar",
            json={"mesaj": "Merhaba"},
            headers=baslik,
        )
        assert anahtarsiz.status_code == 503

        monkeypatch.setattr(ayarlar, "gemini_api_key", "sahte-test-anahtari")

        def _kota_graf() -> AsistanGrafi:
            return AsistanGrafi(
                checkpointer=izole_checkpoint,
                model_saglayici=_EsnekSaglayici(
                    lambda **_: (_ for _ in ()).throw(_ResourceExhausted("quota exceeded"))
                ),
                zaman_asimi_saniye=10,
            )

        app.dependency_overrides[asistan_grafi_getir] = _kota_graf
        with api_istemcisi.stream(
            "POST",
            f"/asistan/oturumlar/{oturum_id}/mesajlar",
            json={"mesaj": "Bakiye?"},
            headers=baslik,
        ) as yanit:
            assert yanit.status_code == 200
            olaylar = _sse_olaylari(yanit.read().decode("utf-8"))

    assert any(tur == "hata" and veri["kod"] == "llm_kota_asimi" for tur, veri in olaylar)
    log_metni = "\n".join(r.getMessage() for r in caplog.records)
    assert "yapilandirma_eksik_veya_gecersiz" in log_metni
    assert "sse_hata_gonderildi" in log_metni
