from datetime import UTC, date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from .dokum_ayristirici import (
    AZAMI_DOSYA_BOYUTU,
    AyristirilanSatir,
    DokumHatasi,
    dokum_ayristir,
    metin_normallestir,
)
from .guvenlik import mevcut_kullanici
from .hesaplar import HesapServisi
from .kategoriler import KategoriServisi, KategoriTuru
from .modeller import Hesap, IceAktarma, Islem, Kategori, Kullanici
from .semalar import CamelModel
from .veritabani import veritabani_oturumu

router = APIRouter(prefix="/hesaplar", tags=["ice-aktarma"])

_GIDER_KATEGORI_KURALLARI: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "market",
        ("market", "a101", "bim", "migros", "carrefour", "sok ", "manav", "bakkal"),
    ),
    (
        "yeme icme",
        (
            "yemek",
            "kafe",
            "cafe",
            "kahve",
            "pizza",
            "burger",
            "restoran",
            "lokanta",
            "yemeksepeti",
        ),
    ),
    (
        "ulasim",
        (
            "kart dolum",
            "ulasim",
            "otobus",
            "metro",
            "taksi",
            "akbil",
            "benzin",
            "akaryakit",
        ),
    ),
    ("kira", ("kira", "yurt ucreti", "yurt", "aidat")),
    (
        "fatura",
        (
            "fatura",
            "elektrik",
            "dogalgaz",
            "internet",
            "telefon",
            "spotify",
            "netflix",
            "abonelik",
            "masraf tahsilati",
            "mkk masrafi",
            "vergi tahsilati",
            "kambiyo",
        ),
    ),
    ("saglik", ("eczane", "hastane", "saglik", "doktor", "klinik", "ilac")),
)

_GELIR_KATEGORI_KURALLARI: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("burs", ("burs", "kyk")),
    ("maas", ("maas",)),
    ("ek gelir", ("harclik", "aile destegi", "freelance", "iade", "satis")),
)


class DokumSatirOnizleme(CamelModel):
    """Önizleme tablosunda gösterilen tekil ayrıştırılmış döküm satırı."""

    satir_no: int
    tarih: date
    tur: KategoriTuru
    tutar_kurus: int
    aciklama: str
    kategori_id: int
    kategori_ad: str
    mukerrer: bool


class DokumOnizlemeYaniti(CamelModel):
    """Döküm dosyası önizleme özeti ve satır listesi."""

    dosya_adi: str
    bicim: Literal["csv", "xlsx"]
    sablon: Literal["vakifbank", "genel"]
    toplam_satir: int
    yeni_satir_sayisi: int
    atlanan_mukerrer_sayisi: int
    toplam_gelir_kurus: int
    toplam_gider_kurus: int
    satirlar: list[DokumSatirOnizleme]


class DokumAktarmaYaniti(CamelModel):
    """Tamamlanan banka hesap dökümü aktarım özeti."""

    aktarma_id: int
    hesap_id: int
    dosya_adi: str
    bicim: Literal["csv", "xlsx"]
    sablon: Literal["vakifbank", "genel"]
    eklenen_sayisi: int
    atlanan_mukerrer_sayisi: int
    toplam_gelir_kurus: int
    toplam_gider_kurus: int
    guncel_hesap_kurus: int


class IceAktarmaOzetCiktisi(CamelModel):
    """Banka profiline daha önce yüklenmiş dökümlerin geçmiş özeti."""

    id: int
    hesap_id: int
    dosya_adi: str
    bicim: Literal["csv", "xlsx"]
    durum: Literal["tamamlandi", "hatali"]
    islem_sayisi: int
    olusturulma_zamani: datetime


