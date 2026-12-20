from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import Field, field_validator
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .guvenlik import mevcut_kullanici
from .modeller import Kategori, Kullanici
from .semalar import CamelModel
from .veritabani import veritabani_oturumu

KategoriTuru = Literal["gelir", "gider"]

router = APIRouter(prefix="/kategoriler", tags=["kategoriler"])


class KategoriOlusturGirdisi(CamelModel):
    """Kullanıcının kendi özel kategorisini oluşturma girdi şeması."""

    ad: str = Field(min_length=1, max_length=120)
    tur: KategoriTuru

    @field_validator("ad")
    @classmethod
    def ad_dogrula(cls, deger: str) -> str:
        temiz = deger.strip()
        if not temiz:
            raise ValueError("Kategori adı boş olamaz.")
        return temiz


class KategoriCiktisi(CamelModel):
    """Varsayılan veya kullanıcıya özel kategori çıktı şeması."""

    id: int
    ad: str
    tur: KategoriTuru
    varsayilan: bool


class KategoriServisi:
    """Varsayılan ve kullanıcıya özel kategorilere erişimi yöneten servis."""

    def __init__(self, oturum: Session, kullanici_id: int) -> None:
        self.oturum = oturum
        self.kullanici_id = kullanici_id

    @staticmethod
    def _cikti_olustur(kategori: Kategori) -> KategoriCiktisi:
        return KategoriCiktisi(
            id=kategori.id,
            ad=kategori.ad,
            tur=kategori.tur,  # type: ignore[arg-type]
            varsayilan=kategori.kullanici_id is None,
        )

    def listele(self, tur: KategoriTuru | None = None) -> list[KategoriCiktisi]:
        sorgu = select(Kategori).where(
            or_(
                Kategori.kullanici_id.is_(None),
                Kategori.kullanici_id == self.kullanici_id,
            )
        )
        if tur is not None:
            sorgu = sorgu.where(Kategori.tur == tur)

        sorgu = sorgu.order_by(
            Kategori.tur.asc(),
            Kategori.kullanici_id.is_not(None).asc(),
            Kategori.ad.asc(),
            Kategori.id.asc(),
        )
        kategoriler = self.oturum.scalars(sorgu).all()
        return [self._cikti_olustur(kategori) for kategori in kategoriler]

    def erisilebilir_getir(self, kategori_id: int) -> Kategori:
        kategori = self.oturum.scalar(
            select(Kategori).where(
                Kategori.id == kategori_id,
                or_(
                    Kategori.kullanici_id.is_(None),
                    Kategori.kullanici_id == self.kullanici_id,
                ),
            )
        )
        if kategori is None:
            raise HTTPException(status_code=404, detail="Kategori bulunamadı.")
        return kategori

    def _yinelenen_kontrolu(self, ad: str, tur: KategoriTuru) -> None:
        mevcutlar = self.oturum.scalars(
            select(Kategori).where(
                Kategori.tur == tur,
                or_(
                    Kategori.kullanici_id.is_(None),
                    Kategori.kullanici_id == self.kullanici_id,
                ),
            )
        ).all()
        hedef_ad = ad.casefold()
        for mevcut in mevcutlar:
            if mevcut.ad.casefold() == hedef_ad:
                raise HTTPException(
                    status_code=409,
                    detail="Bu ad ve türde bir kategori zaten var.",
                )

    def olustur(self, girdi: KategoriOlusturGirdisi) -> KategoriCiktisi:
        self._yinelenen_kontrolu(girdi.ad, girdi.tur)
        kategori = Kategori(
            kullanici_id=self.kullanici_id,
            ad=girdi.ad,
            tur=girdi.tur,
        )
        self.oturum.add(kategori)
        self.oturum.commit()
        self.oturum.refresh(kategori)
        return self._cikti_olustur(kategori)

    def sil(self, kategori_id: int) -> None:
        kategori = self.oturum.get(Kategori, kategori_id)
        if kategori is None or (
            kategori.kullanici_id is not None
            and kategori.kullanici_id != self.kullanici_id
        ):
            raise HTTPException(status_code=404, detail="Kategori bulunamadı.")
        if kategori.kullanici_id is None:
            raise HTTPException(
                status_code=403,
                detail="Varsayılan kategoriler silinemez.",
            )

        self.oturum.delete(kategori)
        try:
            self.oturum.commit()
        except IntegrityError as hata:
            self.oturum.rollback()
            raise HTTPException(
                status_code=409,
                detail="İşlem veya bütçede kullanılan kategori silinemez.",
            ) from hata


def kategori_servisi_getir(
    oturum: Annotated[Session, Depends(veritabani_oturumu)],
    kullanici: Annotated[Kullanici, Depends(mevcut_kullanici)],
) -> KategoriServisi:
    """İstek yapan kullanıcının kimliğine bağlı KategoriServisi örneği oluşturur."""
    return KategoriServisi(oturum=oturum, kullanici_id=kullanici.id)


@router.get("", response_model=list[KategoriCiktisi])
def kategorileri_listele(
    servis: Annotated[KategoriServisi, Depends(kategori_servisi_getir)],
    tur: Annotated[KategoriTuru | None, Query()] = None,
) -> list[KategoriCiktisi]:
    """Varsayılan kategorileri ve oturumdaki kullanıcının özel kategorilerini listeler."""
    return servis.listele(tur=tur)


@router.post("", status_code=201, response_model=KategoriCiktisi)
def kategori_olustur(
    girdi: KategoriOlusturGirdisi,
    servis: Annotated[KategoriServisi, Depends(kategori_servisi_getir)],
) -> KategoriCiktisi:
    """Oturumdaki kullanıcıya özel yeni bir gelir veya gider kategorisi oluşturur."""
    return servis.olustur(girdi)


@router.delete("/{kategori_id}", status_code=204)
def kategori_sil(
    kategori_id: int,
    servis: Annotated[KategoriServisi, Depends(kategori_servisi_getir)],
) -> Response:
    """Kullanıcıya ait ve kullanılmayan özel kategoriyi siler."""
    servis.sil(kategori_id)
    return Response(status_code=204)
