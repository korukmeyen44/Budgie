from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .guvenlik import rol_gerektir
from .kategoriler import KategoriTuru
from .modeller import (
    Butce,
    Hesap,
    IceAktarma,
    Islem,
    Kategori,
    Kullanici,
    TekrarlayanIslem,
)
from .semalar import CamelModel
from .veritabani import veritabani_oturumu

router = APIRouter(
    prefix="/yonetim",
    tags=["yonetim"],
    dependencies=[Depends(rol_gerektir("yonetici"))],
)


class YonetimKategoriGirdisi(CamelModel):
    """Varsayılan kategori oluşturma ve güncelleme için ortak girdi şeması."""

    ad: str = Field(min_length=1, max_length=120)
    tur: KategoriTuru

    @field_validator("ad")
    @classmethod
    def ad_dogrula(cls, deger: str) -> str:
        temiz = deger.strip()
        if not temiz:
            raise ValueError("Kategori adı boş olamaz.")
        return temiz


class YonetimKategoriOlusturGirdisi(YonetimKategoriGirdisi):
    """Yeni varsayılan kategori oluşturma girdi şeması."""


class YonetimKategoriGuncelleGirdisi(YonetimKategoriGirdisi):
    """Mevcut varsayılan kategoriyi güncelleme girdi şeması."""


class YonetimKategoriCiktisi(CamelModel):
    """Anonim kullanım sayaçlarıyla birlikte varsayılan kategori çıktı şeması."""

    id: int
    ad: str
    tur: KategoriTuru
    islem_sayisi: int
    butce_sayisi: int
    tekrarlayan_sayisi: int
    silinebilir: bool


class YonetimOzetCiktisi(CamelModel):
    """Kişisel işlem, bakiye veya kullanıcı adı içermeyen anonim sistem özeti."""

    toplam_kullanici: int
    normal_kullanici_sayisi: int
    yonetici_sayisi: int
    varsayilan_kategori_sayisi: int
    ozel_kategori_sayisi: int
    toplam_hesap: int
    banka_hesap_sayisi: int
    nakit_hesap_sayisi: int
    kredi_hesap_sayisi: int
    toplam_islem: int
    toplam_butce: int
    toplam_ice_aktarma: int