class IceAktarmaServisi:
    """Banka hesap dökümlerini doğrulayan, önizleyen ve kalıcı işlemlere dönüştüren servis."""

    def __init__(self, oturum: Session, kullanici_id: int) -> None:
        self.oturum = oturum
        self.kullanici_id = kullanici_id
        self.hesap_servisi = HesapServisi(oturum, kullanici_id)
        self.kategori_servisi = KategoriServisi(oturum, kullanici_id)

    def _banka_hesabi_getir(self, hesap_id: int) -> Hesap:
        hesap = self.hesap_servisi.getir(hesap_id)
        if hesap.tur != "banka":
            raise HTTPException(
                status_code=422,
                detail="Hesap dökümü yalnızca banka hesabı profillerine yüklenebilir.",
            )
        return hesap

    def _varsayilan_kategori_dogrula(
        self,
        kategori_id: int | None,
        beklenen_tur: KategoriTuru,
        gerekli: bool,
    ) -> Kategori | None:
        if kategori_id is None:
            if gerekli:
                tur_adi = "gelir" if beklenen_tur == "gelir" else "gider"
                raise HTTPException(
                    status_code=422,
                    detail=f"Dökümde {tur_adi} satırları bulunduğu için varsayılan {tur_adi} kategorisi seçilmelidir.",
                )
            return None

        kategori = self.kategori_servisi.erisilebilir_getir(kategori_id)
        if kategori.tur != beklenen_tur:
            raise HTTPException(
                status_code=422,
                detail=f"Seçilen kategori '{beklenen_tur}' türünde olmalıdır.",
            )
        return kategori

    def _ayni_dosya_kontrolu(self, hesap_id: int, dosya_sha256: str) -> None:
        mevcut = self.oturum.scalar(
            select(IceAktarma).where(
                IceAktarma.hesap_id == hesap_id,
                IceAktarma.kullanici_id == self.kullanici_id,
                IceAktarma.dosya_sha256 == dosya_sha256,
                IceAktarma.durum == "tamamlandi",
            )
        )
        if mevcut is not None:
            raise HTTPException(
                status_code=409,
                detail="Bu hesap dökümü bu banka profiline daha önce yüklenmiş.",
            )

    def _erisilebilir_kategori_haritasi(self) -> dict[tuple[str, str], Kategori]:
        kategoriler = self.oturum.scalars(
            select(Kategori)
            .where(
                or_(
                    Kategori.kullanici_id.is_(None),
                    Kategori.kullanici_id == self.kullanici_id,
                )
            )
            .order_by(Kategori.kullanici_id.is_(None).asc(), Kategori.id.asc())
        ).all()

        harita: dict[tuple[str, str], Kategori] = {}
        for kat in kategoriler:
            anahtar = (kat.tur, metin_normallestir(kat.ad))
            if anahtar not in harita:
                harita[anahtar] = kat
        return harita

    @staticmethod
    def _otomatik_kategori_sec(
        satir: AyristirilanSatir,
        varsayilan_kategori: Kategori,
        kategori_haritasi: dict[tuple[str, str], Kategori],
        otomatik_esle: bool,
    ) -> Kategori:
        if not otomatik_esle:
            return varsayilan_kategori

        arama_metni = metin_normallestir(f"{satir.islem_tipi} {satir.aciklama}")
        kurallar = (
            _GELIR_KATEGORI_KURALLARI
            if satir.tur == "gelir"
            else _GIDER_KATEGORI_KURALLARI
        )
        for hedef_ad, anahtar_kelimeler in kurallar:
            if any(kelime in arama_metni for kelime in anahtar_kelimeler):
                eslesen = kategori_haritasi.get((satir.tur, hedef_ad))
                if eslesen is not None:
                    return eslesen

        return varsayilan_kategori

    def _hazirla(
        self,
        hesap_id: int,
        dosya_adi: str,
        icerik: bytes,
        gelir_kategori_id: int | None,
        gider_kategori_id: int | None,
        otomatik_esle: bool,
    ) -> tuple[
        Hesap,
        Literal["csv", "xlsx"],
        Literal["vakifbank", "genel"],
        str,
        list[tuple[AyristirilanSatir, Kategori, bool]],
    ]:
        hesap = self._banka_hesabi_getir(hesap_id)

        try:
            ayristirma = dokum_ayristir(dosya_adi, icerik)
        except DokumHatasi as hata:
            raise HTTPException(status_code=422, detail=hata.mesaj) from hata

        self._ayni_dosya_kontrolu(hesap.id, ayristirma.dosya_sha256)

        gelir_var = any(s.tur == "gelir" for s in ayristirma.satirlar)
        gider_var = any(s.tur == "gider" for s in ayristirma.satirlar)

        varsayilan_gelir = self._varsayilan_kategori_dogrula(
            gelir_kategori_id, "gelir", gerekli=gelir_var
        )
        varsayilan_gider = self._varsayilan_kategori_dogrula(
            gider_kategori_id, "gider", gerekli=gider_var
        )

        mevcut_parmak_izleri = set(
            self.oturum.scalars(
                select(Islem.satir_parmak_izi).where(
                    Islem.hesap_id == hesap.id,
                    Islem.kullanici_id == self.kullanici_id,
                    Islem.satir_parmak_izi.is_not(None),
                )
            ).all()
        )
        kategori_haritasi = self._erisilebilir_kategori_haritasi() if otomatik_esle else {}

        planlananlar: list[tuple[AyristirilanSatir, Kategori, bool]] = []
        for satir in ayristirma.satirlar:
            varsayilan = (
                varsayilan_gelir if satir.tur == "gelir" else varsayilan_gider
            )
            assert varsayilan is not None
            secilen_kategori = self._otomatik_kategori_sec(
                satir=satir,
                varsayilan_kategori=varsayilan,
                kategori_haritasi=kategori_haritasi,
                otomatik_esle=otomatik_esle,
            )
            mukerrer = satir.satir_parmak_izi in mevcut_parmak_izleri
            planlananlar.append((satir, secilen_kategori, mukerrer))

        return (
            hesap,
            ayristirma.bicim,
            ayristirma.sablon,
            ayristirma.dosya_sha256,
            planlananlar,
        )

    def onizle(
        self,
        hesap_id: int,
        dosya_adi: str,
        icerik: bytes,
        gelir_kategori_id: int | None,
        gider_kategori_id: int | None,
        otomatik_esle: bool = True,
    ) -> DokumOnizlemeYaniti:
        _, bicim, sablon, _, planlananlar = self._hazirla(
            hesap_id=hesap_id,
            dosya_adi=dosya_adi,
            icerik=icerik,
            gelir_kategori_id=gelir_kategori_id,
            gider_kategori_id=gider_kategori_id,
            otomatik_esle=otomatik_esle,
        )

        onizleme_satirlari = [
            DokumSatirOnizleme(
                satir_no=satir.satir_no,
                tarih=satir.tarih,
                tur=satir.tur,
                tutar_kurus=satir.tutar_kurus,
                aciklama=satir.aciklama,
                kategori_id=kategori.id,
                kategori_ad=kategori.ad,
                mukerrer=mukerrer,
            )
            for satir, kategori, mukerrer in planlananlar
        ]

        yeni_satirlar = [s for s in onizleme_satirlari if not s.mukerrer]
        toplam_gelir = sum(s.tutar_kurus for s in yeni_satirlar if s.tur == "gelir")
        toplam_gider = sum(s.tutar_kurus for s in yeni_satirlar if s.tur == "gider")

        return DokumOnizlemeYaniti(
            dosya_adi=dosya_adi,
            bicim=bicim,
            sablon=sablon,
            toplam_satir=len(onizleme_satirlari),
            yeni_satir_sayisi=len(yeni_satirlar),
            atlanan_mukerrer_sayisi=len(onizleme_satirlari) - len(yeni_satirlar),
            toplam_gelir_kurus=toplam_gelir,
            toplam_gider_kurus=toplam_gider,
            satirlar=onizleme_satirlari,
        )

    def aktar(
        self,
        hesap_id: int,
        dosya_adi: str,
        icerik: bytes,
        gelir_kategori_id: int | None,
        gider_kategori_id: int | None,
        otomatik_esle: bool = True,
    ) -> DokumAktarmaYaniti:
        hesap, bicim, sablon, dosya_sha256, planlananlar = self._hazirla(
            hesap_id=hesap_id,
            dosya_adi=dosya_adi,
            icerik=icerik,
            gelir_kategori_id=gelir_kategori_id,
            gider_kategori_id=gider_kategori_id,
            otomatik_esle=otomatik_esle,
        )

        aktarma = IceAktarma(
            hesap_id=hesap.id,
            kullanici_id=self.kullanici_id,
            dosya_adi=dosya_adi[:255],
            dosya_sha256=dosya_sha256,
            bicim=bicim,
            durum="tamamlandi",
            olusturulma_zamani=datetime.now(UTC).replace(tzinfo=None),
        )
        self.oturum.add(aktarma)
        self.oturum.flush()

        eklenen_sayisi = 0
        atlanan_sayisi = 0
        toplam_gelir = 0
        toplam_gider = 0

        for satir, kategori, mukerrer in planlananlar:
            if mukerrer:
                atlanan_sayisi += 1
                continue

            self.oturum.add(
                Islem(
                    kullanici_id=self.kullanici_id,
                    hesap_id=hesap.id,
                    kategori_id=kategori.id,
                    ice_aktarma_id=aktarma.id,
                    satir_parmak_izi=satir.satir_parmak_izi,
                    tutar_kurus=satir.tutar_kurus,
                    tarih=satir.tarih,
                    aciklama=satir.aciklama,
                )
            )
            eklenen_sayisi += 1
            if satir.tur == "gelir":
                toplam_gelir += satir.tutar_kurus
            else:
                toplam_gider += satir.tutar_kurus

        self.oturum.commit()
        guncel_hesap = self.hesap_servisi.detay_getir(hesap.id)

        return DokumAktarmaYaniti(
            aktarma_id=aktarma.id,
            hesap_id=hesap.id,
            dosya_adi=aktarma.dosya_adi,
            bicim=bicim,
            sablon=sablon,
            eklenen_sayisi=eklenen_sayisi,
            atlanan_mukerrer_sayisi=atlanan_sayisi,
            toplam_gelir_kurus=toplam_gelir,
            toplam_gider_kurus=toplam_gider,
            guncel_hesap_kurus=guncel_hesap.guncel_kurus,
        )

    def gecmis_listele(self, hesap_id: int) -> list[IceAktarmaOzetCiktisi]:
        hesap = self._banka_hesabi_getir(hesap_id)
        satirlar = self.oturum.execute(
            select(IceAktarma, func.count(Islem.id))
            .outerjoin(Islem, Islem.ice_aktarma_id == IceAktarma.id)
            .where(
                IceAktarma.hesap_id == hesap.id,
                IceAktarma.kullanici_id == self.kullanici_id,
            )
            .group_by(IceAktarma.id)
            .order_by(IceAktarma.id.desc())
        ).all()

        return [
            IceAktarmaOzetCiktisi(
                id=aktarma.id,
                hesap_id=aktarma.hesap_id,
                dosya_adi=aktarma.dosya_adi,
                bicim=aktarma.bicim,  # type: ignore[arg-type]
                durum=aktarma.durum,  # type: ignore[arg-type]
                islem_sayisi=int(islem_sayisi),
                olusturulma_zamani=aktarma.olusturulma_zamani,
            )
            for aktarma, islem_sayisi in satirlar
        ]


