"""Budgie'nin 5 çekirdek veritabanı tablosunu tanımlayan SQLAlchemy 2 ORM modelleri.

Not: Banka dökümü aktarımı için planlanan `ice_aktarmalar` tablosu ve
`islemler.ice_aktarma_id` ilişkisi Akış 4 aşamasında eklenecektir.
"""

from datetime import date

from sqlalchemy import (
    CheckConstraint,
    Date,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .veritabani import TabanModel


class Kullanici(TabanModel):
    """Uygulama kullanıcısı ve rol bilgisi."""

    __tablename__ = "kullanicilar"
    __table_args__ = (
        # Aynı kullanıcı adıyla ikinci kayıt açılmasını engeller (API'de 409 temelini sağlar).
        UniqueConstraint("kullanici_adi", name="uq_kullanicilar_kullanici_adi"),
        CheckConstraint("rol IN ('kullanici', 'yonetici')", name="ck_kullanicilar_rol"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    kullanici_adi: Mapped[str] = mapped_column(String(100), nullable=False)
    sifre_ozeti: Mapped[str] = mapped_column(String(255), nullable=False)
    rol: Mapped[str] = mapped_column(String(20), nullable=False, default="kullanici")

    # passive_deletes=True: alt kayıtların silinmesini veritabanındaki ON DELETE CASCADE'e bırakır.
    hesaplar: Mapped[list["Hesap"]] = relationship(
        back_populates="kullanici",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    kategoriler: Mapped[list["Kategori"]] = relationship(
        back_populates="kullanici",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    # Islem.kullanici_id hem Kullanici'ya hem de (hesap_id, kullanici_id) bileşik FK'sine
    # katıldığı için foreign_keys ve overlaps tanımlanarak SQLAlchemy belirsizlik uyarısı önlenir.
    islemler: Mapped[list["Islem"]] = relationship(
        back_populates="kullanici",
        foreign_keys="[Islem.kullanici_id]",
        cascade="all, delete-orphan",
        passive_deletes=True,
        overlaps="hesap,islemler",
    )
    butceler: Mapped[list["Butce"]] = relationship(
        back_populates="kullanici",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class Hesap(TabanModel):
    """Kullanıcıya ait nakit, banka veya kredi hesabı."""

    __tablename__ = "hesaplar"
    __table_args__ = (
        # islemler tablosundaki bileşik (hesap_id, kullanici_id) yabancı anahtarının
        # hedef gösterebilmesi için (id, kullanici_id) çifti benzersiz tanımlanır.
        UniqueConstraint("id", "kullanici_id", name="uq_hesaplar_id_kullanici_id"),
        CheckConstraint("tur IN ('nakit', 'banka', 'kredi')", name="ck_hesaplar_tur"),
        Index("ix_hesaplar_kullanici_id", "kullanici_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    kullanici_id: Mapped[int] = mapped_column(
        ForeignKey("kullanicilar.id", ondelete="CASCADE"),
        nullable=False,
    )
    ad: Mapped[str] = mapped_column(String(120), nullable=False)
    tur: Mapped[str] = mapped_column(String(20), nullable=False)
    # Kayan nokta yuvarlama hatasını önlemek için tüm parasal tutarlar tam sayı kuruş tutulur;
    # kredi veya borçlu hesaplar için sıfır ya da negatif açılış bakiyesi olabilir.
    acilis_kurus: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    kullanici: Mapped["Kullanici"] = relationship(back_populates="hesaplar")
    # Bileşik sahiplik FK'si üzerinden bağlı işlemler; hesap silinince işlemleri de silinir.
    islemler: Mapped[list["Islem"]] = relationship(
        back_populates="hesap",
        foreign_keys="[Islem.hesap_id, Islem.kullanici_id]",
        cascade="all, delete-orphan",
        passive_deletes=True,
        overlaps="islemler,kullanici",
    )


class Kategori(TabanModel):
    """Varsayılan (kullanici_id=None) veya kullanıcıya özel gelir/gider kategorisi."""

    __tablename__ = "kategoriler"
    __table_args__ = (
        CheckConstraint("tur IN ('gelir', 'gider')", name="ck_kategoriler_tur"),
        Index("ix_kategoriler_kullanici_id", "kullanici_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    # NULL değer yöneticinin yönettiği ortak sistem varsayılan kategorilerini gösterir.
    kullanici_id: Mapped[int | None] = mapped_column(
        ForeignKey("kullanicilar.id", ondelete="CASCADE"),
        nullable=True,
    )
    ad: Mapped[str] = mapped_column(String(120), nullable=False)
    tur: Mapped[str] = mapped_column(String(20), nullable=False)

    kullanici: Mapped["Kullanici | None"] = relationship(back_populates="kategoriler")
    # passive_deletes="all": SQLAlchemy'nin silme sırasında kategori_id'yi NULL yapmaya
    # çalışmasını engeller; böylece veritabanındaki ON DELETE RESTRICT kuralı devrede kalır.
    islemler: Mapped[list["Islem"]] = relationship(
        back_populates="kategori",
        passive_deletes="all",
    )
    butceler: Mapped[list["Butce"]] = relationship(
        back_populates="kategori",
        passive_deletes="all",
    )


class Islem(TabanModel):
    """Hesaba bağlı gelir veya gider hareketi."""

    __tablename__ = "islemler"
    __table_args__ = (
        # Bileşik yabancı anahtar: işlemin sahibi (kullanici_id) ile hesabın sahibi
        # veritabanı düzeyinde zorunlu olarak aynı olur; hesap silinince işlemleri de silinir.
        ForeignKeyConstraint(
            ["hesap_id", "kullanici_id"],
            ["hesaplar.id", "hesaplar.kullanici_id"],
            ondelete="CASCADE",
            name="fk_islemler_hesap_kullanici",
        ),
        # İşlem tutarı daima pozitif kuruş olmalıdır; yönü (gelir/gider) kategoriden gelir.
        CheckConstraint("tutar_kurus > 0", name="ck_islemler_tutar_kurus_pozitif"),
        # İşlem listesi ve aylık rapor sorgularını (kullanıcı + tarih aralığı) hızlandırır.
        Index("ix_islemler_kullanici_tarih_id", "kullanici_id", "tarih", "id"),
        # Hesap hareketleri ve bakiye sorgularını hızlandırır.
        Index("ix_islemler_hesap_tarih_id", "hesap_id", "tarih", "id"),
        Index("ix_islemler_kategori_id", "kategori_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    kullanici_id: Mapped[int] = mapped_column(
        ForeignKey("kullanicilar.id", ondelete="CASCADE"),
        nullable=False,
    )
    hesap_id: Mapped[int] = mapped_column(Integer, nullable=False)
    kategori_id: Mapped[int] = mapped_column(
        ForeignKey("kategoriler.id", ondelete="RESTRICT"),
        nullable=False,
    )
    tutar_kurus: Mapped[int] = mapped_column(Integer, nullable=False)
    # SQLite'da ISO YYYY-MM-DD olarak tutulur; takvim doğruluğunu da korur.
    tarih: Mapped[date] = mapped_column(Date, nullable=False)
    aciklama: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
        default="",
        server_default="",
    )

    kullanici: Mapped["Kullanici"] = relationship(
        back_populates="islemler",
        foreign_keys=[kullanici_id],
        overlaps="hesap,islemler",
    )
    hesap: Mapped["Hesap"] = relationship(
        back_populates="islemler",
        foreign_keys=[hesap_id, kullanici_id],
        overlaps="islemler,kullanici",
    )
    kategori: Mapped["Kategori"] = relationship(back_populates="islemler")


class Butce(TabanModel):
    """Kullanıcının bir kategori ve takvim ayı (YYYY-AA) için bütçe sınırı."""

    __tablename__ = "butceler"
    __table_args__ = (
        # Aynı kullanıcı, aynı kategori ve aynı ay için çift bütçeyi eşzamanlı isteklerde
        # dahi engeller (E3 ek puan koşulu ve 409 çatışma garantisi).
        UniqueConstraint(
            "kullanici_id",
            "kategori_id",
            "ay",
            name="uq_butceler_kullanici_kategori_ay",
        ),
        CheckConstraint("sinir_kurus > 0", name="ck_butceler_sinir_kurus_pozitif"),
        # Ay değerinin 7 karakterli YYYY-AA biçiminde (yıl 4 rakam, ay 01–12) olmasını zorlar.
        CheckConstraint(
            "length(ay) = 7 AND substr(ay, 5, 1) = '-' "
            "AND substr(ay, 1, 4) GLOB '[0-9][0-9][0-9][0-9]' "
            "AND substr(ay, 6, 2) IN ('01','02','03','04','05','06','07','08','09','10','11','12')",
            name="ck_butceler_ay_bicimi",
        ),
        Index("ix_butceler_kullanici_ay", "kullanici_id", "ay"),
        Index("ix_butceler_kategori_id", "kategori_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    kullanici_id: Mapped[int] = mapped_column(
        ForeignKey("kullanicilar.id", ondelete="CASCADE"),
        nullable=False,
    )
    kategori_id: Mapped[int] = mapped_column(
        ForeignKey("kategoriler.id", ondelete="RESTRICT"),
        nullable=False,
    )
    ay: Mapped[str] = mapped_column(String(7), nullable=False)
    sinir_kurus: Mapped[int] = mapped_column(Integer, nullable=False)

    kullanici: Mapped["Kullanici"] = relationship(back_populates="butceler")
    kategori: Mapped["Kategori"] = relationship(back_populates="butceler")
