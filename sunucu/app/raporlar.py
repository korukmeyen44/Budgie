from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from .guvenlik import mevcut_kullanici
from .modeller import Butce, Islem, Kategori, Kullanici
from .semalar import CamelModel
from .veritabani import veritabani_oturumu

router = APIRouter(prefix="/raporlar", tags=["raporlar"])

ButceDurumTuru = Literal["normal", "uyari", "asim"]


def ay_araligi_coz(ay: str) -> tuple[date, date]:
    """YYYY-AA biçimindeki ayı doğrular ve [başlangıç, bitiş_hariç) tarih aralığı döndürür."""
    if (
        not ay.isascii()
        or len(ay) != 7
        or ay[4] != "-"
        or not ay[:4].isdigit()
        or not ay[5:7].isdigit()
    ):
        raise HTTPException(status_code=422, detail="Ay biçimi YYYY-AA olmalı")

    yil = int(ay[:4])
    ay_no = int(ay[5:7])
    if yil < 1 or not (1 <= ay_no <= 12):
        raise HTTPException(status_code=422, detail="Ay biçimi YYYY-AA olmalı")

    baslangic = date(yil, ay_no, 1)
    bitis_haric = date(yil + 1, 1, 1) if ay_no == 12 else date(yil, ay_no + 1, 1)
    return baslangic, bitis_haric


def butce_doluluk_durumu(harcanan_kurus: int, sinir_kurus: int) -> tuple[int, ButceDurumTuru]:
    """Harcanan tutar ve bütçe sınırından aşağı yuvarlanan yüzde ile eşik durumunu hesaplar."""
    yuzde = (harcanan_kurus * 100) // sinir_kurus
    if yuzde >= 100:
        durum: ButceDurumTuru = "asim"
    elif yuzde >= 80:
        durum = "uyari"
    else:
        durum = "normal"
    return yuzde, durum


class KategoriHarcamaCiktisi(CamelModel):
    """Belirli bir ayda tek bir gider kategorisine ait toplam harcama özeti."""

    kategori_id: int
    kategori_ad: str
    toplam_kurus: int
    islem_sayisi: int


class ButceDurumuCiktisi(CamelModel):
    """Seçili ayda tanımlı bütçe sınırı ve gerçekleşen harcama oranı."""

    butce_id: int
    kategori_id: int
    kategori_ad: str
    sinir_kurus: int
    harcanan_kurus: int
    kalan_kurus: int
    doluluk_yuzdesi: int
    durum: ButceDurumTuru


class AylikRaporCiktisi(CamelModel):
    """Seçili aya ait gelir, gider, net tutar, kategori harcamaları ve bütçe dolulukları."""

    ay: str
    toplam_gelir_kurus: int
    toplam_gider_kurus: int
    net_kurus: int
    islem_sayisi: int
    kategori_harcamalari: list[KategoriHarcamaCiktisi]
    butce_durumlari: list[ButceDurumuCiktisi]