def ice_aktarma_servisi_getir(
    oturum: Annotated[Session, Depends(veritabani_oturumu)],
    kullanici: Annotated[Kullanici, Depends(mevcut_kullanici)],
) -> IceAktarmaServisi:
    """İstek yapan kullanıcının kimliğine bağlı IceAktarmaServisi örneği oluşturur."""
    return IceAktarmaServisi(oturum=oturum, kullanici_id=kullanici.id)


@router.get("/{hesap_id}/dokumler", response_model=list[IceAktarmaOzetCiktisi])
def dokum_gecmisini_listele(
    hesap_id: int,
    servis: Annotated[IceAktarmaServisi, Depends(ice_aktarma_servisi_getir)],
) -> list[IceAktarmaOzetCiktisi]:
    """Seçili banka hesabı profiline yüklenmiş hesap dökümlerini listeler."""
    return servis.gecmis_listele(hesap_id)


@router.post("/{hesap_id}/dokumler/onizle", response_model=DokumOnizlemeYaniti)
async def dokum_onizle(
    hesap_id: int,
    servis: Annotated[IceAktarmaServisi, Depends(ice_aktarma_servisi_getir)],
    dosya: Annotated[UploadFile, File(...)],
    gelir_kategori_id: Annotated[int | None, Form(alias="gelirKategoriId")] = None,
    gider_kategori_id: Annotated[int | None, Form(alias="giderKategoriId")] = None,
    otomatik_esle: Annotated[bool, Form(alias="otomatikEsle")] = True,
) -> DokumOnizlemeYaniti:
    """Banka dökümünü veritabanına yazmadan ayrıştırıp önizleme döndürür."""
    icerik = await dosya.read(AZAMI_DOSYA_BOYUTU + 1)
    return servis.onizle(
        hesap_id=hesap_id,
        dosya_adi=dosya.filename or "",
        icerik=icerik,
        gelir_kategori_id=gelir_kategori_id,
        gider_kategori_id=gider_kategori_id,
        otomatik_esle=otomatik_esle,
    )


@router.post("/{hesap_id}/dokumler", status_code=201, response_model=DokumAktarmaYaniti)
async def dokum_aktar(
    hesap_id: int,
    servis: Annotated[IceAktarmaServisi, Depends(ice_aktarma_servisi_getir)],
    dosya: Annotated[UploadFile, File(...)],
    gelir_kategori_id: Annotated[int | None, Form(alias="gelirKategoriId")] = None,
    gider_kategori_id: Annotated[int | None, Form(alias="giderKategoriId")] = None,
    otomatik_esle: Annotated[bool, Form(alias="otomatikEsle")] = True,
) -> DokumAktarmaYaniti:
    """Banka dökümündeki işlemleri doğrular ve seçili banka profiline kaydeder."""
    icerik = await dosya.read(AZAMI_DOSYA_BOYUTU + 1)
    return servis.aktar(
        hesap_id=hesap_id,
        dosya_adi=dosya.filename or "",
        icerik=icerik,
        gelir_kategori_id=gelir_kategori_id,
        gider_kategori_id=gider_kategori_id,
        otomatik_esle=otomatik_esle,
    )
