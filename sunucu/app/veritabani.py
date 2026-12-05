from collections.abc import Iterator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

from .ayarlar import ayarlar


motor = create_engine(ayarlar.veritabani_url)


@event.listens_for(motor, "connect")
def yabanci_anahtarlari_etkinlestir(baglanti, _baglanti_kaydi) -> None:
    imlec = baglanti.cursor()
    try:
        imlec.execute("PRAGMA foreign_keys=ON")
    finally:
        imlec.close()


def veritabani_oturumu() -> Iterator[Session]:
    with Session(motor) as oturum:
        yield oturum
