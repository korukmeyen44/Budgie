from datetime import date, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.main import app
from app.modeller import Butce, Hesap, IceAktarma, Islem, Kategori, Kullanici
from app.veritabani import motor_olustur, veritabanini_olustur


@pytest.fixture()
def test_motoru(tmp_path: Path):
    # Her test için geçici ve izole bir SQLite dosyası kurar;
    # sunucu/budgie.db içindeki gerçek verilere dokunmaz.
    vt_yolu = tmp_path / "test.db"
    motor = motor_olustur(f"sqlite:///{vt_yolu.as_posix()}")
    veritabanini_olustur(motor)
    try:
        yield motor
    finally:
        motor.dispose()


@pytest.fixture()
def oturum(test_motoru) -> Session:
    with Session(test_motoru) as db:
        yield db


def _kullanici_ekle(
    oturum: Session,
    kullanici_adi: str = "ali",
    rol: str = "kullanici",
) -> Kullanici:
    # Kalıcı commit yapmadan birincil anahtar (id) üretmek için flush() kullanılır.
    kullanici = Kullanici(
        kullanici_adi=kullanici_adi,
        sifre_ozeti="$2b$12$ornek.ozet.degeri",
        rol=rol,
    )
    oturum.add(kullanici)
    oturum.flush()
    return kullanici


def test_tablolar_indeksler_ve_foreign_keys_etkin(test_motoru, oturum: Session) -> None:
    """5 çekirdek tablonun, planlanan indekslerin ve PRAGMA foreign_keys'in varlığını sınar."""
    denetci = inspect(test_motoru)
    tablolar = set(denetci.get_table_names())
    assert tablolar == {
        "kullanicilar",
        "hesaplar",
        "kategoriler",
        "ice_aktarmalar",
        "islemler",
        "butceler",
        "tekrarlayan_islemler",
        "asistan_oturumlari",
        "asistan_mesajlari",
        "mcp_anahtarlari",
    }

    aktarma_indeksleri = {idx["name"] for idx in denetci.get_indexes("ice_aktarmalar")}
    assert {
        "ix_ice_aktarmalar_hesap_sha256",
        "ix_ice_aktarmalar_kullanici_id",
    }.issubset(aktarma_indeksleri)

    islem_indeksleri = {idx["name"] for idx in denetci.get_indexes("islemler")}
    assert {
        "ix_islemler_kullanici_tarih_id",
        "ix_islemler_hesap_tarih_id",
        "ix_islemler_kategori_id",
        "ix_islemler_hesap_parmak_izi",
        "ix_islemler_ice_aktarma_id",
    }.issubset(islem_indeksleri)

    butce_indeksleri = {idx["name"] for idx in denetci.get_indexes("butceler")}
    assert {"ix_butceler_kullanici_ay", "ix_butceler_kategori_id"}.issubset(butce_indeksleri)

    hesap_indeksleri = {idx["name"] for idx in denetci.get_indexes("hesaplar")}
    assert "ix_hesaplar_kullanici_id" in hesap_indeksleri

    kategori_indeksleri = {idx["name"] for idx in denetci.get_indexes("kategoriler")}
    assert "ix_kategoriler_kullanici_id" in kategori_indeksleri

    tekrarlayan_indeksleri = {idx["name"] for idx in denetci.get_indexes("tekrarlayan_islemler")}
    assert {
        "ix_tekrarlayan_kullanici_etkin",
        "ix_tekrarlayan_hesap_id",
        "ix_tekrarlayan_kategori_id",
    }.issubset(tekrarlayan_indeksleri)

    asistan_oturum_indeksleri = {idx["name"] for idx in denetci.get_indexes("asistan_oturumlari")}
    assert "ix_asistan_oturumlari_kullanici_guncellenme" in asistan_oturum_indeksleri

    asistan_mesaj_indeksleri = {idx["name"] for idx in denetci.get_indexes("asistan_mesajlari")}
    assert {
        "ix_asistan_mesajlari_oturum_id",
        "ix_asistan_mesajlari_kullanici_id",
    }.issubset(asistan_mesaj_indeksleri)

    mcp_anahtar_indeksleri = {idx["name"] for idx in denetci.get_indexes("mcp_anahtarlari")}
    assert "ix_mcp_anahtarlari_kullanici_id" in mcp_anahtar_indeksleri
    mcp_anahtar_tekillikleri = {
        uc["name"] for uc in denetci.get_unique_constraints("mcp_anahtarlari")
    }
    assert "uq_mcp_anahtarlari_anahtar_ozeti" in mcp_anahtar_tekillikleri

    # SQLite bağlantısında yabancı anahtar denetiminin açık (1) olduğunu doğrular.
    fk_durumu = oturum.execute(text("PRAGMA foreign_keys")).scalar_one()
    assert fk_durumu == 1