class YonetimServisi:
    """Yönetici rolü için varsayılan kategori ve anonim sistem özeti işlemlerini yürütür."""

    def __init__(self, oturum: Session) -> None:
        self.oturum = oturum

    def ozet_getir(self) -> YonetimOzetCiktisi:
        rol_sayilari = dict(
            self.oturum.execute(
                select(Kullanici.rol, func.count(Kullanici.id)).group_by(Kullanici.rol)
            ).all()
        )
        normal_kullanici = int(rol_sayilari.get("kullanici", 0))
        yonetici = int(rol_sayilari.get("yonetici", 0))

        varsayilan_kategori = int(
            self.oturum.scalar(
                select(func.count(Kategori.id)).where(Kategori.kullanici_id.is_(None))
            )
            or 0
        )
        ozel_kategori = int(
            self.oturum.scalar(
                select(func.count(Kategori.id)).where(Kategori.kullanici_id.is_not(None))
            )
            or 0
        )

        hesap_sayilari = dict(
            self.oturum.execute(
                select(Hesap.tur, func.count(Hesap.id)).group_by(Hesap.tur)
            ).all()
        )
        banka = int(hesap_sayilari.get("banka", 0))
        nakit = int(hesap_sayilari.get("nakit", 0))
        kredi = int(hesap_sayilari.get("kredi", 0))

        toplam_islem = int(self.oturum.scalar(select(func.count(Islem.id))) or 0)
        toplam_butce = int(self.oturum.scalar(select(func.count(Butce.id))) or 0)
        toplam_ice_aktarma = int(
            self.oturum.scalar(select(func.count(IceAktarma.id))) or 0
        )

        return YonetimOzetCiktisi(
            toplam_kullanici=normal_kullanici + yonetici,
            normal_kullanici_sayisi=normal_kullanici,
            yonetici_sayisi=yonetici,
            varsayilan_kategori_sayisi=varsayilan_kategori,
            ozel_kategori_sayisi=ozel_kategori,
            toplam_hesap=banka + nakit + kredi,
            banka_hesap_sayisi=banka,
            nakit_hesap_sayisi=nakit,
            kredi_hesap_sayisi=kredi,
            toplam_islem=toplam_islem,
            toplam_butce=toplam_butce,
            toplam_ice_aktarma=toplam_ice_aktarma,
        )

    def _kullanim_sayilari(self, kategori_id: int) -> tuple[int, int, int]:
        islem_sayisi = int(
            self.oturum.scalar(
                select(func.count(Islem.id)).where(Islem.kategori_id == kategori_id)
            )
            or 0
        )
        butce_sayisi = int(
            self.oturum.scalar(
                select(func.count(Butce.id)).where(Butce.kategori_id == kategori_id)
            )
            or 0
        )
        tekrarlayan_sayisi = int(
            self.oturum.scalar(
                select(func.count(TekrarlayanIslem.id)).where(
                    TekrarlayanIslem.kategori_id == kategori_id
                )
            )
            or 0
        )
        return islem_sayisi, butce_sayisi, tekrarlayan_sayisi

    @staticmethod
    def _cikti_olustur(
        kategori: Kategori,
        islem_sayisi: int,
        butce_sayisi: int,
        tekrarlayan_sayisi: int = 0,
    ) -> YonetimKategoriCiktisi:
        return YonetimKategoriCiktisi(
            id=kategori.id,
            ad=kategori.ad,
            tur=kategori.tur,  # type: ignore[arg-type]
            islem_sayisi=islem_sayisi,
            butce_sayisi=butce_sayisi,
            tekrarlayan_sayisi=tekrarlayan_sayisi,
            silinebilir=(
                islem_sayisi == 0 and butce_sayisi == 0 and tekrarlayan_sayisi == 0
            ),
        )

    def _varsayilan_kategori_getir(self, kategori_id: int) -> Kategori:
        kategori = self.oturum.scalar(
            select(Kategori).where(
                Kategori.id == kategori_id,
                Kategori.kullanici_id.is_(None),
            )
        )
        if kategori is None:
            raise HTTPException(
                status_code=404,
                detail="Varsayılan kategori bulunamadı.",
            )
        return kategori

    def _yinelenen_varsayilan_kontrolu(
        self,
        ad: str,
        tur: KategoriTuru,
        haric_id: int | None = None,
    ) -> None:
        mevcutlar = self.oturum.scalars(
            select(Kategori).where(
                Kategori.kullanici_id.is_(None),
                Kategori.tur == tur,
            )
        ).all()
        hedef_ad = ad.casefold()
        for mevcut in mevcutlar:
            if haric_id is not None and mevcut.id == haric_id:
                continue
            if mevcut.ad.casefold() == hedef_ad:
                raise HTTPException(
                    status_code=409,
                    detail="Bu ad ve türde bir varsayılan kategori zaten var.",
                )

    def varsayilan_kategorileri_listele(self) -> list[YonetimKategoriCiktisi]:
        kategoriler = self.oturum.scalars(
            select(Kategori)
            .where(Kategori.kullanici_id.is_(None))
            .order_by(Kategori.tur.asc(), Kategori.ad.asc(), Kategori.id.asc())
        ).all()

        islem_sayilari = dict(
            self.oturum.execute(
                select(Islem.kategori_id, func.count(Islem.id)).group_by(Islem.kategori_id)
            ).all()
        )
        butce_sayilari = dict(
            self.oturum.execute(
                select(Butce.kategori_id, func.count(Butce.id)).group_by(Butce.kategori_id)
            ).all()
        )
        tekrarlayan_sayilari = dict(
            self.oturum.execute(
                select(TekrarlayanIslem.kategori_id, func.count(TekrarlayanIslem.id)).group_by(
                    TekrarlayanIslem.kategori_id
                )
            ).all()
        )

        return [
            self._cikti_olustur(
                kategori,
                int(islem_sayilari.get(kategori.id, 0)),
                int(butce_sayilari.get(kategori.id, 0)),
                int(tekrarlayan_sayilari.get(kategori.id, 0)),
            )
            for kategori in kategoriler
        ]

    def varsayilan_kategori_olustur(
        self,
        girdi: YonetimKategoriOlusturGirdisi,
    ) -> YonetimKategoriCiktisi:
        self._yinelenen_varsayilan_kontrolu(girdi.ad, girdi.tur)
        kategori = Kategori(
            kullanici_id=None,
            ad=girdi.ad,
            tur=girdi.tur,
        )
        self.oturum.add(kategori)
        self.oturum.commit()
        self.oturum.refresh(kategori)
        return self._cikti_olustur(kategori, 0, 0, 0)

    def varsayilan_kategori_guncelle(
        self,
        kategori_id: int,
        girdi: YonetimKategoriGuncelleGirdisi,
    ) -> YonetimKategoriCiktisi:
        kategori = self._varsayilan_kategori_getir(kategori_id)
        islem_sayisi, butce_sayisi, tekrarlayan_sayisi = self._kullanim_sayilari(
            kategori.id
        )

        if girdi.tur != kategori.tur and (
            islem_sayisi > 0 or butce_sayisi > 0 or tekrarlayan_sayisi > 0
        ):
            raise HTTPException(
                status_code=409,
                detail="İşlem, bütçe veya tekrarlayan kuralda kullanılan kategorinin türü değiştirilemez.",
            )

        self._yinelenen_varsayilan_kontrolu(
            girdi.ad,
            girdi.tur,
            haric_id=kategori.id,
        )

        kategori.ad = girdi.ad
        kategori.tur = girdi.tur
        self.oturum.commit()
        return self._cikti_olustur(
            kategori,
            islem_sayisi,
            butce_sayisi,
            tekrarlayan_sayisi,
        )

    def varsayilan_kategori_sil(self, kategori_id: int) -> None:
        kategori = self._varsayilan_kategori_getir(kategori_id)
        islem_sayisi, butce_sayisi, tekrarlayan_sayisi = self._kullanim_sayilari(
            kategori.id
        )
        if islem_sayisi > 0 or butce_sayisi > 0 or tekrarlayan_sayisi > 0:
            raise HTTPException(
                status_code=409,
                detail="İşlem, bütçe veya tekrarlayan kuralda kullanılan kategori silinemez.",
            )

        self.oturum.delete(kategori)
        try:
            self.oturum.commit()
        except IntegrityError as hata:
            self.oturum.rollback()
            raise HTTPException(
                status_code=409,
                detail="İşlem, bütçe veya tekrarlayan kuralda kullanılan kategori silinemez.",
            ) from hata


