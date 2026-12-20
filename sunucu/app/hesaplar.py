from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import Field, StrictInt, field_validator
from sqlalchemy import and_, case, delete, func, select
from sqlalchemy.orm import Session

from .guvenlik import mevcut_kullanici
from .modeller import Hesap, Islem, Kategori, Kullanici
from .semalar import CamelModel
from .veritabani import veritabani_oturumu

HesapTuru = Literal["nakit", "banka", "kredi"]

router = APIRouter(prefix="/hesaplar", tags=["hesaplar"])


class HesapOlusturGirdisi(CamelModel):
    """Yeni hesap veya banka hesabı profili oluşturma girdi şeması."""

    ad: str = Field(min_length=1, max_length=120)
    tur: HesapTuru
    acilis_kurus: StrictInt = 0

    @field_validator("ad")
    @classmethod
    def ad_dogrula(cls, deger: str) -> str:
        temiz = deger.strip()
        if not temiz:
            raise ValueError("Hesap adı boş olamaz.")
        return temiz


class HesapGuncelleGirdisi(CamelModel):
    """Mevcut hesap bilgilerini güncelleme girdi şeması."""

    ad: str = Field(min_length=1, max_length=120)
    tur: HesapTuru
    acilis_kurus: StrictInt

    @field_validator("ad")
    @classmethod
    def ad_dogrula(cls, deger: str) -> str:
        temiz = deger.strip()
        if not temiz:
            raise ValueError("Hesap adı boş olamaz.")
        return temiz


class HesapCiktisi(CamelModel):
    """Sunucuda hesaplanan güncel bakiye ile birlikte hesap çıktı şeması."""

    id: int
    ad: str
    tur: HesapTuru
    acilis_kurus: int
    guncel_kurus: int


class HesapServisi:
    """Oturumdaki kullanıcının hesaplarını sahiplik süzgeciyle yöneten servis."""

    def __init__(self, oturum: Session, kullanici_id: int) -> None:
        self.oturum = oturum
        self.kullanici_id = kullanici_id

    def _bakiye_sorgusu(self):
        net_hareket = func.coalesce(
            func.sum(
                case(
                    (Kategori.tur == "gelir", Islem.tutar_kurus),
                    (Kategori.tur == "gider", -Islem.tutar_kurus),
                    else_=0,
                )
            ),
            0,
        )
        return (
            select(Hesap, net_hareket.label("net_hareket"))
            .outerjoin(
                Islem,
                and_(
                    Islem.hesap_id == Hesap.id,
                    Islem.kullanici_id == Hesap.kullanici_id,
                    Islem.eslendi.is_(False),
                ),
            )
            .outerjoin(Kategori, Kategori.id == Islem.kategori_id)
            .where(Hesap.kullanici_id == self.kullanici_id)
            .group_by(Hesap.id)
        )

    @staticmethod
    def _cikti_olustur(hesap: Hesap, net_hareket: int) -> HesapCiktisi:
        return HesapCiktisi(
            id=hesap.id,
            ad=hesap.ad,
            tur=hesap.tur,  # type: ignore[arg-type]
            acilis_kurus=hesap.acilis_kurus,
            guncel_kurus=hesap.acilis_kurus + int(net_hareket),
        )

    def listele(self) -> list[HesapCiktisi]:
        satirlar = self.oturum.execute(
            self._bakiye_sorgusu().order_by(Hesap.id.asc())
        ).all()
        return [self._cikti_olustur(hesap, net) for hesap, net in satirlar]

    def getir(self, hesap_id: int) -> Hesap:
        hesap = self.oturum.scalar(
            select(Hesap).where(
                Hesap.id == hesap_id,
                Hesap.kullanici_id == self.kullanici_id,
            )
        )
        if hesap is None:
            raise HTTPException(status_code=404, detail="Hesap bulunamadı.")
        return hesap

    def detay_getir(self, hesap_id: int) -> HesapCiktisi:
        satir = self.oturum.execute(
            self._bakiye_sorgusu().where(Hesap.id == hesap_id)
        ).one_or_none()
        if satir is None:
            raise HTTPException(status_code=404, detail="Hesap bulunamadı.")
        hesap, net = satir
        return self._cikti_olustur(hesap, net)

    def olustur(self, girdi: HesapOlusturGirdisi) -> HesapCiktisi:
        hesap = Hesap(
            kullanici_id=self.kullanici_id,
            ad=girdi.ad,
            tur=girdi.tur,
            acilis_kurus=girdi.acilis_kurus,
        )
        self.oturum.add(hesap)
        self.oturum.commit()
        self.oturum.refresh(hesap)
        return self._cikti_olustur(hesap, 0)

    def guncelle(self, hesap_id: int, girdi: HesapGuncelleGirdisi) -> HesapCiktisi:
        hesap = self.getir(hesap_id)
        hesap.ad = girdi.ad
        hesap.tur = girdi.tur
        hesap.acilis_kurus = girdi.acilis_kurus
        self.oturum.commit()
        return self.detay_getir(hesap_id)

    def sil(self, hesap_id: int) -> None:
        hesap = self.getir(hesap_id)
        # SQLite'da hesaplar -> ice_aktarmalar (CASCADE) ile ice_aktarmalar -> islemler (RESTRICT)
        # silme sırası çakışmasını önlemek için önce bağlı işlemler aynı transaction'da silinir.
        self.oturum.execute(
            delete(Islem).where(
                Islem.hesap_id == hesap.id,
                Islem.kullanici_id == self.kullanici_id,
            )
        )
        self.oturum.delete(hesap)
        self.oturum.commit()


