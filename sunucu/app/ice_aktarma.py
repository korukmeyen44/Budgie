import json
import re
from datetime import UTC, date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import Field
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
from .modeller import Hesap, IceAktarma, Islem, Kategori, Kullanici, TekrarlayanIslem
from .semalar import CamelModel
from .veritabani import veritabani_oturumu

router = APIRouter(prefix="/hesaplar", tags=["ice-aktarma"])

EslesmeNedeni = Literal["tutar_ve_aciklama", "tutar", "aciklama"]

_ESLESME_ETKISIZ_KELIMELER = frozenset(
    {
        "odeme",
        "odemesi",
        "havale",
        "eft",
        "fast",
        "gelir",
        "gider",
        "aylik",
        "islem",
        "tutar",
        "transfer",
        "hesap",
        "banka",
        "para",
        "try",
        "ucret",
        "ucreti",
        "tahsilat",
        "tahsilati",
    }
)


def _anlamli_kelimeler(metin: str) -> set[str]:
    norm = metin_normallestir(metin)
    return {
        kelime
        for kelime in re.findall(r"[a-z0-9]+", norm)
        if len(kelime) >= 3 and kelime not in _ESLESME_ETKISIZ_KELIMELER
    }


def _eslesmeleri_coz(ham_eslesmeler: str | None) -> dict[int, int]:
    if ham_eslesmeler is None or not ham_eslesmeler.strip():
        return {}
    try:
        veri = json.loads(ham_eslesmeler)
    except json.JSONDecodeError as hata:
        raise HTTPException(
            status_code=422,
            detail="Eşleşme seçimleri geçerli JSON biçiminde olmalıdır.",
        ) from hata
    if not isinstance(veri, dict):
        raise HTTPException(
            status_code=422,
            detail="Eşleşme seçimleri nesne ({satirNo: tekrarlayanId}) biçiminde olmalıdır.",
        )
    sonuc: dict[int, int] = {}
    for anahtar, deger in veri.items():
        try:
            satir_no = int(anahtar)
            if isinstance(deger, bool) or not isinstance(deger, int) or satir_no <= 0 or deger <= 0:
                raise ValueError
        except (TypeError, ValueError) as hata:
            raise HTTPException(
                status_code=422,
                detail="Eşleşme anahtar ve değerleri pozitif tam sayı olmalıdır.",
            ) from hata
        sonuc[satir_no] = deger
    return sonuc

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


class TekrarlayanAday(CamelModel):
    """Döküm satırıyla tutar veya açıklama üzerinden çakışan tekrarlayan işlem adayı."""

    tekrarlayan_id: int
    aciklama: str
    kategori_ad: str
    hesap_id: int
    hesap_ad: str
    tutar_kurus: int
    gun: int
    eslesme_nedeni: EslesmeNedeni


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
    tekrarlayan_adaylari: list[TekrarlayanAday] = Field(default_factory=list)


