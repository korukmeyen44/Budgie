from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modeller import Hesap, Islem, Kategori, Kullanici
from app.tohum import VARSAYILAN_KATEGORILER, tohum_verisi_yukle


def test_tohum_verisi_yukleme_ve_idempotency(api_oturumu: Session) -> None:
    """O9: Tohum betiği ilk seferde örnek veriyi yükler, ikinci seferde tekrarlamaz."""
    ilk_ozet = tohum_verisi_yukle(api_oturumu)
    assert ilk_ozet["kullanici"] == 2
    assert ilk_ozet["varsayilan_kategori"] == len(VARSAYILAN_KATEGORILER)
    assert ilk_ozet["hesap"] == 3
    assert ilk_ozet["ozel_kategori"] == 1
    assert ilk_ozet["islem"] == 5

    ikinci_ozet = tohum_verisi_yukle(api_oturumu)
    assert ikinci_ozet == {
        "kullanici": 0,
        "varsayilan_kategori": 0,
        "hesap": 0,
        "ozel_kategori": 0,
        "islem": 0,
    }

    assert api_oturumu.scalar(select(func.count()).select_from(Kullanici)) == 2
    assert (
        api_oturumu.scalar(
            select(func.count()).select_from(Kategori).where(Kategori.kullanici_id.is_(None))
        )
        == len(VARSAYILAN_KATEGORILER)
    )
    assert api_oturumu.scalar(select(func.count()).select_from(Hesap)) == 3
    assert api_oturumu.scalar(select(func.count()).select_from(Islem)) == 5