def hesap_servisi_getir(
    oturum: Annotated[Session, Depends(veritabani_oturumu)],
    kullanici: Annotated[Kullanici, Depends(mevcut_kullanici)],
) -> HesapServisi:
    """İstek yapan kullanıcının kimliğine bağlı HesapServisi örneği oluşturur."""
    return HesapServisi(oturum=oturum, kullanici_id=kullanici.id)


@router.get("", response_model=list[HesapCiktisi])
def hesaplari_listele(
    servis: Annotated[HesapServisi, Depends(hesap_servisi_getir)],
) -> list[HesapCiktisi]:
    """Oturumdaki kullanıcının hesaplarını güncel bakiyeleriyle listeler."""
    from .tekrarlayan import TekrarlayanIslemServisi

    TekrarlayanIslemServisi(servis.oturum, servis.kullanici_id).vadesi_gelenleri_uret()
    return servis.listele()


@router.post("", status_code=201, response_model=HesapCiktisi)
def hesap_olustur(
    girdi: HesapOlusturGirdisi,
    servis: Annotated[HesapServisi, Depends(hesap_servisi_getir)],
) -> HesapCiktisi:
    """Yeni hesap veya banka hesabı profili oluşturur."""
    return servis.olustur(girdi)


@router.get("/{hesap_id}", response_model=HesapCiktisi)
def hesap_getir(
    hesap_id: int,
    servis: Annotated[HesapServisi, Depends(hesap_servisi_getir)],
) -> HesapCiktisi:
    """Kullanıcıya ait tek bir hesabın güncel bakiye bilgisini döndürür."""
    return servis.detay_getir(hesap_id)


@router.put("/{hesap_id}", response_model=HesapCiktisi)
def hesap_guncelle(
    hesap_id: int,
    girdi: HesapGuncelleGirdisi,
    servis: Annotated[HesapServisi, Depends(hesap_servisi_getir)],
) -> HesapCiktisi:
    """Kullanıcıya ait hesabın adı, türü ve açılış bakiyesini günceller."""
    return servis.guncelle(hesap_id, girdi)


@router.delete("/{hesap_id}", status_code=204)
def hesap_sil(
    hesap_id: int,
    servis: Annotated[HesapServisi, Depends(hesap_servisi_getir)],
) -> Response:
    """Kullanıcıya ait hesabı ve bağlı işlemlerini siler."""
    servis.sil(hesap_id)
    return Response(status_code=204)