def test_kullanici_tekil_ad_ve_rol_kisiti(oturum: Session) -> None:
    """Aynı kullanıcı adının ve geçersiz rolün veritabanınca reddedildiğini sınar."""
    _kullanici_ekle(oturum, "ayse", "kullanici")
    _kullanici_ekle(oturum, "yonetici_1", "yonetici")
    oturum.commit()

    oturum.add(Kullanici(kullanici_adi="ayse", sifre_ozeti="x", rol="kullanici"))
    with pytest.raises(IntegrityError):
        oturum.commit()
    oturum.rollback()

    oturum.add(Kullanici(kullanici_adi="veli", sifre_ozeti="x", rol="misafir"))
    with pytest.raises(IntegrityError):
        oturum.commit()
    oturum.rollback()


def test_hesap_turleri_acilis_bakiyesi_ve_gecersiz_tur(oturum: Session) -> None:
    """Geçerli hesap türlerini, sıfır/negatif açılış bakiyesini ve geçersiz türü sınar."""
    kullanici = _kullanici_ekle(oturum)
    oturum.add_all(
        [
            Hesap(kullanici_id=kullanici.id, ad="Cüzdan", tur="nakit", acilis_kurus=0),
            Hesap(kullanici_id=kullanici.id, ad="Maaş", tur="banka", acilis_kurus=100_000),
            Hesap(kullanici_id=kullanici.id, ad="Kart", tur="kredi", acilis_kurus=-25_000),
        ]
    )
    oturum.commit()

    oturum.add(
        Hesap(kullanici_id=kullanici.id, ad="Yatırım", tur="borsa", acilis_kurus=0)
    )
    with pytest.raises(IntegrityError):
        oturum.commit()
    oturum.rollback()


def test_kategori_varsayilan_ozel_ve_gecersiz_tur(oturum: Session) -> None:
    """Varsayılan (kullanici_id=None) ve özel kategoriler ile tür kısıtını sınar."""
    kullanici = _kullanici_ekle(oturum)
    varsayilan = Kategori(kullanici_id=None, ad="Market", tur="gider")
    ozel = Kategori(kullanici_id=kullanici.id, ad="Ek İş", tur="gelir")
    oturum.add_all([varsayilan, ozel])
    oturum.commit()

    assert varsayilan.kullanici_id is None
    assert ozel.kullanici_id == kullanici.id

    oturum.add(Kategori(kullanici_id=None, ad="Bilinmeyen", tur="transfer"))
    with pytest.raises(IntegrityError):
        oturum.commit()
    oturum.rollback()


def test_islem_kisitlari_ve_bilesik_sahiplik_yabanci_anahtari(oturum: Session) -> None:
    """Pozitif tutar şartını ve bileşik (hesap_id, kullanici_id) sahiplik korumasını sınar."""
    kullanici_a = _kullanici_ekle(oturum, "kullanici_a")
    kullanici_b = _kullanici_ekle(oturum, "kullanici_b")
    hesap_a = Hesap(kullanici_id=kullanici_a.id, ad="A Hesap", tur="banka", acilis_kurus=100_000)
    hesap_b = Hesap(kullanici_id=kullanici_b.id, ad="B Hesap", tur="banka", acilis_kurus=50_000)
    kategori = Kategori(kullanici_id=None, ad="Market", tur="gider")
    oturum.add_all([hesap_a, hesap_b, kategori])
    oturum.flush()

    gecerli = Islem(
        kullanici_id=kullanici_a.id,
        hesap_id=hesap_a.id,
        kategori_id=kategori.id,
        tutar_kurus=1_250,
        tarih=date(2026, 11, 23),
    )
    oturum.add(gecerli)
    oturum.commit()
    assert gecerli.aciklama == ""

    for gecersiz_tutar in (0, -500):
        oturum.add(
            Islem(
                kullanici_id=kullanici_a.id,
                hesap_id=hesap_a.id,
                kategori_id=kategori.id,
                tutar_kurus=gecersiz_tutar,
                tarih=date(2026, 11, 23),
            )
        )
        with pytest.raises(IntegrityError):
            oturum.commit()
        oturum.rollback()

    # A kullanıcısı B'nin hesabına kendi kullanici_id'siyle işlem bağlayamamalı
    oturum.add(
        Islem(
            kullanici_id=kullanici_a.id,
            hesap_id=hesap_b.id,
            kategori_id=kategori.id,
            tutar_kurus=1_000,
            tarih=date(2026, 11, 24),
        )
    )
    with pytest.raises(IntegrityError):
        oturum.commit()
    oturum.rollback()


