"""Budgie'nin veritabanı tablolarını tanımlayan SQLAlchemy 2 ORM modelleri."""

from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .veritabani import TabanModel


def _ay_bicim_kosulu(sutun: str) -> str:
    """SQLite üzerinde sütunun YYYY-AA biçiminde olmasını zorlayan CHECK ifadesi üretir."""
    return (
        f"length({sutun}) = 7 AND substr({sutun}, 5, 1) = '-' "
        f"AND substr({sutun}, 1, 4) GLOB '[0-9][0-9][0-9][0-9]' "
        f"AND substr({sutun}, 6, 2) IN ('01','02','03','04','05','06','07','08','09','10','11','12')"
    )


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
    ice_aktarmalar: Mapped[list["IceAktarma"]] = relationship(
        back_populates="kullanici",
        foreign_keys="[IceAktarma.kullanici_id]",
        cascade="all, delete-orphan",
        passive_deletes=True,
        overlaps="hesap,ice_aktarmalar",
    )
    # Islem.kullanici_id hem Kullanici'ya hem de (hesap_id, kullanici_id) ve
    # (ice_aktarma_id, hesap_id, kullanici_id) bileşik FK'lerine katıldığı için overlaps belirtilir.
    islemler: Mapped[list["Islem"]] = relationship(
        back_populates="kullanici",
        foreign_keys="[Islem.kullanici_id]",
        cascade="all, delete-orphan",
        passive_deletes=True,
        overlaps="hesap,ice_aktarma,islemler",
    )
    butceler: Mapped[list["Butce"]] = relationship(
        back_populates="kullanici",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    tekrarlayan_islemler: Mapped[list["TekrarlayanIslem"]] = relationship(
        back_populates="kullanici",
        foreign_keys="[TekrarlayanIslem.kullanici_id]",
        cascade="all, delete-orphan",
        passive_deletes=True,
        overlaps="hesap,tekrarlayan_islemler",
    )
    asistan_oturumlari: Mapped[list["AsistanOturumu"]] = relationship(
        back_populates="kullanici",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    asistan_mesajlari: Mapped[list["AsistanMesaji"]] = relationship(
        back_populates="kullanici",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    mcp_anahtarlari: Mapped[list["McpAnahtari"]] = relationship(
        back_populates="kullanici",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class Hesap(TabanModel):
    """Kullanıcıya ait nakit, banka veya kredi hesabı."""

    __tablename__ = "hesaplar"
    __table_args__ = (
        # islemler ve ice_aktarmalar tablolarındaki bileşik (hesap_id, kullanici_id) FK'lerinin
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
    ice_aktarmalar: Mapped[list["IceAktarma"]] = relationship(
        back_populates="hesap",
        foreign_keys="[IceAktarma.hesap_id, IceAktarma.kullanici_id]",
        cascade="all, delete-orphan",
        passive_deletes=True,
        overlaps="ice_aktarmalar,kullanici",
    )
    # Bileşik sahiplik FK'si üzerinden bağlı işlemler; hesap silinince işlemleri de silinir.
    islemler: Mapped[list["Islem"]] = relationship(
        back_populates="hesap",
        foreign_keys="[Islem.hesap_id, Islem.kullanici_id]",
        cascade="all, delete-orphan",
        passive_deletes=True,
        overlaps="ice_aktarma,islemler,kullanici",
    )
    tekrarlayan_islemler: Mapped[list["TekrarlayanIslem"]] = relationship(
        back_populates="hesap",
        foreign_keys="[TekrarlayanIslem.hesap_id, TekrarlayanIslem.kullanici_id]",
        cascade="all, delete-orphan",
        passive_deletes=True,
        overlaps="kullanici,tekrarlayan_islemler",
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
    tekrarlayan_islemler: Mapped[list["TekrarlayanIslem"]] = relationship(
        back_populates="kategori",
        passive_deletes="all",
    )


class IceAktarma(TabanModel):
    """Banka hesabı profiline yüklenen CSV veya Excel hesap dökümü kaydı."""

    __tablename__ = "ice_aktarmalar"
    __table_args__ = (
        # islemler tablosundaki (ice_aktarma_id, hesap_id, kullanici_id) bileşik FK'sinin
        # hedef gösterebilmesi için üçlü anahtar benzersiz tanımlanır.
        UniqueConstraint(
            "id",
            "hesap_id",
            "kullanici_id",
            name="uq_ice_aktarmalar_id_hesap_kullanici",
        ),
        ForeignKeyConstraint(
            ["hesap_id", "kullanici_id"],
            ["hesaplar.id", "hesaplar.kullanici_id"],
            ondelete="CASCADE",
            name="fk_ice_aktarmalar_hesap_kullanici",
        ),
        CheckConstraint("bicim IN ('csv', 'xlsx')", name="ck_ice_aktarmalar_bicim"),
        CheckConstraint(
            "durum IN ('tamamlandi', 'hatali')",
            name="ck_ice_aktarmalar_durum",
        ),
        Index("ix_ice_aktarmalar_hesap_sha256", "hesap_id", "dosya_sha256"),
        Index("ix_ice_aktarmalar_kullanici_id", "kullanici_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    hesap_id: Mapped[int] = mapped_column(Integer, nullable=False)
    kullanici_id: Mapped[int] = mapped_column(
        ForeignKey("kullanicilar.id", ondelete="CASCADE"),
        nullable=False,
    )
    dosya_adi: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        default="",
        server_default="",
    )
    dosya_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    bicim: Mapped[str] = mapped_column(String(20), nullable=False)
    durum: Mapped[str] = mapped_column(String(20), nullable=False)
    olusturulma_zamani: Mapped[datetime] = mapped_column(DateTime, nullable=False)

    kullanici: Mapped["Kullanici"] = relationship(
        back_populates="ice_aktarmalar",
        foreign_keys=[kullanici_id],
        overlaps="hesap,ice_aktarmalar",
    )
    hesap: Mapped["Hesap"] = relationship(
        back_populates="ice_aktarmalar",
        foreign_keys=[hesap_id, kullanici_id],
        overlaps="ice_aktarmalar,kullanici",
    )
    # passive_deletes="all": bağlı işlemi olan aktarımın tek başına silinmesini
    # veritabanındaki ON DELETE RESTRICT kuralına bırakır.
    islemler: Mapped[list["Islem"]] = relationship(
        back_populates="ice_aktarma",
        foreign_keys="[Islem.ice_aktarma_id, Islem.hesap_id, Islem.kullanici_id]",
        passive_deletes="all",
        overlaps="hesap,islemler,kullanici",
    )


class Islem(TabanModel):
    """Hesaba bağlı elle girilmiş veya dökümden aktarılmış gelir/gider hareketi."""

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
        # Aktarılan işlemin aynı hesap ve aynı kullanıcıya ait aktarıma bağlanmasını zorlar;
        # bağlı işlemi olan bir aktarımın tek başına silinmesini ON DELETE RESTRICT engeller.
        ForeignKeyConstraint(
            ["ice_aktarma_id", "hesap_id", "kullanici_id"],
            ["ice_aktarmalar.id", "ice_aktarmalar.hesap_id", "ice_aktarmalar.kullanici_id"],
            ondelete="RESTRICT",
            name="fk_islemler_ice_aktarma_hesap_kullanici",
        ),
        # İşlem tutarı daima pozitif kuruş olmalıdır; yönü (gelir/gider) kategoriden gelir.
        CheckConstraint("tutar_kurus > 0", name="ck_islemler_tutar_kurus_pozitif"),
        # Aynı tekrarlayan kuralın aynı takvim ayı için paralel isteklerde ikinci kez
        # üretilmesini veritabanı düzeyinde engeller (SQLite NULL değerleri çakıştırmaz).
        UniqueConstraint(
            "tekrarlayan_islem_id",
            "tekrarlayan_ay",
            name="uq_islemler_tekrarlayan_ay",
        ),
        CheckConstraint(
            f"tekrarlayan_ay IS NULL OR ({_ay_bicim_kosulu('tekrarlayan_ay')})",
            name="ck_islemler_tekrarlayan_ay_bicimi",
        ),
        # Otomatik üretilen tekrarlayan işlemin kendisi "eslendi" işaretlenemez.
        CheckConstraint(
            "NOT (tekrarlayan_islem_id IS NOT NULL AND eslendi = 1)",
            name="ck_islemler_otomatik_eslenemez",
        ),
        # İşlem listesi ve aylık rapor sorgularını (kullanıcı + tarih aralığı) hızlandırır.
        Index("ix_islemler_kullanici_tarih_id", "kullanici_id", "tarih", "id"),
        Index("ix_islemler_kullanici_eslendi_tarih", "kullanici_id", "eslendi", "tarih"),
        # Hesap hareketleri ve bakiye sorgularını hızlandırır.
        Index("ix_islemler_hesap_tarih_id", "hesap_id", "tarih", "id"),
        Index("ix_islemler_kategori_id", "kategori_id"),
        Index("ix_islemler_hesap_parmak_izi", "hesap_id", "satir_parmak_izi"),
        Index("ix_islemler_ice_aktarma_id", "ice_aktarma_id"),
        Index("ix_islemler_eslesen_tekrarlayan_id", "eslesen_tekrarlayan_id"),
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
    ice_aktarma_id: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
        default=None,
    )
    tekrarlayan_islem_id: Mapped[int | None] = mapped_column(
        ForeignKey("tekrarlayan_islemler.id", ondelete="SET NULL"),
        nullable=True,
        default=None,
    )
    tekrarlayan_ay: Mapped[str | None] = mapped_column(
        String(7),
        nullable=True,
        default=None,
    )
    eslendi: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default="0",
    )
    eslesen_tekrarlayan_id: Mapped[int | None] = mapped_column(
        ForeignKey("tekrarlayan_islemler.id", ondelete="SET NULL"),
        nullable=True,
        default=None,
    )
    satir_parmak_izi: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
        default=None,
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
        overlaps="hesap,ice_aktarma,islemler",
    )
    hesap: Mapped["Hesap"] = relationship(
        back_populates="islemler",
        foreign_keys=[hesap_id, kullanici_id],
        overlaps="ice_aktarma,islemler,kullanici",
    )
    ice_aktarma: Mapped["IceAktarma | None"] = relationship(
        back_populates="islemler",
        foreign_keys=[ice_aktarma_id, hesap_id, kullanici_id],
        overlaps="hesap,islemler,kullanici",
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
        CheckConstraint(_ay_bicim_kosulu("ay"), name="ck_butceler_ay_bicimi"),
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


class TekrarlayanIslem(TabanModel):
    """Kira, abonelik gibi aylık olarak kendiliğinden üretilen tekrarlayan işlem kuralı."""

    __tablename__ = "tekrarlayan_islemler"
    __table_args__ = (
        ForeignKeyConstraint(
            ["hesap_id", "kullanici_id"],
            ["hesaplar.id", "hesaplar.kullanici_id"],
            ondelete="CASCADE",
            name="fk_tekrarlayan_hesap_kullanici",
        ),
        CheckConstraint("tutar_kurus > 0", name="ck_tekrarlayan_tutar_pozitif"),
        CheckConstraint("gun >= 1 AND gun <= 31", name="ck_tekrarlayan_gun_araligi"),
        CheckConstraint(
            _ay_bicim_kosulu("baslangic_ayi"),
            name="ck_tekrarlayan_baslangic_ayi_bicimi",
        ),
        CheckConstraint(
            f"bitis_ayi IS NULL OR ({_ay_bicim_kosulu('bitis_ayi')})",
            name="ck_tekrarlayan_bitis_ayi_bicimi",
        ),
        CheckConstraint(
            f"son_uretilen_ay IS NULL OR ({_ay_bicim_kosulu('son_uretilen_ay')})",
            name="ck_tekrarlayan_son_uretilen_ay_bicimi",
        ),
        CheckConstraint(
            "bitis_ayi IS NULL OR bitis_ayi >= baslangic_ayi",
            name="ck_tekrarlayan_ay_sirasi",
        ),
        Index("ix_tekrarlayan_kullanici_etkin", "kullanici_id", "etkin"),
        Index("ix_tekrarlayan_hesap_id", "hesap_id"),
        Index("ix_tekrarlayan_kategori_id", "kategori_id"),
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
    aciklama: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
        default="",
        server_default="",
    )
    gun: Mapped[int] = mapped_column(Integer, nullable=False)
    baslangic_ayi: Mapped[str] = mapped_column(String(7), nullable=False)
    bitis_ayi: Mapped[str | None] = mapped_column(String(7), nullable=True, default=None)
    son_uretilen_ay: Mapped[str | None] = mapped_column(String(7), nullable=True, default=None)
    etkin: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default="1",
    )

    kullanici: Mapped["Kullanici"] = relationship(
        back_populates="tekrarlayan_islemler",
        foreign_keys=[kullanici_id],
        overlaps="hesap,tekrarlayan_islemler",
    )
    hesap: Mapped["Hesap"] = relationship(
        back_populates="tekrarlayan_islemler",
        foreign_keys=[hesap_id, kullanici_id],
        overlaps="kullanici,tekrarlayan_islemler",
    )
    kategori: Mapped["Kategori"] = relationship(back_populates="tekrarlayan_islemler")


class AsistanOturumu(TabanModel):
    """Kullanıcıya ait yapay zekâ asistan sohbet oturumu (LangGraph thread_id)."""

    __tablename__ = "asistan_oturumlari"
    __table_args__ = (
        Index(
            "ix_asistan_oturumlari_kullanici_guncellenme",
            "kullanici_id",
            "guncellenme_zamani",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    kullanici_id: Mapped[int] = mapped_column(
        ForeignKey("kullanicilar.id", ondelete="CASCADE"),
        nullable=False,
    )
    baslik: Mapped[str] = mapped_column(
        String(160),
        nullable=False,
        default="Yeni Sohbet",
        server_default="Yeni Sohbet",
    )
    olusturulma_zamani: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    guncellenme_zamani: Mapped[datetime] = mapped_column(DateTime, nullable=False)

    kullanici: Mapped["Kullanici"] = relationship(back_populates="asistan_oturumlari")
    mesajlar: Mapped[list["AsistanMesaji"]] = relationship(
        back_populates="oturum",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class AsistanMesaji(TabanModel):
    """Asistan oturumundaki kullanıcı veya asistan mesajı ve opsiyonel HITL taslağı."""

    __tablename__ = "asistan_mesajlari"
    __table_args__ = (
        CheckConstraint("rol IN ('kullanici', 'asistan')", name="ck_asistan_mesajlari_rol"),
        CheckConstraint(
            "eylem_durumu IN ('yok', 'onay_bekliyor', 'onaylandi', 'reddedildi', 'hata')",
            name="ck_asistan_mesajlari_eylem_durumu",
        ),
        Index("ix_asistan_mesajlari_oturum_id", "oturum_id", "id"),
        Index("ix_asistan_mesajlari_kullanici_id", "kullanici_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    oturum_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("asistan_oturumlari.id", ondelete="CASCADE"),
        nullable=False,
    )
    kullanici_id: Mapped[int] = mapped_column(
        ForeignKey("kullanicilar.id", ondelete="CASCADE"),
        nullable=False,
    )
    rol: Mapped[str] = mapped_column(String(20), nullable=False)
    icerik: Mapped[str] = mapped_column(Text, nullable=False)
    iz_ozeti_json: Mapped[str | None] = mapped_column(Text, nullable=True, default=None)
    eylem_taslagi_json: Mapped[str | None] = mapped_column(Text, nullable=True, default=None)
    eylem_durumu: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="yok",
        server_default="yok",
    )
    olusturulma_zamani: Mapped[datetime] = mapped_column(DateTime, nullable=False)

    oturum: Mapped["AsistanOturumu"] = relationship(back_populates="mesajlar")
    kullanici: Mapped["Kullanici"] = relationship(back_populates="asistan_mesajlari")


class McpAnahtari(TabanModel):
    """Salt-okunur MCP erişimi için kullanıcıya ait kişisel erişim anahtarı (PAT)."""

    __tablename__ = "mcp_anahtarlari"
    __table_args__ = (
        UniqueConstraint("anahtar_ozeti", name="uq_mcp_anahtarlari_anahtar_ozeti"),
        Index("ix_mcp_anahtarlari_kullanici_id", "kullanici_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    kullanici_id: Mapped[int] = mapped_column(
        ForeignKey("kullanicilar.id", ondelete="CASCADE"),
        nullable=False,
    )
    ad: Mapped[str] = mapped_column(String(80), nullable=False)
    # Ham belirteç saklanmaz; yalnız kullanıcıya ayırt edici olarak ilk 14 karakter tutulur.
    anahtar_oneki: Mapped[str] = mapped_column(String(20), nullable=False)
    # Küçük harf SHA-256 hex özeti.
    anahtar_ozeti: Mapped[str] = mapped_column(String(64), nullable=False)
    olusturulma_zamani: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    son_kullanilma_zamani: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
        default=None,
    )
    son_gecerlilik_zamani: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
        default=None,
    )

    kullanici: Mapped["Kullanici"] = relationship(back_populates="mcp_anahtarlari")