class DokumOnizlemeYaniti(CamelModel):
    """Döküm dosyası önizleme özeti ve satır listesi."""

    dosya_adi: str
    bicim: Literal["csv", "xlsx"]
    sablon: Literal["vakifbank", "genel"]
    toplam_satir: int
    yeni_satir_sayisi: int
    atlanan_mukerrer_sayisi: int
    tekrarlayan_uyari_sayisi: int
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
    eslenen_sayisi: int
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

    def _tekrarlayan_kurallari_getir(self) -> list[tuple[TekrarlayanIslem, str, str, str]]:
        return list(
            self.oturum.execute(
                select(
                    TekrarlayanIslem,
                    Hesap.ad.label("hesap_ad"),
                    Kategori.ad.label("kategori_ad"),
                    Kategori.tur.label("kategori_tur"),
                )
                .join(Hesap, Hesap.id == TekrarlayanIslem.hesap_id)
                .join(Kategori, Kategori.id == TekrarlayanIslem.kategori_id)
                .where(
                    TekrarlayanIslem.kullanici_id == self.kullanici_id,
                    or_(
                        TekrarlayanIslem.etkin.is_(True),
                        TekrarlayanIslem.son_uretilen_ay.is_not(None),
                    ),
                )
                .order_by(TekrarlayanIslem.id.asc())
            ).all()
        )

    @staticmethod
    def _satir_tekrarlayan_adaylari(
        satir: AyristirilanSatir,
        kurallar: list[tuple[TekrarlayanIslem, str, str, str]],
        hedef_hesap_id: int,
    ) -> list[TekrarlayanAday]:
        satir_norm = metin_normallestir(satir.aciklama)
        satir_kelimeleri = set(re.findall(r"[a-z0-9]+", satir_norm))
        bulunanlar: list[tuple[int, int, int, TekrarlayanAday]] = []

        for kural, hesap_ad, kategori_ad, kategori_tur in kurallar:
            if kategori_tur != satir.tur:
                continue

            tutar_eslesti = satir.tutar_kurus == kural.tutar_kurus
            kural_kelimeleri = _anlamli_kelimeler(kural.aciklama) | _anlamli_kelimeler(kategori_ad)
            aciklama_eslesti = bool(satir_norm) and any(
                (kelime in satir_kelimeleri) or (len(kelime) >= 4 and kelime in satir_norm)
                for kelime in kural_kelimeleri
            )

            if tutar_eslesti and aciklama_eslesti:
                neden: EslesmeNedeni = "tutar_ve_aciklama"
                oncelik = 0
            elif tutar_eslesti:
                neden = "tutar"
                oncelik = 1
            elif aciklama_eslesti:
                neden = "aciklama"
                oncelik = 2
            else:
                continue

            bulunanlar.append(
                (
                    oncelik,
                    0 if kural.hesap_id == hedef_hesap_id else 1,
                    kural.id,
                    TekrarlayanAday(
                        tekrarlayan_id=kural.id,
                        aciklama=kural.aciklama,
                        kategori_ad=kategori_ad,
                        hesap_id=kural.hesap_id,
                        hesap_ad=hesap_ad,
                        tutar_kurus=kural.tutar_kurus,
                        gun=kural.gun,
                        eslesme_nedeni=neden,
                    ),
                )
            )

        bulunanlar.sort(key=lambda oge: (oge[0], oge[1], oge[2]))
        return [oge[3] for oge in bulunanlar]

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
        list[tuple[AyristirilanSatir, Kategori, bool, list[TekrarlayanAday]]],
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
        tekrarlayan_kurallari = self._tekrarlayan_kurallari_getir()

        planlananlar: list[tuple[AyristirilanSatir, Kategori, bool, list[TekrarlayanAday]]] = []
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
            adaylar = (
                []
                if mukerrer
                else self._satir_tekrarlayan_adaylari(satir, tekrarlayan_kurallari, hesap.id)
            )
            planlananlar.append((satir, secilen_kategori, mukerrer, adaylar))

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
                tekrarlayan_adaylari=adaylar,
            )
            for satir, kategori, mukerrer, adaylar in planlananlar
        ]

        yeni_satirlar = [s for s in onizleme_satirlari if not s.mukerrer]
        toplam_gelir = sum(s.tutar_kurus for s in yeni_satirlar if s.tur == "gelir")
        toplam_gider = sum(s.tutar_kurus for s in yeni_satirlar if s.tur == "gider")
        uyari_sayisi = sum(1 for s in onizleme_satirlari if s.tekrarlayan_adaylari)

        return DokumOnizlemeYaniti(
            dosya_adi=dosya_adi,
            bicim=bicim,
            sablon=sablon,
            toplam_satir=len(onizleme_satirlari),
            yeni_satir_sayisi=len(yeni_satirlar),
            atlanan_mukerrer_sayisi=len(onizleme_satirlari) - len(yeni_satirlar),
            tekrarlayan_uyari_sayisi=uyari_sayisi,
            toplam_gelir_kurus=toplam_gelir,
            toplam_gider_kurus=toplam_gider,
            satirlar=onizleme_satirlari,
        )

    def _eslesme_haritasini_dogrula(
        self,
        eslesmeler: dict[int, int],
        planlananlar: list[tuple[AyristirilanSatir, Kategori, bool, list[TekrarlayanAday]]],
    ) -> dict[int, int]:
        if not eslesmeler:
            return {}

        satir_haritasi = {satir.satir_no: (satir, mukerrer) for satir, _, mukerrer, _ in planlananlar}
        kural_idler = set(eslesmeler.values())
        kural_satirlari = self.oturum.execute(
            select(TekrarlayanIslem.id, Kategori.tur)
            .join(Kategori, Kategori.id == TekrarlayanIslem.kategori_id)
            .where(
                TekrarlayanIslem.kullanici_id == self.kullanici_id,
                TekrarlayanIslem.id.in_(kural_idler),
            )
        ).all()
        kural_turleri = {kural_id: kural_tur for kural_id, kural_tur in kural_satirlari}

        dogrulanmis: dict[int, int] = {}
        for satir_no, kural_id in eslesmeler.items():
            hedef = satir_haritasi.get(satir_no)
            if hedef is None:
                continue
            satir, mukerrer = hedef
            if mukerrer:
                continue
            kural_tur = kural_turleri.get(kural_id)
            if kural_tur is None:
                raise HTTPException(
                    status_code=404,
                    detail="Eşleştirilmek istenen tekrarlayan işlem kuralı bulunamadı.",
                )
            if kural_tur != satir.tur:
                raise HTTPException(
                    status_code=422,
                    detail="Döküm satırı yalnızca aynı türdeki (gelir/gider) bir tekrarlayan kuralla eşleştirilebilir.",
                )
            dogrulanmis[satir_no] = kural_id
        return dogrulanmis

    def aktar(
        self,
        hesap_id: int,
        dosya_adi: str,
        icerik: bytes,
        gelir_kategori_id: int | None,
        gider_kategori_id: int | None,
        otomatik_esle: bool = True,
        eslesmeler: dict[int, int] | None = None,
        uyarilari_onayla: bool = False,
    ) -> DokumAktarmaYaniti:
        hesap, bicim, sablon, dosya_sha256, planlananlar = self._hazirla(
            hesap_id=hesap_id,
            dosya_adi=dosya_adi,
            icerik=icerik,
            gelir_kategori_id=gelir_kategori_id,
            gider_kategori_id=gider_kategori_id,
            otomatik_esle=otomatik_esle,
        )

        eslesme_haritasi = self._eslesme_haritasini_dogrula(eslesmeler or {}, planlananlar)

        uyari_var = any(adaylar for _, _, mukerrer, adaylar in planlananlar if not mukerrer)
        if uyari_var and not uyarilari_onayla:
            raise HTTPException(
                status_code=409,
                detail="Dökümde tekrarlayan işlemlerinizle çakışabilecek satırlar bulundu. Lütfen önce önizleyip eşleştirme seçimlerinizi onaylayın.",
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
        eslenen_sayisi = 0
        atlanan_sayisi = 0
        toplam_gelir = 0
        toplam_gider = 0

        for satir, kategori, mukerrer, _ in planlananlar:
            if mukerrer:
                atlanan_sayisi += 1
                continue

            eslesen_kural_id = eslesme_haritasi.get(satir.satir_no)
            eslendi = eslesen_kural_id is not None

            self.oturum.add(
                Islem(
                    kullanici_id=self.kullanici_id,
                    hesap_id=hesap.id,
                    kategori_id=kategori.id,
                    ice_aktarma_id=aktarma.id,
                    satir_parmak_izi=satir.satir_parmak_izi,
                    eslendi=eslendi,
                    eslesen_tekrarlayan_id=eslesen_kural_id,
                    tutar_kurus=satir.tutar_kurus,
                    tarih=satir.tarih,
                    aciklama=satir.aciklama,
                )
            )
            eklenen_sayisi += 1
            if eslendi:
                eslenen_sayisi += 1
            elif satir.tur == "gelir":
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
            eslenen_sayisi=eslenen_sayisi,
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
    eslesmeler: Annotated[str | None, Form()] = None,
    uyarilari_onayla: Annotated[bool, Form(alias="uyarilariOnayla")] = False,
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
        eslesmeler=_eslesmeleri_coz(eslesmeler),
        uyarilari_onayla=uyarilari_onayla,
    )