def test_butce_tekillik_sinir_ve_ay_bicimi_kisitlari(oturum: Session) -> None:
    """Bütçede (kullanici, kategori, ay) tekilliğini, pozitif sınırı ve YYYY-AA biçimini sınar."""
    kullanici_a = _kullanici_ekle(oturum, "butce_a")
    kullanici_b = _kullanici_ekle(oturum, "butce_b")
    kategori = Kategori(kullanici_id=None, ad="Market", tur="gider")
    oturum.add(kategori)
    oturum.flush()

    oturum.add(
        Butce(
            kullanici_id=kullanici_a.id,
            kategori_id=kategori.id,
            ay="2026-11",
            sinir_kurus=100_000,
        )
    )
    oturum.commit()

    # Aynı kullanıcı + kategori + ay -> IntegrityError
    oturum.add(
        Butce(
            kullanici_id=kullanici_a.id,
            kategori_id=kategori.id,
            ay="2026-11",
            sinir_kurus=200_000,
        )
    )
    with pytest.raises(IntegrityError):
        oturum.commit()
    oturum.rollback()

    # Farklı kullanıcı aynı varsayılan kategori + aynı ay -> izin verilir
    oturum.add(
        Butce(
            kullanici_id=kullanici_b.id,
            kategori_id=kategori.id,
            ay="2026-11",
            sinir_kurus=150_000,
        )
    )
    oturum.commit()

    for gecersiz_sinir in (0, -100):
        oturum.add(
            Butce(
                kullanici_id=kullanici_a.id,
                kategori_id=kategori.id,
                ay="2026-12",
                sinir_kurus=gecersiz_sinir,
            )
        )
        with pytest.raises(IntegrityError):
            oturum.commit()
        oturum.rollback()

    for gecersiz_ay in ("2026-14", "2026-1", "2026/11"):
        oturum.add(
            Butce(
                kullanici_id=kullanici_a.id,
                kategori_id=kategori.id,
                ay=gecersiz_ay,
                sinir_kurus=50_000,
            )
        )
        with pytest.raises(IntegrityError):
            oturum.commit()
        oturum.rollback()


def test_silme_davranislari_cascade_ve_restrict(oturum: Session) -> None:
    """Hesap silmede CASCADE, kullanılan kategoriyi silmede RESTRICT davranışını sınar."""
    kullanici = _kullanici_ekle(oturum, "silme_testi")
    hesap = Hesap(kullanici_id=kullanici.id, ad="Banka", tur="banka", acilis_kurus=0)
    kat_islem = Kategori(kullanici_id=None, ad="Ulaşım", tur="gider")
    kat_butce = Kategori(kullanici_id=None, ad="Kira", tur="gider")
    oturum.add_all([hesap, kat_islem, kat_butce])
    oturum.flush()

    islem = Islem(
        kullanici_id=kullanici.id,
        hesap_id=hesap.id,
        kategori_id=kat_islem.id,
        tutar_kurus=5_000,
        tarih=date(2026, 11, 10),
        aciklama="Otobüs",
    )
    butce = Butce(
        kullanici_id=kullanici.id,
        kategori_id=kat_butce.id,
        ay="2026-11",
        sinir_kurus=300_000,
    )
    oturum.add_all([islem, butce])
    oturum.commit()

    # commit() nesne özelliklerini sona erdirdiği ve CASCADE silme sonrası islem.id'ye
    # erişmek ObjectDeletedError üreteceği için kimlikler silme öncesinde saklanır.
    islem_id = islem.id
    kat_islem_id = kat_islem.id
    kat_butce_id = kat_butce.id
    hesap_id = hesap.id

    # İşlem tarafından kullanılan kategori silinemez (ORM delete -> commit aşamasında RESTRICT)
    oturum.delete(kat_islem)
    with pytest.raises(IntegrityError):
        oturum.commit()
    oturum.rollback()

    # Bütçe tarafından kullanılan kategori silinemez (SQL delete -> execute aşamasında RESTRICT)
    with pytest.raises(IntegrityError):
        oturum.execute(delete(Kategori).where(Kategori.id == kat_butce_id))
        oturum.commit()
    oturum.rollback()

    # Hesap silinince bağlı işlemler de silinir (CASCADE)
    hesap_kaydi = oturum.get(Hesap, hesap_id)
    assert hesap_kaydi is not None
    oturum.delete(hesap_kaydi)
    oturum.commit()

    assert oturum.get(Islem, islem_id) is None

    # Bağlı işlemi kalmayan kategori artık silinebilir
    kat_islem_kaydi = oturum.get(Kategori, kat_islem_id)
    assert kat_islem_kaydi is not None
    oturum.delete(kat_islem_kaydi)
    oturum.commit()


