from collections.abc import Iterator

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session

from .ayarlar import ayarlar


class TabanModel(DeclarativeBase):
    """Tüm SQLAlchemy ORM modellerinin bağlandığı ortak taban ve metadata kaydı."""


def motor_olustur(veritabani_url: str) -> Engine:
    """Verilen bağlantı adresine uygun SQLAlchemy motoru oluşturur."""
    if veritabani_url.startswith("sqlite"):
        # FastAPI istekleri iş parçacığı havuzunda (threadpool) çalışabildiği için
        # SQLite'ın aynı bağlantıyı farklı iş parçacıklarında kullanmasına izin verilir.
        yeni_motor = create_engine(
            veritabani_url,
            connect_args={"check_same_thread": False},
        )

        # SQLite'da yabancı anahtar (FK) denetimi varsayılan olarak kapalı gelir;
        # ON DELETE CASCADE/RESTRICT ve bileşik sahiplik FK'lerinin çalışması için
        # her yeni bağlantıda PRAGMA foreign_keys=ON etkinleştirilir.
        @event.listens_for(yeni_motor, "connect")
        def yabanci_anahtarlari_etkinlestir(baglanti, _baglanti_kaydi) -> None:
            imlec = baglanti.cursor()
            try:
                imlec.execute("PRAGMA foreign_keys=ON")
            finally:
                imlec.close()

        return yeni_motor

    return create_engine(veritabani_url)


# Uygulama genelinde paylaşılan varsayılan veritabanı motoru.
motor = motor_olustur(ayarlar.veritabani_url)


def veritabanini_olustur(hedef_motor: Engine | None = None) -> None:
    """Tanımlı çekirdek tabloları hedef veritabanında oluşturur."""
    # Tabloların TabanModel.metadata üzerine kaydedilmesi için modeller içe aktarılır.
    from . import modeller  # noqa: F401

    # CREATE TABLE IF NOT EXISTS mantığıyla çalışır: mevcut tabloları ve içindeki
    # kalıcı verileri silmez, yalnızca eksik tabloları ve indeksleri oluşturur.
    TabanModel.metadata.create_all(bind=hedef_motor or motor)


def veritabani_oturumu() -> Iterator[Session]:
    """Her API isteği için yeni bir SQLAlchemy oturumu açar ve istek bitince kapatır."""
    with Session(motor) as oturum:
        yield oturum
