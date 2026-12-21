import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, BaseMessage
from sqlalchemy import Engine
from sqlalchemy.orm import Session

# Uygulama ayarları içe aktarılmadan önce test gizli anahtarını belirler.
os.environ.setdefault(
    "SECRET_KEY",
    "test-budgie-gizli-anahtar-en-az-32-karakter-0123",
)

from app.asistan.depolama import CheckpointYoneticisi  # noqa: E402
from app.asistan.graf import AsistanGrafi, RotaKarari  # noqa: E402
from app.asistan.yonlendirici import (  # noqa: E402
    asistan_grafi_getir,
    asistan_oturum_fabrikasi_getir,
    checkpoint_yoneticisi_getir,
)
from app.ayarlar import ayarlar  # noqa: E402
from app.guvenlik import (  # noqa: E402
    asistan_hiz_sinirlayici,
    giris_hiz_sinirlayici,
    mcp_hiz_sinirlayici,
    mcp_kimlik_hiz_sinirlayici,
)
from app.main import app  # noqa: E402
from app.mcp_sunucu import mcp_oturum_fabrikasi_ayarla  # noqa: E402
from app.veritabani import motor_olustur, veritabani_oturumu, veritabanini_olustur  # noqa: E402


class SahteSohbetModeli:
    """Testlerde gerçek Gemini çağrısı olmadan çalışan minimal sahte sohbet modeli."""

    def __init__(
        self,
        model_adi: str = "sahte-gemini-test",
        *,
        yapisal_sema: Any = None,
    ) -> None:
        self.model_name = model_adi
        self._yapisal_sema = yapisal_sema

    def bind_tools(self, _tools: list[Any], **_kwargs: Any) -> "SahteSohbetModeli":
        return self

    def with_structured_output(self, schema: Any, **_kwargs: Any) -> "SahteSohbetModeli":
        return SahteSohbetModeli(self.model_name, yapisal_sema=schema)

    def invoke(self, _messages: list[BaseMessage], **_kwargs: Any) -> Any:
        if self._yapisal_sema is not None and self._yapisal_sema.__name__ == "RotaKarari":
            return RotaKarari(rota="hizli_sorgu", gerekce="varsayilan test rotasi")
        return AIMessage(content="Sahte asistan yanıtı.")


class SahteModelSaglayici:
    """Testlerde AsistanGrafi içine sahte hızlı ve güçlü model sağlar."""

    def __init__(self, hizli: Any | None = None, guclu: Any | None = None) -> None:
        self._hizli = hizli if hizli is not None else SahteSohbetModeli("sahte-hizli")
        self._guclu = guclu if guclu is not None else SahteSohbetModeli("sahte-guclu")

    def hizli_model_getir(self) -> Any:
        return self._hizli

    def guclu_model_getir(self) -> Any:
        return self._guclu


@pytest.fixture(autouse=True)
def hiz_sinirlayici_sifirla() -> Iterator[None]:
    """Her testten önce ve sonra bellek içi hız sınırlayıcıları sıfırlar."""
    giris_hiz_sinirlayici.sifirla()
    asistan_hiz_sinirlayici.sifirla()
    mcp_hiz_sinirlayici.sifirla()
    mcp_kimlik_hiz_sinirlayici.sifirla()
    yield
    giris_hiz_sinirlayici.sifirla()
    asistan_hiz_sinirlayici.sifirla()
    mcp_hiz_sinirlayici.sifirla()
    mcp_kimlik_hiz_sinirlayici.sifirla()


@pytest.fixture()
def izole_motor(tmp_path: Path) -> Iterator[Engine]:
    """Her test için geçici ve izole bir SQLite veritabanı motoru oluşturur."""
    vt_yolu = tmp_path / "api_test.db"
    motor = motor_olustur(f"sqlite:///{vt_yolu.as_posix()}")
    veritabanini_olustur(motor)
    try:
        yield motor
    finally:
        motor.dispose()


@pytest.fixture()
def izole_checkpoint(tmp_path: Path) -> Iterator[CheckpointYoneticisi]:
    """Her test için geçici ve izole bir LangGraph checkpoint veritabanı açar."""
    yonetici = CheckpointYoneticisi(tmp_path / "checkpoint_test.db")
    try:
        yield yonetici
    finally:
        yonetici.kapat()


@pytest.fixture()
def api_oturumu(izole_motor: Engine) -> Iterator[Session]:
    """İzole test veritabanı üzerinde doğrudan doğrulama yapmak için oturum açar."""
    with Session(izole_motor) as db:
        yield db


@pytest.fixture()
def api_istemcisi(
    izole_motor: Engine,
    izole_checkpoint: CheckpointYoneticisi,
) -> Iterator[TestClient]:
    """FastAPI uygulamasını izole DB, izole checkpoint ve sahte modele bağlayan TestClient."""

    def test_oturumu_sagla() -> Iterator[Session]:
        with Session(izole_motor) as db:
            yield db

    @contextmanager
    def test_oturum_fabrikasi() -> Iterator[Session]:
        with Session(izole_motor) as db:
            yield db

    def test_asistan_grafi() -> AsistanGrafi:
        return AsistanGrafi(
            checkpointer=izole_checkpoint,
            model_saglayici=SahteModelSaglayici(),
            zaman_asimi_saniye=ayarlar.asistan_zaman_asimi_saniye,
        )

    app.dependency_overrides[veritabani_oturumu] = test_oturumu_sagla
    app.dependency_overrides[asistan_oturum_fabrikasi_getir] = lambda: test_oturum_fabrikasi
    app.dependency_overrides[checkpoint_yoneticisi_getir] = lambda: izole_checkpoint
    app.dependency_overrides[asistan_grafi_getir] = test_asistan_grafi
    mcp_oturum_fabrikasi_ayarla(test_oturum_fabrikasi)
    try:
        with TestClient(app) as istemci:
            yield istemci
    finally:
        mcp_oturum_fabrikasi_ayarla(None)
        app.dependency_overrides.clear()