def yonetim_servisi_getir(
    oturum: Annotated[Session, Depends(veritabani_oturumu)],
) -> YonetimServisi:
    """Yönetici servisi örneği oluşturur."""
    return YonetimServisi(oturum=oturum)


@router.get("/ozet", response_model=YonetimOzetCiktisi)
def yonetim_ozet_getir(
    servis: Annotated[YonetimServisi, Depends(yonetim_servisi_getir)],
) -> YonetimOzetCiktisi:
    """Kişisel işlem veya bakiye içermeyen anonim sistem özetini döndürür."""
    return servis.ozet_getir()


@router.get("/kategoriler", response_model=list[YonetimKategoriCiktisi])
def yonetim_kategorileri_listele(
    servis: Annotated[YonetimServisi, Depends(yonetim_servisi_getir)],
) -> list[YonetimKategoriCiktisi]:
    """Ortak varsayılan kategorileri anonim kullanım sayılarıyla listeler."""
    return servis.varsayilan_kategorileri_listele()


@router.post("/kategoriler", status_code=201, response_model=YonetimKategoriCiktisi)
def yonetim_kategori_olustur(
    girdi: YonetimKategoriOlusturGirdisi,
    servis: Annotated[YonetimServisi, Depends(yonetim_servisi_getir)],
) -> YonetimKategoriCiktisi:
    """Tüm kullanıcıların erişebileceği yeni bir varsayılan kategori ekler."""
    return servis.varsayilan_kategori_olustur(girdi)


@router.put("/kategoriler/{kategori_id}", response_model=YonetimKategoriCiktisi)
def yonetim_kategori_guncelle(
    kategori_id: int,
    girdi: YonetimKategoriGuncelleGirdisi,
    servis: Annotated[YonetimServisi, Depends(yonetim_servisi_getir)],
) -> YonetimKategoriCiktisi:
    """Varsayılan kategoriyi günceller (kullanılandaysa türü değiştirilemez)."""
    return servis.varsayilan_kategori_guncelle(kategori_id, girdi)


@router.delete("/kategoriler/{kategori_id}", status_code=204)
def yonetim_kategori_sil(
    kategori_id: int,
    servis: Annotated[YonetimServisi, Depends(yonetim_servisi_getir)],
) -> Response:
    """Kullanılmayan varsayılan kategoriyi siler."""
    servis.varsayilan_kategori_sil(kategori_id)
    return Response(status_code=204)
