from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import Field, StrictInt
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .guvenlik import mevcut_kullanici
from .kategoriler import KategoriServisi
from .modeller import Butce, Kategori, Kullanici
from .raporlar import ay_araligi_coz
from .semalar import CamelModel
from .veritabani import veritabani_oturumu

router = APIRouter(prefix="/butceler", tags=["butceler"])


class ButceOlusturGirdisi(CamelModel):
    """Belirli bir gider kategorisi ve ay için bütçe sınırı tanımlama girdi şeması."""

    kategori_id: StrictInt = Field(gt=0)
    ay: str
    sinir_kurus: StrictInt = Field(gt=0)


class ButceGuncelleGirdisi(CamelModel):
    """Mevcut bütçe sınırını güncelleme girdi şeması."""

    sinir_kurus: StrictInt = Field(gt=0)


class ButceCiktisi(CamelModel):
    """Kategori adıyla birlikte aylık bütçe çıktı şeması."""

    id: int
    kategori_id: int
    kategori_ad: str
    ay: str
    sinir_kurus: int


class ButceServisi:
    """Oturumdaki kullanıcının aylık kategori bütçelerini yöneten servis."""

    def __init__(self, oturum: Session, kullanici_id: int) -> None:
        self.oturum = oturum
        self.kullanici_id = kullanici_id
        self.kategori_servisi = KategoriServisi(oturum, kullanici_id)

    def _detay_sorgusu(self):
        return (
            select(Butce, Kategori.ad.label("kategori_ad"))
            .join(Kategori, Kategori.id == Butce.kategori_id)
            .where(Butce.kullanici_id == self.kullanici_id)
        )

    @staticmethod
    def _cikti_olustur(butce: Butce, kategori_ad: str) -> ButceCiktisi:
        return ButceCiktisi(
            id=butce.id,
            kategori_id=butce.kategori_id,
            kategori_ad=kategori_ad,
            ay=butce.ay,
            sinir_kurus=butce.sinir_kurus,
        )

    def _kayit_getir(self, butce_id: int) -> Butce:
        butce = self.oturum.scalar(
            select(Butce).where(
                Butce.id == butce_id,
                Butce.kullanici_id == self.kullanici_id,
            )
        )
        if butce is None:
            raise HTTPException(status_code=404, detail="Bütçe bulunamadı.")
        return butce

    def listele(self, ay: str | None = None) -> list[ButceCiktisi]:
        sorgu = self._detay_sorgusu()
        if ay is not None:
            ay_araligi_coz(ay)
            sorgu = sorgu.where(Butce.ay == ay)

        satirlar = self.oturum.execute(
            sorgu.order_by(Butce.ay.desc(), Kategori.ad.asc(), Butce.id.asc())
        ).all()
        return [self._cikti_olustur(butce, kategori_ad) for butce, kategori_ad in satirlar]

    def detay_getir(self, butce_id: int) -> ButceCiktisi:
        satir = self.oturum.execute(
            self._detay_sorgusu().where(Butce.id == butce_id)
        ).one_or_none()
        if satir is None:
            raise HTTPException(status_code=404, detail="Bütçe bulunamadı.")
        butce, kategori_ad = satir
        return self._cikti_olustur(butce, kategori_ad)

    def olustur(self, girdi: ButceOlusturGirdisi) -> ButceCiktisi:
        ay_araligi_coz(girdi.ay)
        kategori = self.kategori_servisi.erisilebilir_getir(girdi.kategori_id)
        if kategori.tur != "gider":
            raise HTTPException(
                status_code=422,
                detail="Bütçe yalnızca gider kategorileri için tanımlanabilir.",
            )

        mevcut = self.oturum.scalar(
            select(Butce).where(
                Butce.kullanici_id == self.kullanici_id,
                Butce.kategori_id == kategori.id,
                Butce.ay == girdi.ay,
            )
        )
        if mevcut is not None:
            raise HTTPException(
                status_code=409,
                detail="Bu kategori ve ay için zaten bir bütçe tanımlı.",
            )

        butce = Butce(
            kullanici_id=self.kullanici_id,
            kategori_id=kategori.id,
            ay=girdi.ay,
            sinir_kurus=girdi.sinir_kurus,
        )
        self.oturum.add(butce)
        try:
            self.oturum.commit()
        except IntegrityError as hata:
            self.oturum.rollback()
            raise HTTPException(
                status_code=409,
                detail="Bu kategori ve ay için zaten bir bütçe tanımlı.",
            ) from hata

        self.oturum.refresh(butce)
        return self._cikti_olustur(butce, kategori.ad)

    def guncelle(self, butce_id: int, girdi: ButceGuncelleGirdisi) -> ButceCiktisi:
        butce = self._kayit_getir(butce_id)
        butce.sinir_kurus = girdi.sinir_kurus
        self.oturum.commit()
        return self.detay_getir(butce_id)

    def sil(self, butce_id: int) -> None:
        butce = self._kayit_getir(butce_id)
        self.oturum.delete(butce)
        self.oturum.commit()


def butce_servisi_getir(
    oturum: Annotated[Session, Depends(veritabani_oturumu)],
    kullanici: Annotated[Kullanici, Depends(mevcut_kullanici)],
) -> ButceServisi:
    """İstek yapan kullanıcının kimliğine bağlı ButceServisi örneği oluşturur."""
    return ButceServisi(oturum=oturum, kullanici_id=kullanici.id)


@router.get("", response_model=list[ButceCiktisi])
def butceleri_listele(
    servis: Annotated[ButceServisi, Depends(butce_servisi_getir)],
    ay: Annotated[str | None, Query()] = None,
) -> list[ButceCiktisi]:
    """Oturumdaki kullanıcının aylık bütçelerini listeler (isteğe bağlı ay süzgeciyle)."""
    return servis.listele(ay=ay)


@router.post("", status_code=201, response_model=ButceCiktisi)
def butce_olustur(
    girdi: ButceOlusturGirdisi,
    servis: Annotated[ButceServisi, Depends(butce_servisi_getir)],
) -> ButceCiktisi:
    """Seçili gider kategorisi ve ay için yeni bütçe sınırı oluşturur."""
    return servis.olustur(girdi)


@router.get("/{butce_id}", response_model=ButceCiktisi)
def butce_getir(
    butce_id: int,
    servis: Annotated[ButceServisi, Depends(butce_servisi_getir)],
) -> ButceCiktisi:
    """Kullanıcıya ait tek bir bütçe kaydını döndürür."""
    return servis.detay_getir(butce_id)


@router.put("/{butce_id}", response_model=ButceCiktisi)
def butce_guncelle(
    butce_id: int,
    girdi: ButceGuncelleGirdisi,
    servis: Annotated[ButceServisi, Depends(butce_servisi_getir)],
) -> ButceCiktisi:
    """Kullanıcıya ait mevcut bütçenin aylık sınırını günceller."""
    return servis.guncelle(butce_id, girdi)


@router.delete("/{butce_id}", status_code=204)
def butce_sil(
    butce_id: int,
    servis: Annotated[ButceServisi, Depends(butce_servisi_getir)],
) -> Response:
    """Kullanıcıya ait aylık bütçe kaydını siler."""
    servis.sil(butce_id)
    return Response(status_code=204)
