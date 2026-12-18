import csv
import io
import re
from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import Field, StrictInt, field_validator
from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from .guvenlik import mevcut_kullanici
from .hesaplar import HesapServisi
from .kategoriler import KategoriServisi, KategoriTuru
from .modeller import Hesap, Islem, Kategori, Kullanici
from .semalar import CamelModel
from .veritabani import veritabani_oturumu

_ISO_TARIH_DESENI = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_CSV_FORMUL_ONEKLERI = ("=", "+", "-", "@", "\t", "\r")


def _csv_hucre_guvenli(deger: str) -> str:
    """Elektronik tablo uygulamalarında formül enjeksiyonunu önlemek için baştaki tetikleyicileri etkisizleştirir."""
    if deger.startswith(_CSV_FORMUL_ONEKLERI):
        return f"'{deger}"
    return deger


def _kurus_tr_metin(kurus: int) -> str:
    """Tam sayı kuruş tutarını Türkçe ondalık biçimine (ör. 125,50) çevirir."""
    return f"{kurus // 100},{kurus % 100:02d}"

router = APIRouter(prefix="/islemler", tags=["islemler"])


class IslemGirdisi(CamelModel):
    """İşlem oluşturma ve güncelleme için ortak doğrulama şeması."""

    hesap_id: StrictInt = Field(gt=0)
    kategori_id: StrictInt = Field(gt=0)
    tutar_kurus: StrictInt = Field(gt=0)
    tarih: date
    aciklama: str = Field(default="", max_length=500)

    @field_validator("tarih", mode="before")
    @classmethod
    def tarih_dogrula(cls, deger: object) -> date:
        if isinstance(deger, datetime):
            raise ValueError(
                "Tarih YYYY-AA-GG biçiminde geçerli bir takvim tarihi olmalıdır."
            )
        if isinstance(deger, date):
            return deger
        if not isinstance(deger, str) or not _ISO_TARIH_DESENI.match(deger):
            raise ValueError(
                "Tarih YYYY-AA-GG biçiminde geçerli bir takvim tarihi olmalıdır."
            )
        try:
            return date.fromisoformat(deger)
        except ValueError as hata:
            raise ValueError(
                "Tarih YYYY-AA-GG biçiminde geçerli bir takvim tarihi olmalıdır."
            ) from hata

    @field_validator("aciklama")
    @classmethod
    def aciklama_temizle(cls, deger: str) -> str:
        return deger.strip()


class IslemOlusturGirdisi(IslemGirdisi):
    """Yeni gelir veya gider işlemi oluşturma girdi şeması."""


class IslemGuncelleGirdisi(IslemGirdisi):
    """Mevcut gelir veya gider işlemini güncelleme girdi şeması."""


class IslemCiktisi(CamelModel):
    """Hesap ve kategori bilgileriyle zenginleştirilmiş işlem çıktı şeması."""

    id: int
    hesap_id: int
    hesap_ad: str
    kategori_id: int
    kategori_ad: str
    tur: KategoriTuru
    tutar_kurus: int
    tarih: date
    aciklama: str
    ice_aktarma_id: int | None = None


class IslemListeYaniti(CamelModel):
    """Sayfalanmış işlem listesi yanıt şeması."""

    ogeler: list[IslemCiktisi]
    toplam: int
    sayfa: int
    boyut: int
    toplam_sayfa: int


