import calendar
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import Field, StrictInt, field_validator
from sqlalchemy import and_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .dokum_ayristirici import metin_normallestir
from .guvenlik import mevcut_kullanici
from .hesaplar import HesapServisi
from .islemler import IslemCiktisi
from .kategoriler import KategoriServisi, KategoriTuru
from .modeller import Hesap, Islem, Kategori, Kullanici, TekrarlayanIslem
from .raporlar import ay_araligi_coz
from .semalar import CamelModel
from .veritabani import veritabani_oturumu

router = APIRouter(prefix="/tekrarlayan-islemler", tags=["tekrarlayan-islemler"])


def _sonraki_ay(ay: str) -> str:
    """YYYY-AA biçimindeki aydan bir sonraki takvim ayını döndürür."""
    yil = int(ay[:4])
    ay_no = int(ay[5:7])
    if ay_no == 12:
        return f"{yil + 1:04d}-01"
    return f"{yil:04d}-{ay_no + 1:02d}"


def _ay_araliklari_kesisir_mi(
    bas1: str,
    bit1: str | None,
    bas2: str,
    bit2: str | None,
) -> bool:
    """İki [baslangic_ayi, bitis_ayi] döneminin kesişip kesişmediğini kontrol eder."""
    ust1 = bit1 if bit1 is not None else "9999-12"
    ust2 = bit2 if bit2 is not None else "9999-12"
    return bas1 <= ust2 and bas2 <= ust1


class TekrarlayanIslemGirdisi(CamelModel):
    """Tekrarlayan işlem kuralı oluşturma ve güncelleme girdi şeması."""

    hesap_id: StrictInt = Field(gt=0)
    kategori_id: StrictInt = Field(gt=0)
    tutar_kurus: StrictInt = Field(gt=0)
    gun: StrictInt = Field(ge=1, le=31)
    baslangic_ayi: str
    bitis_ayi: str | None = None
    aciklama: str = Field(default="", max_length=500)
    etkin: bool = True

    @field_validator("aciklama")
    @classmethod
    def aciklama_temizle(cls, deger: str) -> str:
        return deger.strip()

    @field_validator("bitis_ayi", mode="before")
    @classmethod
    def bos_bitis_ayini_temizle(cls, deger: object) -> object:
        if isinstance(deger, str) and not deger.strip():
            return None
        return deger


class TekrarlayanIslemCiktisi(CamelModel):
    """Hesap ve kategori bilgileriyle tekrarlayan işlem kuralı çıktı şeması."""

    id: int
    hesap_id: int
    hesap_ad: str
    kategori_id: int
    kategori_ad: str
    tur: KategoriTuru
    tutar_kurus: int
    aciklama: str
    gun: int
    baslangic_ayi: str
    bitis_ayi: str | None
    son_uretilen_ay: str | None
    etkin: bool


class TekrarlayanUretimYaniti(CamelModel):
    """Vadesi gelen tekrarlayan işlemlerin üretim sonucunu döndüren şema."""

    hedef_ay: str
    uretilen_sayisi: int
    islemler: list[IslemCiktisi]