def test_ice_aktarma_bilesik_fk_ve_restrict(oturum: Session) -> None:
    """Aktarımın hesap sahipliğini, RESTRICT silme korumasını ve hesap silmede CASCADE'i sınar."""
    kullanici_a = _kullanici_ekle(oturum, "aktarma_a")
    kullanici_b = _kullanici_ekle(oturum, "aktarma_b")
    hesap_a = Hesap(kullanici_id=kullanici_a.id, ad="A Banka", tur="banka", acilis_kurus=0)
    hesap_b = Hesap(kullanici_id=kullanici_b.id, ad="B Banka", tur="banka", acilis_kurus=0)
    kategori = Kategori(kullanici_id=None, ad="Market", tur="gider")
    oturum.add_all([hesap_a, hesap_b, kategori])
    oturum.flush()

    aktarma_a = IceAktarma(
        hesap_id=hesap_a.id,
        kullanici_id=kullanici_a.id,
        dosya_adi="ornek.xlsx",
        dosya_sha256="a" * 64,
        bicim="xlsx",
        durum="tamamlandi",
        olusturulma_zamani=datetime(2026, 11, 1, 12, 0),
    )
    aktarma_b = IceAktarma(
        hesap_id=hesap_b.id,
        kullanici_id=kullanici_b.id,
        dosya_adi="b.csv",
        dosya_sha256="b" * 64,
        bicim="csv",
        durum="tamamlandi",
        olusturulma_zamani=datetime(2026, 11, 1, 12, 0),
    )
    oturum.add_all([aktarma_a, aktarma_b])
    oturum.commit()

    kullanici_a_id = kullanici_a.id
    hesap_a_id = hesap_a.id
    kategori_id = kategori.id
    aktarma_a_id = aktarma_a.id
    aktarma_b_id = aktarma_b.id

    # İşlem B'nin aktarımına A'nın hesabıyla bağlanamaz -> IntegrityError
    oturum.add(
        Islem(
            kullanici_id=kullanici_a_id,
            hesap_id=hesap_a_id,
            kategori_id=kategori_id,
            ice_aktarma_id=aktarma_b_id,
            satir_parmak_izi="p" * 64,
            tutar_kurus=1_000,
            tarih=date(2026, 11, 2),
            aciklama="Çapraz deneme",
        )
    )
    with pytest.raises(IntegrityError):
        oturum.commit()
    oturum.rollback()

    # Aynı kullanıcı ve hesaba bağlı aktarım işlemi başarıyla kaydedilir
    islem = Islem(
        kullanici_id=kullanici_a_id,
        hesap_id=hesap_a_id,
        kategori_id=kategori_id,
        ice_aktarma_id=aktarma_a_id,
        satir_parmak_izi="c" * 64,
        tutar_kurus=1_500,
        tarih=date(2026, 11, 3),
        aciklama="Dökümden gelen",
    )
    oturum.add(islem)
    oturum.commit()

    islem_id = islem.id
    aktarma_id = aktarma_a_id

    # Bağlı işlemi varken aktarım tek başına silinemez (RESTRICT)
    with pytest.raises(IntegrityError):
        oturum.execute(delete(IceAktarma).where(IceAktarma.id == aktarma_id))
        oturum.commit()
    oturum.rollback()

    # Bağlı işlem silindikten sonra aktarım silinebilir
    oturum.execute(delete(Islem).where(Islem.id == islem_id))
    oturum.execute(delete(IceAktarma).where(IceAktarma.id == aktarma_id))
    oturum.commit()
    assert oturum.get(IceAktarma, aktarma_id) is None


def test_saglik_uc_noktasi() -> None:
    """FastAPI lifespan başlangıcının ve GET /saglik uç noktasının 200 döndüğünü sınar."""
    with TestClient(app) as istemci:
        yanit = istemci.get("/saglik")
    assert yanit.status_code == 200
    assert yanit.json() == {"durum": "hazir"}