class RaporServisi:
    """Oturumdaki kullanıcının işlemlerinden aylık özet raporları üretir."""

    def __init__(self, oturum: Session, kullanici_id: int) -> None:
        self.oturum = oturum
        self.kullanici_id = kullanici_id

    def aylik_ozet(self, ay: str) -> AylikRaporCiktisi:
        baslangic, bitis_haric = ay_araligi_coz(ay)

        satirlar = self.oturum.execute(
            select(
                Kategori.id.label("kategori_id"),
                Kategori.ad.label("kategori_ad"),
                Kategori.tur.label("kategori_tur"),
                func.coalesce(func.sum(Islem.tutar_kurus), 0).label("toplam_kurus"),
                func.count(Islem.id).label("islem_sayisi"),
                Butce.id.label("butce_id"),
                Butce.sinir_kurus.label("sinir_kurus"),
            )
            .outerjoin(
                Islem,
                and_(
                    Islem.kategori_id == Kategori.id,
                    Islem.kullanici_id == self.kullanici_id,
                    Islem.eslendi.is_(False),
                    Islem.tarih >= baslangic,
                    Islem.tarih < bitis_haric,
                ),
            )
            .outerjoin(
                Butce,
                and_(
                    Butce.kategori_id == Kategori.id,
                    Butce.kullanici_id == self.kullanici_id,
                    Butce.ay == ay,
                ),
            )
            .where(or_(Islem.id.is_not(None), Butce.id.is_not(None)))
            .group_by(
                Kategori.id,
                Kategori.ad,
                Kategori.tur,
                Butce.id,
                Butce.sinir_kurus,
            )
        ).all()

        toplam_gelir = 0
        toplam_gider = 0
        toplam_islem_sayisi = 0
        kategori_harcamalari: list[KategoriHarcamaCiktisi] = []
        butce_durumlari: list[ButceDurumuCiktisi] = []

        for (
            kategori_id,
            kategori_ad,
            kategori_tur,
            toplam_kurus,
            kategori_islem_sayisi,
            butce_id,
            sinir_kurus,
        ) in satirlar:
            tutar = int(toplam_kurus)
            adet = int(kategori_islem_sayisi)
            toplam_islem_sayisi += adet

            if kategori_tur == "gelir":
                toplam_gelir += tutar
            else:
                toplam_gider += tutar
                if adet > 0:
                    kategori_harcamalari.append(
                        KategoriHarcamaCiktisi(
                            kategori_id=kategori_id,
                            kategori_ad=kategori_ad,
                            toplam_kurus=tutar,
                            islem_sayisi=adet,
                        )
                    )

            if butce_id is not None and sinir_kurus is not None:
                yuzde, durum = butce_doluluk_durumu(tutar, sinir_kurus)
                butce_durumlari.append(
                    ButceDurumuCiktisi(
                        butce_id=butce_id,
                        kategori_id=kategori_id,
                        kategori_ad=kategori_ad,
                        sinir_kurus=sinir_kurus,
                        harcanan_kurus=tutar,
                        kalan_kurus=sinir_kurus - tutar,
                        doluluk_yuzdesi=yuzde,
                        durum=durum,
                    )
                )

        kategori_harcamalari.sort(
            key=lambda k: (-k.toplam_kurus, k.kategori_ad.casefold(), k.kategori_id)
        )
        butce_durumlari.sort(
            key=lambda b: (-b.doluluk_yuzdesi, b.kategori_ad.casefold(), b.butce_id)
        )

        return AylikRaporCiktisi(
            ay=ay,
            toplam_gelir_kurus=toplam_gelir,
            toplam_gider_kurus=toplam_gider,
            net_kurus=toplam_gelir - toplam_gider,
            islem_sayisi=toplam_islem_sayisi,
            kategori_harcamalari=kategori_harcamalari,
            butce_durumlari=butce_durumlari,
        )


def rapor_servisi_getir(
    oturum: Annotated[Session, Depends(veritabani_oturumu)],
    kullanici: Annotated[Kullanici, Depends(mevcut_kullanici)],
) -> RaporServisi:
    """İstek yapan kullanıcının kimliğine bağlı RaporServisi örneği oluşturur."""
    return RaporServisi(oturum=oturum, kullanici_id=kullanici.id)


@router.get("/aylik", response_model=AylikRaporCiktisi)
def aylik_rapor_getir(
    servis: Annotated[RaporServisi, Depends(rapor_servisi_getir)],
    ay: Annotated[str, Query()],
) -> AylikRaporCiktisi:
    """Seçili ay için toplam gelir, gider, net tutar, kategori harcamaları ve bütçe durumlarını döndürür."""
    from .tekrarlayan import TekrarlayanIslemServisi

    TekrarlayanIslemServisi(servis.oturum, servis.kullanici_id).vadesi_gelenleri_uret()
    return servis.aylik_ozet(ay)