class TekrarlayanIslemServisi:
    """Kullanıcının tekrarlayan aylık işlem kurallarını ve otomatik üretimini yönetir."""

    def __init__(self, oturum: Session, kullanici_id: int) -> None:
        self.oturum = oturum
        self.kullanici_id = kullanici_id
        self.hesap_servisi = HesapServisi(oturum, kullanici_id)
        self.kategori_servisi = KategoriServisi(oturum, kullanici_id)

    def _detay_sorgusu(self):
        return (
            select(
                TekrarlayanIslem,
                Hesap.ad.label("hesap_ad"),
                Kategori.ad.label("kategori_ad"),
                Kategori.tur.label("kategori_tur"),
            )
            .join(
                Hesap,
                and_(
                    Hesap.id == TekrarlayanIslem.hesap_id,
                    Hesap.kullanici_id == TekrarlayanIslem.kullanici_id,
                ),
            )
            .join(Kategori, Kategori.id == TekrarlayanIslem.kategori_id)
            .where(TekrarlayanIslem.kullanici_id == self.kullanici_id)
        )

    @staticmethod
    def _cikti_olustur(
        kural: TekrarlayanIslem,
        hesap_ad: str,
        kategori_ad: str,
        kategori_tur: str,
    ) -> TekrarlayanIslemCiktisi:
        return TekrarlayanIslemCiktisi(
            id=kural.id,
            hesap_id=kural.hesap_id,
            hesap_ad=hesap_ad,
            kategori_id=kural.kategori_id,
            kategori_ad=kategori_ad,
            tur=kategori_tur,  # type: ignore[arg-type]
            tutar_kurus=kural.tutar_kurus,
            aciklama=kural.aciklama,
            gun=kural.gun,
            baslangic_ayi=kural.baslangic_ayi,
            bitis_ayi=kural.bitis_ayi,
            son_uretilen_ay=kural.son_uretilen_ay,
            etkin=kural.etkin,
        )

    def _kayit_getir(self, kural_id: int) -> TekrarlayanIslem:
        kural = self.oturum.scalar(
            select(TekrarlayanIslem).where(
                TekrarlayanIslem.id == kural_id,
                TekrarlayanIslem.kullanici_id == self.kullanici_id,
            )
        )
        if kural is None:
            raise HTTPException(
                status_code=404,
                detail="Tekrarlayan işlem kuralı bulunamadı.",
            )
        return kural

    @staticmethod
    def _ay_araligi_dogrula(baslangic_ayi: str, bitis_ayi: str | None) -> None:
        ay_araligi_coz(baslangic_ayi)
        if bitis_ayi is not None:
            ay_araligi_coz(bitis_ayi)
            if bitis_ayi < baslangic_ayi:
                raise HTTPException(
                    status_code=422,
                    detail="Bitiş ayı başlangıç ayından önce olamaz.",
                )

    def listele(self) -> list[TekrarlayanIslemCiktisi]:
        satirlar = self.oturum.execute(
            self._detay_sorgusu().order_by(
                TekrarlayanIslem.etkin.desc(),
                TekrarlayanIslem.gun.asc(),
                TekrarlayanIslem.id.asc(),
            )
        ).all()
        return [
            self._cikti_olustur(kural, hesap_ad, kategori_ad, kategori_tur)
            for kural, hesap_ad, kategori_ad, kategori_tur in satirlar
        ]

    def detay_getir(self, kural_id: int) -> TekrarlayanIslemCiktisi:
        satir = self.oturum.execute(
            self._detay_sorgusu().where(TekrarlayanIslem.id == kural_id)
        ).one_or_none()
        if satir is None:
            raise HTTPException(
                status_code=404,
                detail="Tekrarlayan işlem kuralı bulunamadı.",
            )
        kural, hesap_ad, kategori_ad, kategori_tur = satir
        return self._cikti_olustur(kural, hesap_ad, kategori_ad, kategori_tur)

    def _yinelenen_kural_kontrolu(
        self,
        girdi: TekrarlayanIslemGirdisi,
        haric_id: int | None = None,
    ) -> None:
        mevcutlar = self.oturum.scalars(
            select(TekrarlayanIslem).where(
                TekrarlayanIslem.kullanici_id == self.kullanici_id,
                TekrarlayanIslem.hesap_id == girdi.hesap_id,
                TekrarlayanIslem.kategori_id == girdi.kategori_id,
                TekrarlayanIslem.gun == girdi.gun,
                TekrarlayanIslem.tutar_kurus == girdi.tutar_kurus,
            )
        ).all()
        norm_aciklama = metin_normallestir(girdi.aciklama)
        for mevcut in mevcutlar:
            if haric_id is not None and mevcut.id == haric_id:
                continue
            if metin_normallestir(mevcut.aciklama) == norm_aciklama and _ay_araliklari_kesisir_mi(
                girdi.baslangic_ayi,
                girdi.bitis_ayi,
                mevcut.baslangic_ayi,
                mevcut.bitis_ayi,
            ):
                raise HTTPException(
                    status_code=409,
                    detail="Bu hesap, kategori, gün, tutar ve dönemle çakışan bir tekrarlayan işlem kuralı zaten var.",
                )

    def olustur(self, girdi: TekrarlayanIslemGirdisi) -> TekrarlayanIslemCiktisi:
        self._ay_araligi_dogrula(girdi.baslangic_ayi, girdi.bitis_ayi)
        hesap = self.hesap_servisi.getir(girdi.hesap_id)
        kategori = self.kategori_servisi.erisilebilir_getir(girdi.kategori_id)
        self._yinelenen_kural_kontrolu(girdi)

        kural = TekrarlayanIslem(
            kullanici_id=self.kullanici_id,
            hesap_id=hesap.id,
            kategori_id=kategori.id,
            tutar_kurus=girdi.tutar_kurus,
            aciklama=girdi.aciklama,
            gun=girdi.gun,
            baslangic_ayi=girdi.baslangic_ayi,
            bitis_ayi=girdi.bitis_ayi,
            etkin=girdi.etkin,
        )
        self.oturum.add(kural)
        self.oturum.commit()
        self.oturum.refresh(kural)
        return self._cikti_olustur(kural, hesap.ad, kategori.ad, kategori.tur)

    def guncelle(
        self,
        kural_id: int,
        girdi: TekrarlayanIslemGirdisi,
    ) -> TekrarlayanIslemCiktisi:
        kural = self._kayit_getir(kural_id)
        self._ay_araligi_dogrula(girdi.baslangic_ayi, girdi.bitis_ayi)
        hesap = self.hesap_servisi.getir(girdi.hesap_id)
        kategori = self.kategori_servisi.erisilebilir_getir(girdi.kategori_id)
        self._yinelenen_kural_kontrolu(girdi, haric_id=kural.id)

        kural.hesap_id = hesap.id
        kural.kategori_id = kategori.id
        kural.tutar_kurus = girdi.tutar_kurus
        kural.aciklama = girdi.aciklama
        kural.gun = girdi.gun
        kural.baslangic_ayi = girdi.baslangic_ayi
        kural.bitis_ayi = girdi.bitis_ayi
        kural.etkin = girdi.etkin
        self.oturum.commit()
        return self._cikti_olustur(kural, hesap.ad, kategori.ad, kategori.tur)

    def sil(self, kural_id: int) -> None:
        kural = self._kayit_getir(kural_id)
        self.oturum.delete(kural)
        self.oturum.commit()

    def vadesi_gelenleri_uret(self, hedef_ay: str | None = None) -> TekrarlayanUretimYaniti:
        """Hedef aya kadar üretilmemiş etkin kurallar için işlemleri idempotent biçimde oluşturur."""
        etkin_hedef_ay = hedef_ay if hedef_ay is not None else date.today().strftime("%Y-%m")
        ay_araligi_coz(etkin_hedef_ay)

        kurallar = self.oturum.execute(
            self._detay_sorgusu()
            .where(
                TekrarlayanIslem.etkin.is_(True),
                TekrarlayanIslem.baslangic_ayi <= etkin_hedef_ay,
            )
            .order_by(TekrarlayanIslem.id.asc())
        ).all()

        uretilen_kayitlar: list[tuple[Islem, str, str, str]] = []
        imlec_degisti = False
        for kural, hesap_ad, kategori_ad, kategori_tur in kurallar:
            baslangic = (
                kural.baslangic_ayi
                if kural.son_uretilen_ay is None
                else max(kural.baslangic_ayi, _sonraki_ay(kural.son_uretilen_ay))
            )
            son_ay = (
                etkin_hedef_ay
                if kural.bitis_ayi is None
                else min(etkin_hedef_ay, kural.bitis_ayi)
            )
            ay = baslangic
            while ay <= son_ay:
                yil = int(ay[:4])
                ay_no = int(ay[5:7])
                ayin_son_gunu = calendar.monthrange(yil, ay_no)[1]
                islem_tarihi = date(yil, ay_no, min(kural.gun, ayin_son_gunu))

                yeni_islem = Islem(
                    kullanici_id=self.kullanici_id,
                    hesap_id=kural.hesap_id,
                    kategori_id=kural.kategori_id,
                    tekrarlayan_islem_id=kural.id,
                    tekrarlayan_ay=ay,
                    tutar_kurus=kural.tutar_kurus,
                    tarih=islem_tarihi,
                    aciklama=kural.aciklama,
                )
                try:
                    # Savepoint ile paralel üretimde (tekrarlayan_islem_id, tekrarlayan_ay)
                    # tekillik ihlalini yakalayıp çift kayıt üretmeden imleci ilerletiriz.
                    with self.oturum.begin_nested():
                        self.oturum.add(yeni_islem)
                        self.oturum.flush()
                    uretilen_kayitlar.append((yeni_islem, hesap_ad, kategori_ad, kategori_tur))
                except IntegrityError:
                    pass

                if kural.son_uretilen_ay is None or ay > kural.son_uretilen_ay:
                    kural.son_uretilen_ay = ay
                    imlec_degisti = True
                ay = _sonraki_ay(ay)

        if uretilen_kayitlar or imlec_degisti:
            self.oturum.commit()
            for islem, _, _, _ in uretilen_kayitlar:
                self.oturum.refresh(islem)

        ciktilar = [
            IslemCiktisi(
                id=islem.id,
                hesap_id=islem.hesap_id,
                hesap_ad=hesap_ad,
                kategori_id=islem.kategori_id,
                kategori_ad=kategori_ad,
                tur=kategori_tur,  # type: ignore[arg-type]
                tutar_kurus=islem.tutar_kurus,
                tarih=islem.tarih,
                aciklama=islem.aciklama,
                ice_aktarma_id=islem.ice_aktarma_id,
                tekrarlayan_islem_id=islem.tekrarlayan_islem_id,
            )
            for islem, hesap_ad, kategori_ad, kategori_tur in uretilen_kayitlar
        ]

        return TekrarlayanUretimYaniti(
            hedef_ay=etkin_hedef_ay,
            uretilen_sayisi=len(ciktilar),
            islemler=ciktilar,
        )