class IslemServisi:
    """Oturumdaki kullanıcının işlemlerini sahiplik ve erişim kurallarıyla yönetir."""

    def __init__(self, oturum: Session, kullanici_id: int) -> None:
        self.oturum = oturum
        self.kullanici_id = kullanici_id
        self.hesap_servisi = HesapServisi(oturum, kullanici_id)
        self.kategori_servisi = KategoriServisi(oturum, kullanici_id)

    def _detay_sorgusu(self):
        return (
            select(
                Islem,
                Hesap.ad.label("hesap_ad"),
                Kategori.ad.label("kategori_ad"),
                Kategori.tur.label("kategori_tur"),
            )
            .join(
                Hesap,
                and_(
                    Hesap.id == Islem.hesap_id,
                    Hesap.kullanici_id == Islem.kullanici_id,
                ),
            )
            .join(Kategori, Kategori.id == Islem.kategori_id)
            .where(Islem.kullanici_id == self.kullanici_id)
        )

    @staticmethod
    def _cikti_olustur(
        islem: Islem,
        hesap_ad: str,
        kategori_ad: str,
        kategori_tur: str,
    ) -> IslemCiktisi:
        return IslemCiktisi(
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
        )

    def _suzgec_kosullari(
        self,
        baslangic: date | None,
        bitis: date | None,
        hesap_id: int | None,
        kategori_id: int | None,
        tur: KategoriTuru | None,
    ) -> list:
        kosullar = [Islem.kullanici_id == self.kullanici_id]
        if baslangic is not None:
            kosullar.append(Islem.tarih >= baslangic)
        if bitis is not None:
            kosullar.append(Islem.tarih <= bitis)
        if hesap_id is not None:
            kosullar.append(Islem.hesap_id == hesap_id)
        if kategori_id is not None:
            kosullar.append(Islem.kategori_id == kategori_id)
        if tur is not None:
            kosullar.append(Kategori.tur == tur)
        return kosullar

    def _kayit_getir(self, islem_id: int) -> Islem:
        islem = self.oturum.scalar(
            select(Islem).where(
                Islem.id == islem_id,
                Islem.kullanici_id == self.kullanici_id,
            )
        )
        if islem is None:
            raise HTTPException(status_code=404, detail="İşlem bulunamadı.")
        return islem

    def listele(
        self,
        baslangic: date | None = None,
        bitis: date | None = None,
        hesap_id: int | None = None,
        kategori_id: int | None = None,
        tur: KategoriTuru | None = None,
        sayfa: int = 1,
        boyut: int = 20,
    ) -> IslemListeYaniti:
        if baslangic is not None and bitis is not None and baslangic > bitis:
            raise HTTPException(
                status_code=422,
                detail="Başlangıç tarihi bitiş tarihinden büyük olamaz.",
            )

        kosullar = self._suzgec_kosullari(
            baslangic=baslangic,
            bitis=bitis,
            hesap_id=hesap_id,
            kategori_id=kategori_id,
            tur=tur,
        )

        sayim_sorgusu = select(func.count(Islem.id))
        if tur is not None:
            sayim_sorgusu = sayim_sorgusu.join(
                Kategori, Kategori.id == Islem.kategori_id
            )
        toplam = self.oturum.scalar(sayim_sorgusu.where(*kosullar)) or 0

        satirlar = self.oturum.execute(
            self._detay_sorgusu()
            .where(*kosullar)
            .order_by(Islem.tarih.desc(), Islem.id.desc())
            .offset((sayfa - 1) * boyut)
            .limit(boyut)
        ).all()

        ogeler = [
            self._cikti_olustur(islem, hesap_ad, kategori_ad, kategori_tur)
            for islem, hesap_ad, kategori_ad, kategori_tur in satirlar
        ]
        toplam_sayfa = (toplam + boyut - 1) // boyut
        return IslemListeYaniti(
            ogeler=ogeler,
            toplam=toplam,
            sayfa=sayfa,
            boyut=boyut,
            toplam_sayfa=toplam_sayfa,
        )

    def detay_getir(self, islem_id: int) -> IslemCiktisi:
        satir = self.oturum.execute(
            self._detay_sorgusu().where(Islem.id == islem_id)
        ).one_or_none()
        if satir is None:
            raise HTTPException(status_code=404, detail="İşlem bulunamadı.")
        islem, hesap_ad, kategori_ad, kategori_tur = satir
        return self._cikti_olustur(islem, hesap_ad, kategori_ad, kategori_tur)

    def olustur(self, girdi: IslemOlusturGirdisi) -> IslemCiktisi:
        hesap = self.hesap_servisi.getir(girdi.hesap_id)
        kategori = self.kategori_servisi.erisilebilir_getir(girdi.kategori_id)

        islem = Islem(
            kullanici_id=self.kullanici_id,
            hesap_id=hesap.id,
            kategori_id=kategori.id,
            tutar_kurus=girdi.tutar_kurus,
            tarih=girdi.tarih,
            aciklama=girdi.aciklama,
        )
        self.oturum.add(islem)
        self.oturum.commit()
        self.oturum.refresh(islem)
        return self._cikti_olustur(islem, hesap.ad, kategori.ad, kategori.tur)

    def guncelle(self, islem_id: int, girdi: IslemGuncelleGirdisi) -> IslemCiktisi:
        islem = self._kayit_getir(islem_id)
        hesap = self.hesap_servisi.getir(girdi.hesap_id)
        kategori = self.kategori_servisi.erisilebilir_getir(girdi.kategori_id)

        islem.hesap_id = hesap.id
        islem.kategori_id = kategori.id
        islem.tutar_kurus = girdi.tutar_kurus
        islem.tarih = girdi.tarih
        islem.aciklama = girdi.aciklama
        self.oturum.commit()
        return self._cikti_olustur(islem, hesap.ad, kategori.ad, kategori.tur)

    def sil(self, islem_id: int) -> None:
        islem = self._kayit_getir(islem_id)
        self.oturum.delete(islem)
        self.oturum.commit()

    def disa_aktar_csv(
        self,
        baslangic: date | None = None,
        bitis: date | None = None,
        hesap_id: int | None = None,
        kategori_id: int | None = None,
        tur: KategoriTuru | None = None,
    ) -> str:
        """Seçili süzgeçlere uyan işlemleri UTF-8 BOM'lu CSV metni olarak döndürür."""
        if baslangic is not None and bitis is not None and baslangic > bitis:
            raise HTTPException(
                status_code=422,
                detail="Başlangıç tarihi bitiş tarihinden büyük olamaz.",
            )

        kosullar = self._suzgec_kosullari(
            baslangic=baslangic,
            bitis=bitis,
            hesap_id=hesap_id,
            kategori_id=kategori_id,
            tur=tur,
        )
        satirlar = self.oturum.execute(
            self._detay_sorgusu()
            .where(*kosullar)
            .order_by(Islem.tarih.desc(), Islem.id.desc())
        ).all()

        tampon = io.StringIO(newline="")
        yazici = csv.writer(tampon)
        yazici.writerow(["tarih", "tur", "tutar", "kategori", "hesap", "aciklama"])
        for islem, hesap_ad, kategori_ad, kategori_tur in satirlar:
            yazici.writerow(
                [
                    islem.tarih.isoformat(),
                    kategori_tur,
                    _kurus_tr_metin(islem.tutar_kurus),
                    _csv_hucre_guvenli(kategori_ad),
                    _csv_hucre_guvenli(hesap_ad),
                    _csv_hucre_guvenli(islem.aciklama),
                ]
            )
        return "\ufeff" + tampon.getvalue()


