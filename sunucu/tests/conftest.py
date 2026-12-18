import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

# Uygulama ayarları içe aktarılmadan önce test gizli anahtarını belirler.
os.environ.setdefault(
    "SECRET_KEY",
    "test-budgie-gizli-anahtar-en-az-32-karakter-0123",
)

from app.guvenlik import giris_hiz_sinirlayici  # noqa: E402
from app.main import app  # noqa: E402
from app.veritabani import motor_olustur, veritabani_oturumu, veritabanini_olustur  # noqa: E402


@pytest.fixture(autouse=True)
def hiz_sinirlayici_sifirla() -> Iterator[None]:
    """Her testten önce ve sonra bellek içi giriş hız sınırlayıcısını sıfırlar."""
    giris_hiz_sinirlayici.sifirla()
    yield
    giris_hiz_sinirlayici.sifirla()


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
def api_oturumu(izole_motor: Engine) -> Iterator[Session]:
    """İzole test veritabanı üzerinde doğrudan doğrulama yapmak için oturum açar."""
    with Session(izole_motor) as db:
        yield db


@pytest.fixture()
def api_istemcisi(izole_motor: Engine) -> Iterator[TestClient]:
    """FastAPI uygulamasını izole test veritabanına bağlayan TestClient sunar."""

    def test_oturumu_sagla() -> Iterator[Session]:
        with Session(izole_motor) as db:
            yield db

    app.dependency_overrides[veritabani_oturumu] = test_oturumu_sagla
    try:
        with TestClient(app) as istemci:
            yield istemci
    finally:
        app.dependency_overrides.clear()