def tekrarlayan_servis_getir(
    oturum: Annotated[Session, Depends(veritabani_oturumu)],
    kullanici: Annotated[Kullanici, Depends(mevcut_kullanici)],
) -> TekrarlayanIslemServisi:
    """İstek yapan kullanıcının kimliğine bağlı TekrarlayanIslemServisi örneği oluşturur."""
    return TekrarlayanIslemServisi(oturum=oturum, kullanici_id=kullanici.id)


@router.get("", response_model=list[TekrarlayanIslemCiktisi])
def tekrarlayanlari_listele(
    servis: Annotated[TekrarlayanIslemServisi, Depends(tekrarlayan_servis_getir)],
) -> list[TekrarlayanIslemCiktisi]:
    """Oturumdaki kullanıcının tekrarlayan işlem kurallarını listeler."""
    return servis.listele()


@router.post("", status_code=201, response_model=TekrarlayanIslemCiktisi)
def tekrarlayan_olustur(
    girdi: TekrarlayanIslemGirdisi,
    servis: Annotated[TekrarlayanIslemServisi, Depends(tekrarlayan_servis_getir)],
) -> TekrarlayanIslemCiktisi:
    """Yeni tekrarlayan işlem kuralı oluşturur."""
    return servis.olustur(girdi)


@router.post("/uret", response_model=TekrarlayanUretimYaniti)
def vadesi_gelen_tekrarlayanlari_uret(
    servis: Annotated[TekrarlayanIslemServisi, Depends(tekrarlayan_servis_getir)],
    ay: Annotated[str | None, Query()] = None,
) -> TekrarlayanUretimYaniti:
    """Vadesi gelmiş tekrarlayan işlemlerden eksik ayları otomatik üretir."""
    return servis.vadesi_gelenleri_uret(hedef_ay=ay)