def test_tekrarlayan_tekillik_ve_eslendi_kisitlari(oturum: Session) -> None:
    """(tekrarlayan_islem_id, tekrarlayan_ay) tekilliği, otomatik işlem kısıtı ve SET NULL korunması."""
    from app.modeller import TekrarlayanIslem

    kullanici = Kullanici(kullanici_adi="kisit_kullanici", sifre_ozeti="ozet", rol="kullanici")
    kategori = Kategori(kullanici_id=None, ad="Kira", tur="gelir")
    oturum.add_all([kullanici, kategori])
    oturum.flush()

    hesap = Hesap(kullanici_id=kullanici.id, ad="Banka", tur="banka", acilis_kurus=0)
    oturum.add(hesap)
    oturum.flush()

    kural = TekrarlayanIslem(
        kullanici_id=kullanici.id,
        hesap_id=hesap.id,
        kategori_id=kategori.id,
        tutar_kurus=4_000_000,
        aciklama="Kira getirisi",
        gun=1,
        baslangic_ayi="2026-12",
        etkin=True,
    )
    oturum.add(kural)
    oturum.commit()
    kural_id = kural.id

    # Birden fazla normal (tekrarlayan_islem_id=None, tekrarlayan_ay=None) işlem serbesttir.
    oturum.add_all(
        [
            Islem(
                kullanici_id=kullanici.id,
                hesap_id=hesap.id,
                kategori_id=kategori.id,
                tutar_kurus=1_000,
                tarih=date(2026, 12, 1),
                aciklama="Normal 1",
            ),
            Islem(
                kullanici_id=kullanici.id,
                hesap_id=hesap.id,
                kategori_id=kategori.id,
                tutar_kurus=1_000,
                tarih=date(2026, 12, 1),
                aciklama="Normal 2",
            ),
            Islem(
                kullanici_id=kullanici.id,
                hesap_id=hesap.id,
                kategori_id=kategori.id,
                tekrarlayan_islem_id=kural_id,
                tekrarlayan_ay="2026-12",
                tutar_kurus=4_000_000,
                tarih=date(2026, 12, 1),
                aciklama="Otomatik kira",
            ),
        ]
    )
    oturum.commit()

    # Aynı (tekrarlayan_islem_id, tekrarlayan_ay) çifti DB düzeyinde reddedilir.
    oturum.add(
        Islem(
            kullanici_id=kullanici.id,
            hesap_id=hesap.id,
            kategori_id=kategori.id,
            tekrarlayan_islem_id=kural_id,
            tekrarlayan_ay="2026-12",
            tutar_kurus=4_000_000,
            tarih=date(2026, 12, 1),
            aciklama="Mükerrer otomatik kira",
        )
    )
    with pytest.raises(IntegrityError):
        oturum.commit()
    oturum.rollback()

    # Otomatik üretilen işlem eslendi=True yapılamaz.
    oturum.add(
        Islem(
            kullanici_id=kullanici.id,
            hesap_id=hesap.id,
            kategori_id=kategori.id,
            tekrarlayan_islem_id=kural_id,
            tekrarlayan_ay="2027-01",
            eslendi=True,
            tutar_kurus=4_000_000,
            tarih=date(2027, 1, 1),
            aciklama="Geçersiz kombinasyon",
        )
    )
    with pytest.raises(IntegrityError):
        oturum.commit()
    oturum.rollback()

    # Döküm/elle işlem eslendi=True ve eslesen_tekrarlayan_id=kural_id ile kaydedilir.
    eslenen = Islem(
        kullanici_id=kullanici.id,
        hesap_id=hesap.id,
        kategori_id=kategori.id,
        eslendi=True,
        eslesen_tekrarlayan_id=kural_id,
        tutar_kurus=4_000_000,
        tarih=date(2026, 12, 2),
        aciklama="Bankadan gelen kira",
    )
    oturum.add(eslenen)
    oturum.commit()
    eslenen_id = eslenen.id

    # Tekrarlayan kural silinince eslesen_tekrarlayan_id NULL olur ama eslendi=True korunur.
    oturum.execute(delete(TekrarlayanIslem).where(TekrarlayanIslem.id == kural_id))
    oturum.commit()
    oturum.expire_all()

    guncel_eslenen = oturum.get(Islem, eslenen_id)
    assert guncel_eslenen is not None
    assert guncel_eslenen.eslendi is True
    assert guncel_eslenen.eslesen_tekrarlayan_id is None
