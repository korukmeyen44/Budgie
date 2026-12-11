from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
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
            select(Islem.tutar_kurus, Kategori.id, Kategori.ad, Kategori.tur)
            .join(Kategori, Kategori.id == Islem.kategori_id)
            .where(
                Islem.kullanici_id == self.kullanici_id,
                Islem.tarih >= baslangic,
                Islem.tarih < bitis_haric,
            )
        ).all()

        toplam_gelir = 0
        toplam_gider = 0
        islem_sayisi = 0
        kategori_toplamlari: dict[int, tuple[str, int, int]] = {}

        for tutar_kurus, kategori_id, kategori_ad, kategori_tur in satirlar:
            islem_sayisi += 1
            if kategori_tur == "gelir":
                toplam_gelir += tutar_kurus
            else:
                toplam_gider += tutar_kurus
                mevcut_ad, mevcut_toplam, mevcut_adet = kategori_toplamlari.get(
                    kategori_id,
                    (kategori_ad, 0, 0),
                )
                kategori_toplamlari[kategori_id] = (
                    mevcut_ad,
                    mevcut_toplam + tutar_kurus,
                    mevcut_adet + 1,
                )

        kategori_harcamalari = [
            KategoriHarcamaCiktisi(
                kategori_id=kategori_id,
                kategori_ad=kategori_ad,
                toplam_kurus=toplam_kurus,
                islem_sayisi=adet,
            )
            for kategori_id, (kategori_ad, toplam_kurus, adet) in kategori_toplamlari.items()
        ]
        kategori_harcamalari.sort(
            key=lambda k: (-k.toplam_kurus, k.kategori_ad.casefold(), k.kategori_id)
        )

        butce_satirlari = self.oturum.execute(
            select(Butce, Kategori.ad)
            .join(Kategori, Kategori.id == Butce.kategori_id)
            .where(
                Butce.kullanici_id == self.kullanici_id,
                Butce.ay == ay,
            )
        ).all()

        butce_durumlari: list[ButceDurumuCiktisi] = []
        for butce, kategori_ad in butce_satirlari:
            harcanan = kategori_toplamlari.get(butce.kategori_id, (kategori_ad, 0, 0))[1]
            yuzde, durum = butce_doluluk_durumu(harcanan, butce.sinir_kurus)
            butce_durumlari.append(
                ButceDurumuCiktisi(
                    butce_id=butce.id,
                    kategori_id=butce.kategori_id,
                    kategori_ad=kategori_ad,
                    sinir_kurus=butce.sinir_kurus,
                    harcanan_kurus=harcanan,
                    kalan_kurus=butce.sinir_kurus - harcanan,
                    doluluk_yuzdesi=yuzde,
                    durum=durum,
                )
            )
        butce_durumlari.sort(
            key=lambda b: (-b.doluluk_yuzdesi, b.kategori_ad.casefold(), b.butce_id)
        )

        return AylikRaporCiktisi(
            ay=ay,
            toplam_gelir_kurus=toplam_gelir,
            toplam_gider_kurus=toplam_gider,
            net_kurus=toplam_gelir - toplam_gider,
            islem_sayisi=islem_sayisi,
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
    return servis.aylik_ozet(ay)