@router.get("/{kural_id}", response_model=TekrarlayanIslemCiktisi)
def tekrarlayan_getir(
    kural_id: int,
    servis: Annotated[TekrarlayanIslemServisi, Depends(tekrarlayan_servis_getir)],
) -> TekrarlayanIslemCiktisi:
    """Kullanıcıya ait tek bir tekrarlayan işlem kuralını döndürür."""
    return servis.detay_getir(kural_id)


@router.put("/{kural_id}", response_model=TekrarlayanIslemCiktisi)
def tekrarlayan_guncelle(
    kural_id: int,
    girdi: TekrarlayanIslemGirdisi,
    servis: Annotated[TekrarlayanIslemServisi, Depends(tekrarlayan_servis_getir)],
) -> TekrarlayanIslemCiktisi:
    """Kullanıcıya ait tekrarlayan işlem kuralını günceller."""
    return servis.guncelle(kural_id, girdi)


@router.delete("/{kural_id}", status_code=204)
def tekrarlayan_sil(
    kural_id: int,
    servis: Annotated[TekrarlayanIslemServisi, Depends(tekrarlayan_servis_getir)],
) -> Response:
    """Kullanıcıya ait tekrarlayan işlem kuralını siler (üretilmiş işlemleri silmez)."""
    servis.sil(kural_id)
    return Response(status_code=204)