def islem_servisi_getir(
    oturum: Annotated[Session, Depends(veritabani_oturumu)],
    kullanici: Annotated[Kullanici, Depends(mevcut_kullanici)],
) -> IslemServisi:
    """İstek yapan kullanıcının kimliğine bağlı IslemServisi örneği oluşturur."""
    return IslemServisi(oturum=oturum, kullanici_id=kullanici.id)


@router.get("", response_model=IslemListeYaniti)
def islemleri_listele(
    servis: Annotated[IslemServisi, Depends(islem_servisi_getir)],
    baslangic: Annotated[date | None, Query()] = None,
    bitis: Annotated[date | None, Query()] = None,
    hesap_id: Annotated[int | None, Query(alias="hesapId", gt=0)] = None,
    kategori_id: Annotated[int | None, Query(alias="kategoriId", gt=0)] = None,
    tur: Annotated[KategoriTuru | None, Query()] = None,
    sayfa: Annotated[int, Query(ge=1)] = 1,
    boyut: Annotated[int, Query(ge=1, le=100)] = 20,
) -> IslemListeYaniti:
    """Oturumdaki kullanıcının işlemlerini tarih sırasıyla ve süzgeçlerle listeler."""
    from .tekrarlayan import TekrarlayanIslemServisi

    TekrarlayanIslemServisi(servis.oturum, servis.kullanici_id).vadesi_gelenleri_uret()
    return servis.listele(
        baslangic=baslangic,
        bitis=bitis,
        hesap_id=hesap_id,
        kategori_id=kategori_id,
        tur=tur,
        sayfa=sayfa,
        boyut=boyut,
    )


@router.post("", status_code=201, response_model=IslemCiktisi)
def islem_olustur(
    girdi: IslemOlusturGirdisi,
    servis: Annotated[IslemServisi, Depends(islem_servisi_getir)],
) -> IslemCiktisi:
    """Kullanıcının erişebildiği hesap ve kategoriyle yeni işlem kaydeder."""
    return servis.olustur(girdi)


@router.get("/disa-aktar")
def islemleri_disa_aktar_csv(
    servis: Annotated[IslemServisi, Depends(islem_servisi_getir)],
    baslangic: Annotated[date | None, Query()] = None,
    bitis: Annotated[date | None, Query()] = None,
    hesap_id: Annotated[int | None, Query(alias="hesapId", gt=0)] = None,
    kategori_id: Annotated[int | None, Query(alias="kategoriId", gt=0)] = None,
    tur: Annotated[KategoriTuru | None, Query()] = None,
) -> Response:
    """Süzülen işlemleri CSV dosyası (text/csv) olarak dışa aktarır."""
    csv_metni = servis.disa_aktar_csv(
        baslangic=baslangic,
        bitis=bitis,
        hesap_id=hesap_id,
        kategori_id=kategori_id,
        tur=tur,
    )
    return Response(
        content=csv_metni,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="budgie-islemler.csv"'},
    )


@router.get("/{islem_id}", response_model=IslemCiktisi)
def islem_getir(
    islem_id: int,
    servis: Annotated[IslemServisi, Depends(islem_servisi_getir)],
) -> IslemCiktisi:
    """Kullanıcıya ait tek bir işlemin ayrıntılarını döndürür."""
    return servis.detay_getir(islem_id)


@router.put("/{islem_id}", response_model=IslemCiktisi)
def islem_guncelle(
    islem_id: int,
    girdi: IslemGuncelleGirdisi,
    servis: Annotated[IslemServisi, Depends(islem_servisi_getir)],
) -> IslemCiktisi:
    """Kullanıcıya ait mevcut bir işlemi günceller."""
    return servis.guncelle(islem_id, girdi)


@router.delete("/{islem_id}", status_code=204)
def islem_sil(
    islem_id: int,
    servis: Annotated[IslemServisi, Depends(islem_servisi_getir)],
) -> Response:
    """Kullanıcıya ait işlemi siler."""
    servis.sil(islem_id)
    return Response(status_code=204)
