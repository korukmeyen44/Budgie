"""MCP-hazır, framework-bağımsız salt-okunur ve deterministik simülasyon araç katmanı."""

import calendar
import logging
import re
import time
from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import date
from typing import Literal, NoReturn

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import and_, func, or_, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from ..butceler import ButceGuncelleGirdisi, ButceOlusturGirdisi, ButceServisi
from ..dokum_ayristirici import metin_normallestir
from ..hesaplar import HesapCiktisi, HesapServisi
from ..islemler import IslemOlusturGirdisi, IslemServisi
from ..kategoriler import KategoriCiktisi, KategoriServisi, KategoriTuru
from ..modeller import Butce, Hesap, Islem, Kategori, TekrarlayanIslem
from ..raporlar import (
    AylikRaporCiktisi,
    ButceDurumTuru,
    RaporServisi,
    ay_araligi_coz,
    butce_doluluk_durumu,
)
from ..semalar import CamelModel
from ..tekrarlayan import (
    TekrarlayanIslemCiktisi,
    TekrarlayanIslemGirdisi,
    TekrarlayanIslemServisi,
)
from .gunluk import olay_logla
from .semalar import EylemSonucu, EylemTaslagi

logger = logging.getLogger(__name__)

OturumFabrikasi = Callable[[], AbstractContextManager[Session]]

_ETIKET_DESENI = re.compile(r"</?kullanici_verisi\s*>", re.IGNORECASE)
_MAKS_DONEM_AYI = 12
_MAKS_ARAMA_LIMITI = 50
_MAKS_ACIKLAMA_UZUNLUGU = 250


class AracHatasi(Exception):
    """Araç katmanında doğrulama, sahiplik veya aralık hatalarını taşır."""

    def __init__(self, durum_kodu: int, mesaj: str) -> None:
        super().__init__(mesaj)
        self.durum_kodu = durum_kodu
        self.mesaj = mesaj


class DonemAylikNokta(CamelModel):
    """Dönem karşılaştırma serisindeki tek bir takvim ayının finansal özeti."""

    ay: str
    toplam_gelir_kurus: int
    toplam_gider_kurus: int
    net_kurus: int
    tasarruf_orani_yuzde: float | None = None


class KategoriDegisimi(CamelModel):
    """Başlangıç ve bitiş ayları arasındaki kategori bazlı harcama değişimi."""

    kategori_id: int
    kategori_ad: str
    baslangic_kurus: int
    bitis_kurus: int
    fark_kurus: int
    yuzde_degisim: float | None = None


class DonemKarsilastirmaCiktisi(CamelModel):
    """İki ay arasındaki aylık seri ve kategori bazlı harcama değişim raporu."""

    baslangic_ay: str
    bitis_ay: str
    ay_sayisi: int
    aylik_seri: list[DonemAylikNokta]
    kategori_degisimleri: list[KategoriDegisimi]
    toplam_gelir_degisim_kurus: int
    toplam_gider_degisim_kurus: int
    toplam_gider_yuzde_degisim: float | None = None


class IslemAramaSatiri(CamelModel):
    """Prompt enjeksiyonuna karşı etiketlenmiş işlem arama sonucu satırı."""

    id: int
    hesap_id: int
    hesap_ad: str
    kategori_id: int
    kategori_ad: str
    tur: KategoriTuru
    tutar_kurus: int
    tarih: date
    aciklama_guvenli: str
    tekrarlayan_islem_id: int | None = None


class TekrarlayanOzetCiktisi(CamelModel):
    """Kullanıcının tekrarlayan kuralları ve etkin aylık sabit gelir/gider özeti."""

    kurallar: list[TekrarlayanIslemCiktisi]
    etkin_kural_sayisi: int
    pasif_kural_sayisi: int
    etkin_sabit_gelir_kurus: int
    etkin_sabit_gider_kurus: int
    etkin_net_sabit_kurus: int


class KategoriButceProjeksiyonu(CamelModel):
    """Bütçeli bir kategori için ay sonu projeksiyonu ve risk değerlendirmesi."""

    butce_id: int
    kategori_id: int
    kategori_ad: str
    sinir_kurus: int
    gerceklesen_degisken_kurus: int
    tahmini_degisken_kurus: int
    tekrarlayan_gider_kurus: int
    tahmini_toplam_kurus: int
    kalan_tahmini_kurus: int
    tahmini_doluluk_yuzdesi: int
    risk_durumu: ButceDurumTuru


class AySonuProjeksiyonCiktisi(CamelModel):
    """Seçili ay için deterministik ay sonu gider ve bütçe risk projeksiyonu."""

    ay: str
    yontem: Literal["gerceklesen", "cari_ay_ekstrapolasyon", "gelecek_ay_tahmini"]
    guven_duzeyi: Literal["dusuk", "orta", "yuksek"]
    uyari_mesaji: str | None = None
    gecen_gun: int
    aydaki_gun_sayisi: int
    gerceklesen_degisken_gider_kurus: int
    tahmini_degisken_gider_kurus: int
    olusturulmus_tekrarlayan_gider_kurus: int
    uretilmemis_etkin_tekrarlayan_gider_kurus: int
    tahmini_toplam_gider_kurus: int
    butce_riskleri: list[KategoriButceProjeksiyonu]


class KategoriKesintiEtkisi(CamelModel):
    """Tasarruf simülasyonunda tek bir gider kategorisinin değişken/tekrarlayan kırılımı."""

    kategori_id: int
    kategori_ad: str
    aylik_ortalama_toplam_kurus: int
    aylik_ortalama_degisken_kurus: int
    aylik_ortalama_tekrarlayan_kurus: int
    kesinti_yuzdesi: int
    aylik_tasarruf_katkisi_kurus: int
    kesinti_sonrasi_aylik_kurus: int


class TasarrufSimulasyonCiktisi(CamelModel):
    """Belirli bir birikim hedefi için geçmişe dayalı deterministik tasarruf simülasyonu."""

    hedef_tutar_kurus: int
    vade_ay: int
    baz_ay_sayisi: int
    kullanilan_ay_sayisi: int
    aylik_ortalama_gelir_kurus: int
    aylik_ortalama_gider_kurus: int
    mevcut_aylik_tasarruf_kurus: int
    aylik_kesinti_kazanci_kurus: int
    simulasyon_aylik_tasarruf_kurus: int
    gereken_aylik_tasarruf_kurus: int
    simulasyon_vade_sonu_birikim_kurus: int
    hedefe_ulasilabilir_mi: bool
    aylik_acik_kurus: int
    tahmini_ulasma_ayi: int | None = None
    kategori_etkileri: list[KategoriKesintiEtkisi]


def _arac_hatasi_firlat(
    durum_kodu: int,
    mesaj: str,
    *,
    arac: str,
    kullanici_id: int | None = None,
) -> NoReturn:
    olay_logla(
        logger,
        logging.WARNING,
        "arac_dogrulama_hatasi",
        mesaj,
        arac=arac,
        kullanici_id=kullanici_id,
        durum_kodu=durum_kodu,
    )
    raise AracHatasi(durum_kodu, mesaj)


def _gecen_ms(baslangic: float) -> int:
    return int((time.monotonic() - baslangic) * 1000)


def guvenli_kullanici_verisi_etiketle(
    metin: str,
    maks_uzunluk: int = _MAKS_ACIKLAMA_UZUNLUGU,
) -> str:
    """Kullanıcı metnindeki sahte ayraçları temizler, kırpar ve güvenilmeyen veri olarak sarar."""
    temiz = metin
    if _ETIKET_DESENI.search(temiz):
        olay_logla(
            logger,
            logging.WARNING,
            "kullanici_verisi_etiket_temizlendi",
            "Kullanıcı verisinde sahte <kullanici_verisi> etiketi temizlendi.",
            uzunluk=len(metin),
        )
        while _ETIKET_DESENI.search(temiz):
            temiz = _ETIKET_DESENI.sub("", temiz)
    temiz = temiz.strip()
    if len(temiz) > maks_uzunluk:
        temiz = temiz[:maks_uzunluk]
    return f"<kullanici_verisi>{temiz}</kullanici_verisi>"


def kurus_tl_bicimle(kurus: int) -> str:
    """Tam sayı kuruş değerini Türkçe TL biçimine (ör. 7.500,00 TL) çevirir."""
    isaret = "-" if kurus < 0 else ""
    tam_kisim, ondalik_kisim = divmod(abs(kurus), 100)
    tam_metin = f"{tam_kisim:,}".replace(",", ".")
    return f"{isaret}{tam_metin},{ondalik_kisim:02d} TL"


def _pydantic_hata_mesaji(hata: ValidationError) -> str:
    ilk = hata.errors()[0] if hata.errors() else None
    if not ilk:
        return "Doğrulama hatası."
    alan = ".".join(str(parca) for parca in ilk.get("loc", ()))
    mesaj = str(ilk.get("msg", "Geçersiz değer."))
    return f"{alan}: {mesaj}" if alan else mesaj


def _sema_dogrula(sema_sinifi, **alanlar):
    try:
        return sema_sinifi(**alanlar)
    except ValidationError as hata:
        raise AracHatasi(422, _pydantic_hata_mesaji(hata)) from hata


def _ay_coz_veya_hata(ay: str) -> tuple[date, date]:
    try:
        return ay_araligi_coz(ay)
    except HTTPException as hata:
        raise AracHatasi(hata.status_code, str(hata.detail)) from hata


def _sonraki_ay(ay: str) -> str:
    yil, ay_no = int(ay[:4]), int(ay[5:7])
    return f"{yil + 1:04d}-01" if ay_no == 12 else f"{yil:04d}-{ay_no + 1:02d}"


def _onceki_ay(ay: str) -> str:
    yil, ay_no = int(ay[:4]), int(ay[5:7])
    return f"{yil - 1:04d}-12" if ay_no == 1 else f"{yil:04d}-{ay_no - 1:02d}"


def _ay_farki_dahil(baslangic_ay: str, bitis_ay: str) -> int:
    b_yil, b_ay = int(baslangic_ay[:4]), int(baslangic_ay[5:7])
    s_yil, s_ay = int(bitis_ay[:4]), int(bitis_ay[5:7])
    return (s_yil - b_yil) * 12 + (s_ay - b_ay) + 1


def _ay_listesi(baslangic_ay: str, bitis_ay: str) -> list[str]:
    aylar: list[str] = []
    simdiki = baslangic_ay
    while simdiki <= bitis_ay:
        aylar.append(simdiki)
        simdiki = _sonraki_ay(simdiki)
    return aylar


def _yuzde_degisim_hesapla(baslangic: int, bitis: int) -> float | None:
    if baslangic == 0:
        return None
    return round(((bitis - baslangic) * 100) / baslangic, 2)


class FinansalAracServisi:
    """Kullanıcı kimliğine bağlı, framework-bağımsız salt-okunur ve simülasyon araçları."""

    def __init__(
        self,
        oturum_fabrikasi: OturumFabrikasi,
        kullanici_id: int,
        bugun_fabrikasi: Callable[[], date] = date.today,
    ) -> None:
        self.oturum_fabrikasi = oturum_fabrikasi
        self.kullanici_id = kullanici_id
        self.bugun_fabrikasi = bugun_fabrikasi

    def vadesi_gelenleri_hazirla(self) -> int:
        """Okuma akışı başında vadesi gelmiş tekrarlayan işlemleri bir kez üretir."""
        bas = time.monotonic()
        hedef_ay = self.bugun_fabrikasi().strftime("%Y-%m")
        try:
            with self.oturum_fabrikasi() as oturum:
                yanit = TekrarlayanIslemServisi(oturum, self.kullanici_id).vadesi_gelenleri_uret(
                    hedef_ay=hedef_ay
                )
        except SQLAlchemyError as hata:
            olay_logla(
                logger,
                logging.ERROR,
                "tekrarlayan_hazirlama_hatasi",
                "Vadesi gelen tekrarlayan işlemler hazırlanırken veritabanı hatası oluştu.",
                exc_info=True,
                kullanici_id=self.kullanici_id,
                hedef_ay=hedef_ay,
                sure_ms=_gecen_ms(bas),
            )
            raise AracHatasi(
                500,
                "Tekrarlayan işlemler hazırlanırken veritabanı hatası oluştu.",
            ) from hata

        olay_logla(
            logger,
            logging.INFO if yanit.uretilen_sayisi > 0 else logging.DEBUG,
            "tekrarlayan_vadesi_gelenler_hazirlandi",
            "Vadesi gelen tekrarlayan işlemler kontrol edildi.",
            kullanici_id=self.kullanici_id,
            hedef_ay=hedef_ay,
            uretilen_sayisi=yanit.uretilen_sayisi,
            sure_ms=_gecen_ms(bas),
        )
        return yanit.uretilen_sayisi

    def hesap_bakiyelerini_getir(self) -> list[HesapCiktisi]:
        """Kullanıcının hesaplarını ve güncel kuruş bakiyelerini listeler."""
        bas = time.monotonic()
        try:
            with self.oturum_fabrikasi() as oturum:
                hesaplar = HesapServisi(oturum, self.kullanici_id).listele()
        except SQLAlchemyError as hata:
            olay_logla(
                logger,
                logging.ERROR,
                "arac_veritabani_hatasi",
                "Hesap bakiyeleri okunurken veritabanı hatası oluştu.",
                exc_info=True,
                arac="hesap_bakiyelerini_getir",
                kullanici_id=self.kullanici_id,
                sure_ms=_gecen_ms(bas),
            )
            raise AracHatasi(500, "Finansal veriler okunurken veritabanı hatası oluştu.") from hata

        olay_logla(
            logger,
            logging.DEBUG,
            "arac_hesap_bakiyeleri_okundu",
            "Hesap bakiyeleri getirildi.",
            kullanici_id=self.kullanici_id,
            hesap_sayisi=len(hesaplar),
            sure_ms=_gecen_ms(bas),
        )
        return hesaplar

    def kategorileri_listele(self, tur: KategoriTuru | None = None) -> list[KategoriCiktisi]:
        """Varsayılan ve kullanıcıya özel kategorileri (isteğe bağlı tür süzgeciyle) listeler."""
        bas = time.monotonic()
        if tur is not None and tur not in ("gelir", "gider"):
            _arac_hatasi_firlat(
                422,
                "Kategori türü 'gelir' veya 'gider' olmalıdır.",
                arac="kategorileri_listele",
                kullanici_id=self.kullanici_id,
            )
        try:
            with self.oturum_fabrikasi() as oturum:
                kategoriler = KategoriServisi(oturum, self.kullanici_id).listele(tur=tur)
        except SQLAlchemyError as hata:
            olay_logla(
                logger,
                logging.ERROR,
                "arac_veritabani_hatasi",
                "Kategoriler okunurken veritabanı hatası oluştu.",
                exc_info=True,
                arac="kategorileri_listele",
                kullanici_id=self.kullanici_id,
                sure_ms=_gecen_ms(bas),
            )
            raise AracHatasi(500, "Finansal veriler okunurken veritabanı hatası oluştu.") from hata

        olay_logla(
            logger,
            logging.DEBUG,
            "arac_kategoriler_okundu",
            "Kategoriler listelendi.",
            kullanici_id=self.kullanici_id,
            tur=tur,
            kategori_sayisi=len(kategoriler),
            sure_ms=_gecen_ms(bas),
        )
        return kategoriler

    def aylik_ozet_getir(self, ay: str) -> AylikRaporCiktisi:
        """Seçili takvim ayı (YYYY-AA) için gelir, gider, kategori ve bütçe özetini döndürür."""
        bas = time.monotonic()
        try:
            _ay_coz_veya_hata(ay)
        except AracHatasi as hata:
            _arac_hatasi_firlat(
                hata.durum_kodu,
                hata.mesaj,
                arac="aylik_ozet_getir",
                kullanici_id=self.kullanici_id,
            )
        try:
            with self.oturum_fabrikasi() as oturum:
                ozet = RaporServisi(oturum, self.kullanici_id).aylik_ozet(ay)
        except HTTPException as hata:
            _arac_hatasi_firlat(
                hata.status_code,
                str(hata.detail),
                arac="aylik_ozet_getir",
                kullanici_id=self.kullanici_id,
            )
        except SQLAlchemyError as hata:
            olay_logla(
                logger,
                logging.ERROR,
                "arac_veritabani_hatasi",
                "Aylık özet okunurken veritabanı hatası oluştu.",
                exc_info=True,
                arac="aylik_ozet_getir",
                kullanici_id=self.kullanici_id,
                ay=ay,
                sure_ms=_gecen_ms(bas),
            )
            raise AracHatasi(500, "Finansal veriler okunurken veritabanı hatası oluştu.") from hata

        olay_logla(
            logger,
            logging.DEBUG,
            "arac_aylik_ozet_okundu",
            "Aylık özet getirildi.",
            kullanici_id=self.kullanici_id,
            ay=ay,
            islem_sayisi=ozet.islem_sayisi,
            sure_ms=_gecen_ms(bas),
        )
        return ozet

    def donem_karsilastir(
        self,
        baslangic_ay: str,
        bitis_ay: str,
    ) -> DonemKarsilastirmaCiktisi:
        """En fazla 12 aylık pencerede aylık seri ve başlangıç-bitiş kategori değişimini hesaplar."""
        bas = time.monotonic()
        try:
            _ay_coz_veya_hata(baslangic_ay)
            _ay_coz_veya_hata(bitis_ay)
        except AracHatasi as hata:
            _arac_hatasi_firlat(
                hata.durum_kodu,
                hata.mesaj,
                arac="donem_karsilastir",
                kullanici_id=self.kullanici_id,
            )
        if baslangic_ay > bitis_ay:
            _arac_hatasi_firlat(
                422,
                "Başlangıç ayı bitiş ayından büyük olamaz.",
                arac="donem_karsilastir",
                kullanici_id=self.kullanici_id,
            )

        ay_sayisi = _ay_farki_dahil(baslangic_ay, bitis_ay)
        if ay_sayisi > _MAKS_DONEM_AYI:
            _arac_hatasi_firlat(
                422,
                f"Dönem karşılaştırması en fazla {_MAKS_DONEM_AYI} aylık olabilir.",
                arac="donem_karsilastir",
                kullanici_id=self.kullanici_id,
            )

        aylar = _ay_listesi(baslangic_ay, bitis_ay)
        ozetler: list[AylikRaporCiktisi] = []
        try:
            with self.oturum_fabrikasi() as oturum:
                rapor_servisi = RaporServisi(oturum, self.kullanici_id)
                for ay in aylar:
                    ozetler.append(rapor_servisi.aylik_ozet(ay))
        except SQLAlchemyError as hata:
            olay_logla(
                logger,
                logging.ERROR,
                "arac_veritabani_hatasi",
                "Dönem karşılaştırması okunurken veritabanı hatası oluştu.",
                exc_info=True,
                arac="donem_karsilastir",
                kullanici_id=self.kullanici_id,
                baslangic_ay=baslangic_ay,
                bitis_ay=bitis_ay,
                sure_ms=_gecen_ms(bas),
            )
            raise AracHatasi(500, "Finansal veriler okunurken veritabanı hatası oluştu.") from hata

        aylik_seri: list[DonemAylikNokta] = []
        for ozet in ozetler:
            tasarruf_orani = (
                round((ozet.net_kurus * 100) / ozet.toplam_gelir_kurus, 2)
                if ozet.toplam_gelir_kurus > 0
                else None
            )
            aylik_seri.append(
                DonemAylikNokta(
                    ay=ozet.ay,
                    toplam_gelir_kurus=ozet.toplam_gelir_kurus,
                    toplam_gider_kurus=ozet.toplam_gider_kurus,
                    net_kurus=ozet.net_kurus,
                    tasarruf_orani_yuzde=tasarruf_orani,
                )
            )

        ilk_ozet, son_ozet = ozetler[0], ozetler[-1]
        ilk_harita = {k.kategori_id: k for k in ilk_ozet.kategori_harcamalari}
        son_harita = {k.kategori_id: k for k in son_ozet.kategori_harcamalari}
        tum_kategori_idleri = set(ilk_harita) | set(son_harita)

        kategori_degisimleri: list[KategoriDegisimi] = []
        for kat_id in tum_kategori_idleri:
            bas_oge = ilk_harita.get(kat_id)
            bit_oge = son_harita.get(kat_id)
            kat_ad = bit_oge.kategori_ad if bit_oge is not None else bas_oge.kategori_ad  # type: ignore[union-attr]
            bas_kurus = bas_oge.toplam_kurus if bas_oge is not None else 0
            bit_kurus = bit_oge.toplam_kurus if bit_oge is not None else 0
            fark = bit_kurus - bas_kurus
            kategori_degisimleri.append(
                KategoriDegisimi(
                    kategori_id=kat_id,
                    kategori_ad=kat_ad,
                    baslangic_kurus=bas_kurus,
                    bitis_kurus=bit_kurus,
                    fark_kurus=fark,
                    yuzde_degisim=_yuzde_degisim_hesapla(bas_kurus, bit_kurus),
                )
            )

        kategori_degisimleri.sort(
            key=lambda d: (-abs(d.fark_kurus), d.kategori_ad.casefold(), d.kategori_id)
        )

        sonuc = DonemKarsilastirmaCiktisi(
            baslangic_ay=baslangic_ay,
            bitis_ay=bitis_ay,
            ay_sayisi=ay_sayisi,
            aylik_seri=aylik_seri,
            kategori_degisimleri=kategori_degisimleri,
            toplam_gelir_degisim_kurus=son_ozet.toplam_gelir_kurus - ilk_ozet.toplam_gelir_kurus,
            toplam_gider_degisim_kurus=son_ozet.toplam_gider_kurus - ilk_ozet.toplam_gider_kurus,
            toplam_gider_yuzde_degisim=_yuzde_degisim_hesapla(
                ilk_ozet.toplam_gider_kurus,
                son_ozet.toplam_gider_kurus,
            ),
        )
        olay_logla(
            logger,
            logging.DEBUG,
            "arac_donem_karsilastirildi",
            "Dönem karşılaştırması tamamlandı.",
            kullanici_id=self.kullanici_id,
            baslangic_ay=baslangic_ay,
            bitis_ay=bitis_ay,
            ay_sayisi=ay_sayisi,
            kategori_sayisi=len(kategori_degisimleri),
            sure_ms=_gecen_ms(bas),
        )
        return sonuc

    def islem_ara(
        self,
        baslangic_tarih: date | None = None,
        bitis_tarih: date | None = None,
        kategori_id: int | None = None,
        hesap_id: int | None = None,
        tur: KategoriTuru | None = None,
        arama_metni: str | None = None,
        min_kurus: int | None = None,
        max_kurus: int | None = None,
        limit: int = _MAKS_ARAMA_LIMITI,
    ) -> list[IslemAramaSatiri]:
        """Kullanıcının eşlenmemiş işlemlerini süzgeçlerle arar ve açıklamaları güvenle sarar."""
        bas = time.monotonic()
        if baslangic_tarih is not None and bitis_tarih is not None and baslangic_tarih > bitis_tarih:
            _arac_hatasi_firlat(
                422,
                "Başlangıç tarihi bitiş tarihinden büyük olamaz.",
                arac="islem_ara",
                kullanici_id=self.kullanici_id,
            )
        if min_kurus is not None and min_kurus < 0:
            _arac_hatasi_firlat(
                422,
                "Minimum tutar negatif olamaz.",
                arac="islem_ara",
                kullanici_id=self.kullanici_id,
            )
        if max_kurus is not None and max_kurus < 0:
            _arac_hatasi_firlat(
                422,
                "Maksimum tutar negatif olamaz.",
                arac="islem_ara",
                kullanici_id=self.kullanici_id,
            )
        if min_kurus is not None and max_kurus is not None and min_kurus > max_kurus:
            _arac_hatasi_firlat(
                422,
                "Minimum tutar maksimum tutardan büyük olamaz.",
                arac="islem_ara",
                kullanici_id=self.kullanici_id,
            )
        if tur is not None and tur not in ("gelir", "gider"):
            _arac_hatasi_firlat(
                422,
                "Kategori türü 'gelir' veya 'gider' olmalıdır.",
                arac="islem_ara",
                kullanici_id=self.kullanici_id,
            )

        etkin_limit = min(max(limit, 1), _MAKS_ARAMA_LIMITI)
        temiz_arama = metin_normallestir(arama_metni) if arama_metni else ""

        kosullar = [
            Islem.kullanici_id == self.kullanici_id,
            Islem.eslendi.is_(False),
        ]
        if baslangic_tarih is not None:
            kosullar.append(Islem.tarih >= baslangic_tarih)
        if bitis_tarih is not None:
            kosullar.append(Islem.tarih <= bitis_tarih)
        if kategori_id is not None:
            kosullar.append(Islem.kategori_id == kategori_id)
        if hesap_id is not None:
            kosullar.append(Islem.hesap_id == hesap_id)
        if tur is not None:
            kosullar.append(Kategori.tur == tur)
        if min_kurus is not None:
            kosullar.append(Islem.tutar_kurus >= min_kurus)
        if max_kurus is not None:
            kosullar.append(Islem.tutar_kurus <= max_kurus)

        sorgu = (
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
            .where(*kosullar)
            .order_by(Islem.tarih.desc(), Islem.id.desc())
        )
        if not temiz_arama:
            sorgu = sorgu.limit(etkin_limit)

        try:
            with self.oturum_fabrikasi() as oturum:
                satirlar = oturum.execute(sorgu).all()
        except SQLAlchemyError as hata:
            olay_logla(
                logger,
                logging.ERROR,
                "arac_veritabani_hatasi",
                "İşlem araması sırasında veritabanı hatası oluştu.",
                exc_info=True,
                arac="islem_ara",
                kullanici_id=self.kullanici_id,
                sure_ms=_gecen_ms(bas),
            )
            raise AracHatasi(500, "Finansal veriler okunurken veritabanı hatası oluştu.") from hata

        sonuclar: list[IslemAramaSatiri] = []
        for islem, hesap_ad, kategori_ad, kategori_tur in satirlar:
            # SQLite LIKE Türkçe büyük/küçük harf dönüşümünde yetersiz kaldığı için
            # metin araması metin_normallestir() ile Python tarafında süzülür.
            if temiz_arama and temiz_arama not in metin_normallestir(islem.aciklama):
                continue
            sonuclar.append(
                IslemAramaSatiri(
                    id=islem.id,
                    hesap_id=islem.hesap_id,
                    hesap_ad=hesap_ad,
                    kategori_id=islem.kategori_id,
                    kategori_ad=kategori_ad,
                    tur=kategori_tur,  # type: ignore[arg-type]
                    tutar_kurus=islem.tutar_kurus,
                    tarih=islem.tarih,
                    aciklama_guvenli=guvenli_kullanici_verisi_etiketle(islem.aciklama),
                    tekrarlayan_islem_id=islem.tekrarlayan_islem_id,
                )
            )
            if len(sonuclar) >= etkin_limit:
                break
        olay_logla(
            logger,
            logging.DEBUG,
            "arac_islem_ara_tamamlandi",
            "İşlem araması tamamlandı.",
            kullanici_id=self.kullanici_id,
            sonuc_sayisi=len(sonuclar),
            etkin_limit=etkin_limit,
            arama_var=bool(temiz_arama),
            tur=tur,
            kategori_id=kategori_id,
            hesap_id=hesap_id,
            sure_ms=_gecen_ms(bas),
        )
        return sonuclar

    def tekrarlayan_islemleri_getir(self) -> TekrarlayanOzetCiktisi:
        """Tekrarlayan kuralları ve etkin aylık sabit gelir/gider toplamlarını döndürür."""
        bas = time.monotonic()
        try:
            with self.oturum_fabrikasi() as oturum:
                kurallar = TekrarlayanIslemServisi(oturum, self.kullanici_id).listele()
        except SQLAlchemyError as hata:
            olay_logla(
                logger,
                logging.ERROR,
                "arac_veritabani_hatasi",
                "Tekrarlayan kurallar okunurken veritabanı hatası oluştu.",
                exc_info=True,
                arac="tekrarlayan_islemleri_getir",
                kullanici_id=self.kullanici_id,
                sure_ms=_gecen_ms(bas),
            )
            raise AracHatasi(500, "Finansal veriler okunurken veritabanı hatası oluştu.") from hata

        etkinler = [k for k in kurallar if k.etkin]
        etkin_gelir = sum(k.tutar_kurus for k in etkinler if k.tur == "gelir")
        etkin_gider = sum(k.tutar_kurus for k in etkinler if k.tur == "gider")

        ozet = TekrarlayanOzetCiktisi(
            kurallar=kurallar,
            etkin_kural_sayisi=len(etkinler),
            pasif_kural_sayisi=len(kurallar) - len(etkinler),
            etkin_sabit_gelir_kurus=etkin_gelir,
            etkin_sabit_gider_kurus=etkin_gider,
            etkin_net_sabit_kurus=etkin_gelir - etkin_gider,
        )
        olay_logla(
            logger,
            logging.DEBUG,
            "arac_tekrarlayan_okundu",
            "Tekrarlayan kurallar getirildi.",
            kullanici_id=self.kullanici_id,
            etkin_kural_sayisi=ozet.etkin_kural_sayisi,
            pasif_kural_sayisi=ozet.pasif_kural_sayisi,
            sure_ms=_gecen_ms(bas),
        )
        return ozet

    def _ilk_islem_ayi(self, oturum: Session) -> str | None:
        ilk_tarih = oturum.scalar(
            select(func.min(Islem.tarih)).where(
                Islem.kullanici_id == self.kullanici_id,
                Islem.eslendi.is_(False),
            )
        )
        return ilk_tarih.strftime("%Y-%m") if ilk_tarih is not None else None

    def _tam_ay_penceresi_sec(
        self,
        oturum: Session,
        son_tam_ay: str,
        en_fazla_ay: int,
    ) -> list[str]:
        ilk_ay = self._ilk_islem_ayi(oturum)
        if ilk_ay is None or ilk_ay > son_tam_ay:
            return []
        pencere_baslangic = son_tam_ay
        for _ in range(en_fazla_ay - 1):
            onceki = _onceki_ay(pencere_baslangic)
            if onceki < ilk_ay:
                break
            pencere_baslangic = onceki
        return _ay_listesi(pencere_baslangic, son_tam_ay)

    def _ay_gider_dokumu(
        self,
        oturum: Session,
        baslangic: date,
        bitis_haric: date,
        degisken_ust_tarih: date | None = None,
    ) -> tuple[int, dict[int, int], int, dict[int, int], set[int]]:
        """Bir aydaki değişken ve üretilmiş tekrarlayan giderleri kategori bazında toplar."""
        satirlar = oturum.execute(
            select(
                Islem.kategori_id,
                Islem.tekrarlayan_islem_id,
                Islem.tutar_kurus,
                Islem.tarih,
            )
            .join(Kategori, Kategori.id == Islem.kategori_id)
            .where(
                Islem.kullanici_id == self.kullanici_id,
                Islem.eslendi.is_(False),
                Islem.tarih >= baslangic,
                Islem.tarih < bitis_haric,
                Kategori.tur == "gider",
            )
        ).all()

        degisken_toplam = 0
        degisken_kategori: dict[int, int] = {}
        tekrarlayan_toplam = 0
        tekrarlayan_kategori: dict[int, int] = {}
        olusturulmus_kural_idleri: set[int] = set()

        for kat_id, tek_id, tutar, tarih in satirlar:
            if tek_id is None:
                if degisken_ust_tarih is not None and tarih > degisken_ust_tarih:
                    continue
                degisken_toplam += tutar
                degisken_kategori[kat_id] = degisken_kategori.get(kat_id, 0) + tutar
            else:
                tekrarlayan_toplam += tutar
                tekrarlayan_kategori[kat_id] = tekrarlayan_kategori.get(kat_id, 0) + tutar
                olusturulmus_kural_idleri.add(tek_id)

        return (
            degisken_toplam,
            degisken_kategori,
            tekrarlayan_toplam,
            tekrarlayan_kategori,
            olusturulmus_kural_idleri,
        )

    def _uretilmemis_tekrarlayan_giderler(
        self,
        oturum: Session,
        ay: str,
        olusturulmus_kural_idleri: set[int],
    ) -> tuple[int, dict[int, int]]:
        """O ay için henüz üretilmemiş etkin tekrarlayan gider kurallarını toplar."""
        kurallar = oturum.execute(
            select(TekrarlayanIslem)
            .join(Kategori, Kategori.id == TekrarlayanIslem.kategori_id)
            .where(
                TekrarlayanIslem.kullanici_id == self.kullanici_id,
                TekrarlayanIslem.etkin.is_(True),
                TekrarlayanIslem.baslangic_ayi <= ay,
                or_(
                    TekrarlayanIslem.bitis_ayi.is_(None),
                    TekrarlayanIslem.bitis_ayi >= ay,
                ),
                Kategori.tur == "gider",
            )
        ).scalars().all()

        toplam = 0
        kategori_toplam: dict[int, int] = {}
        for kural in kurallar:
            if kural.id in olusturulmus_kural_idleri:
                continue
            if kural.son_uretilen_ay is not None and kural.son_uretilen_ay >= ay:
                continue
            toplam += kural.tutar_kurus
            kategori_toplam[kural.kategori_id] = (
                kategori_toplam.get(kural.kategori_id, 0) + kural.tutar_kurus
            )
        return toplam, kategori_toplam

    def ay_sonu_projeksiyonu(self, ay: str) -> AySonuProjeksiyonCiktisi:
        """Geçmiş, cari veya gelecek ay için deterministik gider ve bütçe risk projeksiyonu üretir."""
        bas = time.monotonic()
        try:
            baslangic, bitis_haric = _ay_coz_veya_hata(ay)
        except AracHatasi as hata:
            _arac_hatasi_firlat(
                hata.durum_kodu,
                hata.mesaj,
                arac="ay_sonu_projeksiyonu",
                kullanici_id=self.kullanici_id,
            )
        aydaki_gun_sayisi = calendar.monthrange(baslangic.year, baslangic.month)[1]
        bugun = self.bugun_fabrikasi()
        bugun_ay = bugun.strftime("%Y-%m")

        try:
            with self.oturum_fabrikasi() as oturum:
                degisken_ust_tarih = bugun if ay == bugun_ay else None
                (
                    gerceklesen_degisken,
                    degisken_kat,
                    olusturulmus_tekrarlayan,
                    tekrarlayan_kat,
                    olusturulmus_kural_idleri,
                ) = self._ay_gider_dokumu(
                    oturum,
                    baslangic,
                    bitis_haric,
                    degisken_ust_tarih=degisken_ust_tarih,
                )

                uretilmemis_tekrarlayan = 0
                uretilmemis_kat: dict[int, int] = {}
                uyari_mesaji: str | None = None

                if ay < bugun_ay:
                    yontem: Literal[
                        "gerceklesen",
                        "cari_ay_ekstrapolasyon",
                        "gelecek_ay_tahmini",
                    ] = "gerceklesen"
                    gecen_gun = aydaki_gun_sayisi
                    guven_duzeyi: Literal["dusuk", "orta", "yuksek"] = "yuksek"
                    tahmini_degisken = gerceklesen_degisken
                    tahmini_degisken_kat = dict(degisken_kat)
                elif ay == bugun_ay:
                    yontem = "cari_ay_ekstrapolasyon"
                    gecen_gun = bugun.day
                    if gecen_gun <= 2:
                        guven_duzeyi = "dusuk"
                        uyari_mesaji = (
                            "Ayın ilk 2 günündeki değişken harcamalar küçük örneklem nedeniyle "
                            "ay sonu tahmininde yüksek belirsizlik taşır."
                        )
                    elif gecen_gun < 10:
                        guven_duzeyi = "orta"
                    else:
                        guven_duzeyi = "yuksek"

                    tahmini_degisken = (gerceklesen_degisken * aydaki_gun_sayisi) // gecen_gun
                    tahmini_degisken_kat = {
                        kat_id: (tutar * aydaki_gun_sayisi) // gecen_gun
                        for kat_id, tutar in degisken_kat.items()
                    }
                    uretilmemis_tekrarlayan, uretilmemis_kat = self._uretilmemis_tekrarlayan_giderler(
                        oturum,
                        ay,
                        olusturulmus_kural_idleri,
                    )
                else:
                    yontem = "gelecek_ay_tahmini"
                    gecen_gun = 0
                    guven_duzeyi = "dusuk"
                    uyari_mesaji = (
                        "Gelecek ay tahmini son 3 tam ayın değişken gider ortalaması ile "
                        "o ay etkin olacak tekrarlayan giderlere dayanır."
                    )
                    son_tam_ay = _onceki_ay(bugun_ay)
                    baz_aylar = self._tam_ay_penceresi_sec(oturum, son_tam_ay, en_fazla_ay=3)
                    if baz_aylar:
                        baz_baslangic, _ = _ay_coz_veya_hata(baz_aylar[0])
                        _, baz_bitis_haric = _ay_coz_veya_hata(baz_aylar[-1])
                        baz_degisken, baz_degisken_kat, _, _, _ = self._ay_gider_dokumu(
                            oturum,
                            baz_baslangic,
                            baz_bitis_haric,
                        )
                        bolen = len(baz_aylar)
                        tahmini_degisken = baz_degisken // bolen
                        tahmini_degisken_kat = {
                            kat_id: tutar // bolen for kat_id, tutar in baz_degisken_kat.items()
                        }
                    else:
                        tahmini_degisken = 0
                        tahmini_degisken_kat = {}

                    uretilmemis_tekrarlayan, uretilmemis_kat = self._uretilmemis_tekrarlayan_giderler(
                        oturum,
                        ay,
                        olusturulmus_kural_idleri,
                    )

                butce_satirlari = oturum.execute(
                    select(Butce, Kategori.ad.label("kategori_ad"))
                    .join(Kategori, Kategori.id == Butce.kategori_id)
                    .where(
                        Butce.kullanici_id == self.kullanici_id,
                        Butce.ay == ay,
                    )
                ).all()
        except SQLAlchemyError as hata:
            olay_logla(
                logger,
                logging.ERROR,
                "arac_veritabani_hatasi",
                "Ay sonu projeksiyonu okunurken veritabanı hatası oluştu.",
                exc_info=True,
                arac="ay_sonu_projeksiyonu",
                kullanici_id=self.kullanici_id,
                ay=ay,
                sure_ms=_gecen_ms(bas),
            )
            raise AracHatasi(500, "Finansal veriler okunurken veritabanı hatası oluştu.") from hata

        butce_riskleri: list[KategoriButceProjeksiyonu] = []
        for butce, kategori_ad in butce_satirlari:
            kat_id = butce.kategori_id
            kat_gerceklesen_deg = degisken_kat.get(kat_id, 0)
            kat_tahmini_deg = tahmini_degisken_kat.get(kat_id, 0)
            kat_tekrarlayan = tekrarlayan_kat.get(kat_id, 0) + uretilmemis_kat.get(kat_id, 0)
            kat_tahmini_toplam = kat_tahmini_deg + kat_tekrarlayan
            yuzde, risk = butce_doluluk_durumu(kat_tahmini_toplam, butce.sinir_kurus)
            butce_riskleri.append(
                KategoriButceProjeksiyonu(
                    butce_id=butce.id,
                    kategori_id=kat_id,
                    kategori_ad=kategori_ad,
                    sinir_kurus=butce.sinir_kurus,
                    gerceklesen_degisken_kurus=kat_gerceklesen_deg,
                    tahmini_degisken_kurus=kat_tahmini_deg,
                    tekrarlayan_gider_kurus=kat_tekrarlayan,
                    tahmini_toplam_kurus=kat_tahmini_toplam,
                    kalan_tahmini_kurus=butce.sinir_kurus - kat_tahmini_toplam,
                    tahmini_doluluk_yuzdesi=yuzde,
                    risk_durumu=risk,
                )
            )

        butce_riskleri.sort(
            key=lambda b: (-b.tahmini_doluluk_yuzdesi, b.kategori_ad.casefold(), b.butce_id)
        )

        tahmini_toplam_gider = (
            tahmini_degisken + olusturulmus_tekrarlayan + uretilmemis_tekrarlayan
        )
        if guven_duzeyi == "dusuk":
            olay_logla(
                logger,
                logging.INFO,
                "projeksiyon_dusuk_guven",
                "Ay sonu projeksiyonu düşük güven düzeyiyle üretildi.",
                kullanici_id=self.kullanici_id,
                ay=ay,
                yontem=yontem,
                gecen_gun=gecen_gun,
            )
        olay_logla(
            logger,
            logging.DEBUG,
            "arac_ay_sonu_projeksiyonu_tamamlandi",
            "Ay sonu projeksiyonu hesaplandı.",
            kullanici_id=self.kullanici_id,
            ay=ay,
            yontem=yontem,
            guven_duzeyi=guven_duzeyi,
            butce_risk_sayisi=len(butce_riskleri),
            sure_ms=_gecen_ms(bas),
        )
        return AySonuProjeksiyonCiktisi(
            ay=ay,
            yontem=yontem,
            guven_duzeyi=guven_duzeyi,
            uyari_mesaji=uyari_mesaji,
            gecen_gun=gecen_gun,
            aydaki_gun_sayisi=aydaki_gun_sayisi,
            gerceklesen_degisken_gider_kurus=gerceklesen_degisken,
            tahmini_degisken_gider_kurus=tahmini_degisken,
            olusturulmus_tekrarlayan_gider_kurus=olusturulmus_tekrarlayan,
            uretilmemis_etkin_tekrarlayan_gider_kurus=uretilmemis_tekrarlayan,
            tahmini_toplam_gider_kurus=tahmini_toplam_gider,
            butce_riskleri=butce_riskleri,
        )

    def tasarruf_simulasyonu(
        self,
        hedef_tutar_kurus: int,
        vade_ay: int,
        baz_ay_sayisi: int = 3,
        kategori_kisinti_yuzdeleri: dict[int, int] | None = None,
    ) -> TasarrufSimulasyonCiktisi:
        """Geçmiş tam ayların değişken/tekrarlayan harcamalarına göre tasarruf simülasyonu yapar."""
        bas = time.monotonic()
        if hedef_tutar_kurus <= 0:
            _arac_hatasi_firlat(
                422,
                "Hedef tutar pozitif olmalıdır.",
                arac="tasarruf_simulasyonu",
                kullanici_id=self.kullanici_id,
            )
        if not (1 <= vade_ay <= 120):
            _arac_hatasi_firlat(
                422,
                "Vade 1 ile 120 ay arasında olmalıdır.",
                arac="tasarruf_simulasyonu",
                kullanici_id=self.kullanici_id,
            )
        if not (1 <= baz_ay_sayisi <= 12):
            _arac_hatasi_firlat(
                422,
                "Baz ay sayısı 1 ile 12 arasında olmalıdır.",
                arac="tasarruf_simulasyonu",
                kullanici_id=self.kullanici_id,
            )

        kisintilar = dict(kategori_kisinti_yuzdeleri or {})
        for yuzde in kisintilar.values():
            if not (0 <= yuzde <= 100):
                _arac_hatasi_firlat(
                    422,
                    "Kategori kesinti yüzdesi 0 ile 100 arasında olmalıdır.",
                    arac="tasarruf_simulasyonu",
                    kullanici_id=self.kullanici_id,
                )

        bugun_ay = self.bugun_fabrikasi().strftime("%Y-%m")
        son_tam_ay = _onceki_ay(bugun_ay)

        try:
            with self.oturum_fabrikasi() as oturum:
                kategori_servisi = KategoriServisi(oturum, self.kullanici_id)
                kategori_adlari: dict[int, str] = {}
                for kat_id in kisintilar:
                    try:
                        kat = kategori_servisi.erisilebilir_getir(kat_id)
                    except HTTPException as hata:
                        _arac_hatasi_firlat(
                            hata.status_code,
                            str(hata.detail),
                            arac="tasarruf_simulasyonu",
                            kullanici_id=self.kullanici_id,
                        )
                    if kat.tur != "gider":
                        _arac_hatasi_firlat(
                            422,
                            "Kesinti yüzdeleri yalnızca gider kategorilerine uygulanabilir.",
                            arac="tasarruf_simulasyonu",
                            kullanici_id=self.kullanici_id,
                        )
                    kategori_adlari[kat.id] = kat.ad

                baz_aylar = self._tam_ay_penceresi_sec(oturum, son_tam_ay, en_fazla_ay=baz_ay_sayisi)
                kullanilan_ay_sayisi = len(baz_aylar)

                toplam_gelir = 0
                toplam_gider = 0
                kat_degisken: dict[int, int] = {}
                kat_tekrarlayan: dict[int, int] = {}

                if kullanilan_ay_sayisi > 0:
                    baz_baslangic, _ = _ay_coz_veya_hata(baz_aylar[0])
                    _, baz_bitis_haric = _ay_coz_veya_hata(baz_aylar[-1])
                    satirlar = oturum.execute(
                        select(
                            Kategori.id,
                            Kategori.ad,
                            Kategori.tur,
                            Islem.tekrarlayan_islem_id,
                            Islem.tutar_kurus,
                        )
                        .join(Kategori, Kategori.id == Islem.kategori_id)
                        .where(
                            Islem.kullanici_id == self.kullanici_id,
                            Islem.eslendi.is_(False),
                            Islem.tarih >= baz_baslangic,
                            Islem.tarih < baz_bitis_haric,
                        )
                    ).all()

                    for kat_id, kat_ad, kat_tur, tek_id, tutar in satirlar:
                        if kat_tur == "gelir":
                            toplam_gelir += tutar
                            continue
                        toplam_gider += tutar
                        kategori_adlari[kat_id] = kat_ad
                        if tek_id is None:
                            kat_degisken[kat_id] = kat_degisken.get(kat_id, 0) + tutar
                        else:
                            kat_tekrarlayan[kat_id] = kat_tekrarlayan.get(kat_id, 0) + tutar
        except SQLAlchemyError as hata:
            olay_logla(
                logger,
                logging.ERROR,
                "arac_veritabani_hatasi",
                "Tasarruf simülasyonu verileri okunurken veritabanı hatası oluştu.",
                exc_info=True,
                arac="tasarruf_simulasyonu",
                kullanici_id=self.kullanici_id,
                sure_ms=_gecen_ms(bas),
            )
            raise AracHatasi(500, "Finansal veriler okunurken veritabanı hatası oluştu.") from hata

        if kullanilan_ay_sayisi > 0:
            aylik_ortalama_gelir = toplam_gelir // kullanilan_ay_sayisi
            aylik_ortalama_gider = toplam_gider // kullanilan_ay_sayisi
        else:
            aylik_ortalama_gelir = 0
            aylik_ortalama_gider = 0

        mevcut_aylik_tasarruf = aylik_ortalama_gelir - aylik_ortalama_gider

        tum_kategori_idleri = set(kat_degisken) | set(kat_tekrarlayan) | set(kisintilar)
        kategori_etkileri: list[KategoriKesintiEtkisi] = []
        aylik_kesinti_kazanci = 0

        for kat_id in tum_kategori_idleri:
            if kullanilan_ay_sayisi > 0:
                deg_toplam = kat_degisken.get(kat_id, 0)
                tek_toplam = kat_tekrarlayan.get(kat_id, 0)
                ort_deg = deg_toplam // kullanilan_ay_sayisi
                ort_tek = tek_toplam // kullanilan_ay_sayisi
                ort_toplam = (deg_toplam + tek_toplam) // kullanilan_ay_sayisi
            else:
                ort_deg = 0
                ort_tek = 0
                ort_toplam = 0

            yuzde = kisintilar.get(kat_id, 0)
            katki = (ort_deg * yuzde) // 100
            aylik_kesinti_kazanci += katki
            kategori_etkileri.append(
                KategoriKesintiEtkisi(
                    kategori_id=kat_id,
                    kategori_ad=kategori_adlari[kat_id],
                    aylik_ortalama_toplam_kurus=ort_toplam,
                    aylik_ortalama_degisken_kurus=ort_deg,
                    aylik_ortalama_tekrarlayan_kurus=ort_tek,
                    kesinti_yuzdesi=yuzde,
                    aylik_tasarruf_katkisi_kurus=katki,
                    kesinti_sonrasi_aylik_kurus=ort_toplam - katki,
                )
            )

        kategori_etkileri.sort(
            key=lambda k: (-k.aylik_ortalama_toplam_kurus, k.kategori_ad.casefold(), k.kategori_id)
        )

        simulasyon_aylik_tasarruf = mevcut_aylik_tasarruf + aylik_kesinti_kazanci
        gereken_aylik_tasarruf = (hedef_tutar_kurus + vade_ay - 1) // vade_ay
        simulasyon_vade_sonu = simulasyon_aylik_tasarruf * vade_ay
        hedefe_ulasilabilir = simulasyon_vade_sonu >= hedef_tutar_kurus
        aylik_acik = max(0, gereken_aylik_tasarruf - simulasyon_aylik_tasarruf)
        tahmini_ulasma_ayi = (
            (hedef_tutar_kurus + simulasyon_aylik_tasarruf - 1) // simulasyon_aylik_tasarruf
            if simulasyon_aylik_tasarruf > 0
            else None
        )

        if kullanilan_ay_sayisi == 0:
            olay_logla(
                logger,
                logging.INFO,
                "simulasyon_gecmis_veri_yok",
                "Tasarruf simülasyonu için geçmiş tam ay verisi bulunamadı.",
                kullanici_id=self.kullanici_id,
                baz_ay_sayisi=baz_ay_sayisi,
            )
        olay_logla(
            logger,
            logging.DEBUG,
            "arac_tasarruf_simulasyonu_tamamlandi",
            "Tasarruf simülasyonu hesaplandı.",
            kullanici_id=self.kullanici_id,
            kullanilan_ay_sayisi=kullanilan_ay_sayisi,
            vade_ay=vade_ay,
            hedefe_ulasilabilir_mi=hedefe_ulasilabilir,
            sure_ms=_gecen_ms(bas),
        )
        return TasarrufSimulasyonCiktisi(
            hedef_tutar_kurus=hedef_tutar_kurus,
            vade_ay=vade_ay,
            baz_ay_sayisi=baz_ay_sayisi,
            kullanilan_ay_sayisi=kullanilan_ay_sayisi,
            aylik_ortalama_gelir_kurus=aylik_ortalama_gelir,
            aylik_ortalama_gider_kurus=aylik_ortalama_gider,
            mevcut_aylik_tasarruf_kurus=mevcut_aylik_tasarruf,
            aylik_kesinti_kazanci_kurus=aylik_kesinti_kazanci,
            simulasyon_aylik_tasarruf_kurus=simulasyon_aylik_tasarruf,
            gereken_aylik_tasarruf_kurus=gereken_aylik_tasarruf,
            simulasyon_vade_sonu_birikim_kurus=simulasyon_vade_sonu,
            hedefe_ulasilabilir_mi=hedefe_ulasilabilir,
            aylik_acik_kurus=aylik_acik,
            tahmini_ulasma_ayi=tahmini_ulasma_ayi,
            kategori_etkileri=kategori_etkileri,
        )

    def _hesap_ve_kategori_dogrula(
        self,
        oturum: Session,
        hesap_id: int,
        kategori_id: int,
    ) -> tuple[Hesap, Kategori]:
        try:
            hesap = HesapServisi(oturum, self.kullanici_id).getir(hesap_id)
            kategori = KategoriServisi(oturum, self.kullanici_id).erisilebilir_getir(kategori_id)
        except HTTPException as hata:
            raise AracHatasi(hata.status_code, str(hata.detail)) from hata
        return hesap, kategori

    def islem_ekleme_taslagi_hazirla(
        self,
        hesap_id: int,
        kategori_id: int,
        tutar_kurus: int,
        tarih: date,
        aciklama: str = "",
    ) -> EylemTaslagi:
        """Veritabanına yazmadan yeni işlem ekleme taslağı doğrular ve hazırlar."""
        bas = time.monotonic()
        try:
            girdi: IslemOlusturGirdisi = _sema_dogrula(
                IslemOlusturGirdisi,
                hesap_id=hesap_id,
                kategori_id=kategori_id,
                tutar_kurus=tutar_kurus,
                tarih=tarih,
                aciklama=aciklama,
            )
            with self.oturum_fabrikasi() as oturum:
                hesap, kategori = self._hesap_ve_kategori_dogrula(
                    oturum,
                    girdi.hesap_id,
                    girdi.kategori_id,
                )
        except AracHatasi as hata:
            _arac_hatasi_firlat(
                hata.durum_kodu,
                hata.mesaj,
                arac="islem_ekleme_taslagi_hazirla",
                kullanici_id=self.kullanici_id,
            )
        except SQLAlchemyError as hata:
            olay_logla(
                logger,
                logging.ERROR,
                "arac_veritabani_hatasi",
                "İşlem taslağı doğrulanırken veritabanı hatası oluştu.",
                exc_info=True,
                arac="islem_ekleme_taslagi_hazirla",
                kullanici_id=self.kullanici_id,
                sure_ms=_gecen_ms(bas),
            )
            raise AracHatasi(500, "İşlem taslağı doğrulanırken veritabanı hatası oluştu.") from hata

        tutar_metni = kurus_tl_bicimle(girdi.tutar_kurus)
        yon_metni = "Gelir" if kategori.tur == "gelir" else "Gider"
        tarih_metni = girdi.tarih.isoformat()
        gosterim = {
            "Hesap": hesap.ad,
            "Kategori": kategori.ad,
            "Tür": yon_metni,
            "Tutar": tutar_metni,
            "Tarih": tarih_metni,
        }
        if girdi.aciklama:
            gosterim["Açıklama"] = girdi.aciklama

        olay_logla(
            logger,
            logging.DEBUG,
            "arac_taslak_hazirlandi",
            "İşlem ekleme taslağı hazırlandı.",
            kullanici_id=self.kullanici_id,
            eylem_turu="islem_olustur",
            hesap_id=hesap.id,
            kategori_id=kategori.id,
            sure_ms=_gecen_ms(bas),
        )
        return EylemTaslagi(
            eylem_turu="islem_olustur",
            ozet=(
                f"{hesap.ad} hesabına {tutar_metni} tutarında "
                f"{kategori.ad} ({kategori.tur}) işlemi eklenecek."
            ),
            yuk={
                "hesap_id": hesap.id,
                "kategori_id": kategori.id,
                "tutar_kurus": girdi.tutar_kurus,
                "tarih": tarih_metni,
                "aciklama": girdi.aciklama,
            },
            gosterim_alanlari=gosterim,
        )

    def butce_taslagi_hazirla(
        self,
        kategori_id: int,
        ay: str,
        sinir_kurus: int,
    ) -> EylemTaslagi:
        """Veritabanına yazmadan bütçe oluşturma veya güncelleme taslağı hazırlar."""
        bas = time.monotonic()
        try:
            girdi: ButceOlusturGirdisi = _sema_dogrula(
                ButceOlusturGirdisi,
                kategori_id=kategori_id,
                ay=ay,
                sinir_kurus=sinir_kurus,
            )
            _ay_coz_veya_hata(girdi.ay)

            with self.oturum_fabrikasi() as oturum:
                try:
                    kategori = KategoriServisi(oturum, self.kullanici_id).erisilebilir_getir(
                        girdi.kategori_id
                    )
                except HTTPException as hata:
                    raise AracHatasi(hata.status_code, str(hata.detail)) from hata

                if kategori.tur != "gider":
                    raise AracHatasi(422, "Bütçe yalnızca gider kategorileri için tanımlanabilir.")

                mevcut = oturum.scalar(
                    select(Butce).where(
                        Butce.kullanici_id == self.kullanici_id,
                        Butce.kategori_id == kategori.id,
                        Butce.ay == girdi.ay,
                    )
                )
        except AracHatasi as hata:
            _arac_hatasi_firlat(
                hata.durum_kodu,
                hata.mesaj,
                arac="butce_taslagi_hazirla",
                kullanici_id=self.kullanici_id,
            )
        except SQLAlchemyError as hata:
            olay_logla(
                logger,
                logging.ERROR,
                "arac_veritabani_hatasi",
                "Bütçe taslağı doğrulanırken veritabanı hatası oluştu.",
                exc_info=True,
                arac="butce_taslagi_hazirla",
                kullanici_id=self.kullanici_id,
                sure_ms=_gecen_ms(bas),
            )
            raise AracHatasi(500, "Bütçe taslağı doğrulanırken veritabanı hatası oluştu.") from hata

        yeni_metin = kurus_tl_bicimle(girdi.sinir_kurus)
        if mevcut is None:
            olay_logla(
                logger,
                logging.DEBUG,
                "arac_taslak_hazirlandi",
                "Bütçe oluşturma taslağı hazırlandı.",
                kullanici_id=self.kullanici_id,
                eylem_turu="butce_olustur",
                kategori_id=kategori.id,
                ay=girdi.ay,
                sure_ms=_gecen_ms(bas),
            )
            return EylemTaslagi(
                eylem_turu="butce_olustur",
                ozet=(
                    f"{girdi.ay} dönemi {kategori.ad} kategorisi için "
                    f"{yeni_metin} tutarında bütçe oluşturulacak."
                ),
                yuk={
                    "kategori_id": kategori.id,
                    "ay": girdi.ay,
                    "sinir_kurus": girdi.sinir_kurus,
                },
                gosterim_alanlari={
                    "Kategori": kategori.ad,
                    "Dönem": girdi.ay,
                    "Bütçe Sınırı": yeni_metin,
                },
            )

        eski_metin = kurus_tl_bicimle(mevcut.sinir_kurus)
        olay_logla(
            logger,
            logging.DEBUG,
            "arac_taslak_hazirlandi",
            "Bütçe güncelleme taslağı hazırlandı.",
            kullanici_id=self.kullanici_id,
            eylem_turu="butce_guncelle",
            kategori_id=kategori.id,
            ay=girdi.ay,
            mevcut_butce_id=mevcut.id,
            sure_ms=_gecen_ms(bas),
        )
        return EylemTaslagi(
            eylem_turu="butce_guncelle",
            ozet=(
                f"{girdi.ay} dönemi {kategori.ad} bütçesi "
                f"{eski_metin} → {yeni_metin} olarak güncellenecek."
            ),
            yuk={
                "mevcut_butce_id": mevcut.id,
                "kategori_id": kategori.id,
                "ay": girdi.ay,
                "eski_sinir_kurus": mevcut.sinir_kurus,
                "yeni_sinir_kurus": girdi.sinir_kurus,
            },
            gosterim_alanlari={
                "Kategori": kategori.ad,
                "Dönem": girdi.ay,
                "Mevcut Sınır": eski_metin,
                "Yeni Sınır": yeni_metin,
            },
        )

    def tekrarlayan_islem_taslagi_hazirla(
        self,
        hesap_id: int,
        kategori_id: int,
        tutar_kurus: int,
        gun: int,
        baslangic_ayi: str,
        bitis_ayi: str | None = None,
        aciklama: str = "",
    ) -> EylemTaslagi:
        """Veritabanına yazmadan tekrarlayan işlem kuralı taslağını doğrular ve hazırlar."""
        bas = time.monotonic()
        try:
            girdi: TekrarlayanIslemGirdisi = _sema_dogrula(
                TekrarlayanIslemGirdisi,
                hesap_id=hesap_id,
                kategori_id=kategori_id,
                tutar_kurus=tutar_kurus,
                gun=gun,
                baslangic_ayi=baslangic_ayi,
                bitis_ayi=bitis_ayi,
                aciklama=aciklama,
            )
            try:
                TekrarlayanIslemServisi._ay_araligi_dogrula(girdi.baslangic_ayi, girdi.bitis_ayi)
            except HTTPException as hata:
                raise AracHatasi(hata.status_code, str(hata.detail)) from hata

            with self.oturum_fabrikasi() as oturum:
                hesap, kategori = self._hesap_ve_kategori_dogrula(
                    oturum,
                    girdi.hesap_id,
                    girdi.kategori_id,
                )
                try:
                    TekrarlayanIslemServisi(oturum, self.kullanici_id)._yinelenen_kural_kontrolu(girdi)
                except HTTPException as hata:
                    raise AracHatasi(hata.status_code, str(hata.detail)) from hata
        except AracHatasi as hata:
            _arac_hatasi_firlat(
                hata.durum_kodu,
                hata.mesaj,
                arac="tekrarlayan_islem_taslagi_hazirla",
                kullanici_id=self.kullanici_id,
            )
        except SQLAlchemyError as hata:
            olay_logla(
                logger,
                logging.ERROR,
                "arac_veritabani_hatasi",
                "Tekrarlayan işlem taslağı doğrulanırken veritabanı hatası oluştu.",
                exc_info=True,
                arac="tekrarlayan_islem_taslagi_hazirla",
                kullanici_id=self.kullanici_id,
                sure_ms=_gecen_ms(bas),
            )
            raise AracHatasi(
                500,
                "Tekrarlayan işlem taslağı doğrulanırken veritabanı hatası oluştu.",
            ) from hata

        tutar_metni = kurus_tl_bicimle(girdi.tutar_kurus)
        yon_metni = "Gelir" if kategori.tur == "gelir" else "Gider"
        gosterim = {
            "Hesap": hesap.ad,
            "Kategori": kategori.ad,
            "Tür": yon_metni,
            "Tutar": tutar_metni,
            "Gün": f"Her ayın {girdi.gun}. günü",
            "Başlangıç Ayı": girdi.baslangic_ayi,
            "Bitiş Ayı": girdi.bitis_ayi or "Süresiz",
        }
        if girdi.aciklama:
            gosterim["Açıklama"] = girdi.aciklama

        olay_logla(
            logger,
            logging.DEBUG,
            "arac_taslak_hazirlandi",
            "Tekrarlayan işlem taslağı hazırlandı.",
            kullanici_id=self.kullanici_id,
            eylem_turu="tekrarlayan_olustur",
            hesap_id=hesap.id,
            kategori_id=kategori.id,
            sure_ms=_gecen_ms(bas),
        )
        return EylemTaslagi(
            eylem_turu="tekrarlayan_olustur",
            ozet=(
                f"{hesap.ad} hesabında her ayın {girdi.gun}. günü {tutar_metni} tutarında "
                f"{kategori.ad} ({kategori.tur}) tekrarlayan kuralı oluşturulacak."
            ),
            yuk={
                "hesap_id": hesap.id,
                "kategori_id": kategori.id,
                "tutar_kurus": girdi.tutar_kurus,
                "gun": girdi.gun,
                "baslangic_ayi": girdi.baslangic_ayi,
                "bitis_ayi": girdi.bitis_ayi,
                "aciklama": girdi.aciklama,
                "etkin": girdi.etkin,
            },
            gosterim_alanlari=gosterim,
        )

    def eylem_yurut(self, taslak: EylemTaslagi) -> EylemSonucu:
        """Onaylanan yazma taslağını LLM çağrısı olmadan deterministik olarak veritabanına işler."""
        bas = time.monotonic()
        olay_logla(
            logger,
            logging.INFO,
            "eylem_yurutme_basladi",
            "Onaylanan eylem yürütülüyor.",
            kullanici_id=self.kullanici_id,
            eylem_turu=taslak.eylem_turu,
        )
        try:
            with self.oturum_fabrikasi() as oturum:
                if taslak.eylem_turu == "islem_olustur":
                    girdi = IslemOlusturGirdisi.model_validate(taslak.yuk)
                    kayit = IslemServisi(oturum, self.kullanici_id).olustur(girdi)
                    sonuc = EylemSonucu(
                        basarili=True,
                        eylem_turu=taslak.eylem_turu,
                        kayit_id=kayit.id,
                        mesaj=f"İşlem kaydedildi ({kurus_tl_bicimle(kayit.tutar_kurus)}).",
                    )
                elif taslak.eylem_turu == "butce_olustur":
                    girdi = ButceOlusturGirdisi.model_validate(taslak.yuk)
                    kayit = ButceServisi(oturum, self.kullanici_id).olustur(girdi)
                    sonuc = EylemSonucu(
                        basarili=True,
                        eylem_turu=taslak.eylem_turu,
                        kayit_id=kayit.id,
                        mesaj=(
                            f"{kayit.ay} {kayit.kategori_ad} bütçesi oluşturuldu "
                            f"({kurus_tl_bicimle(kayit.sinir_kurus)})."
                        ),
                    )
                elif taslak.eylem_turu == "butce_guncelle":
                    butce_id = taslak.yuk.get("mevcut_butce_id")
                    if isinstance(butce_id, bool) or not isinstance(butce_id, int) or butce_id <= 0:
                        raise AracHatasi(422, "Güncellenecek bütçe kimliği geçersiz.")
                    girdi = ButceGuncelleGirdisi.model_validate(
                        {"sinir_kurus": taslak.yuk.get("yeni_sinir_kurus")}
                    )
                    kayit = ButceServisi(oturum, self.kullanici_id).guncelle(butce_id, girdi)
                    sonuc = EylemSonucu(
                        basarili=True,
                        eylem_turu=taslak.eylem_turu,
                        kayit_id=kayit.id,
                        mesaj=(
                            f"{kayit.ay} {kayit.kategori_ad} bütçesi güncellendi "
                            f"({kurus_tl_bicimle(kayit.sinir_kurus)})."
                        ),
                    )
                elif taslak.eylem_turu == "tekrarlayan_olustur":
                    girdi = TekrarlayanIslemGirdisi.model_validate(taslak.yuk)
                    kayit = TekrarlayanIslemServisi(oturum, self.kullanici_id).olustur(girdi)
                    sonuc = EylemSonucu(
                        basarili=True,
                        eylem_turu=taslak.eylem_turu,
                        kayit_id=kayit.id,
                        mesaj=(
                            "Tekrarlayan işlem kuralı oluşturuldu "
                            f"({kurus_tl_bicimle(kayit.tutar_kurus)})."
                        ),
                    )
                else:
                    raise AracHatasi(422, f"Desteklenmeyen eylem türü: {taslak.eylem_turu}")

            olay_logla(
                logger,
                logging.INFO,
                "eylem_yurutme_basarili",
                "Onaylanan eylem başarıyla yürütüldü.",
                kullanici_id=self.kullanici_id,
                eylem_turu=taslak.eylem_turu,
                kayit_id=sonuc.kayit_id,
                sure_ms=_gecen_ms(bas),
            )
            return sonuc
        except AracHatasi as hata:
            olay_logla(
                logger,
                logging.WARNING,
                "eylem_yurutme_alan_hatasi",
                "Eylem alan doğrulama hatasıyla reddedildi.",
                kullanici_id=self.kullanici_id,
                eylem_turu=taslak.eylem_turu,
                hata_kodu=hata.durum_kodu,
                hata_mesaji=hata.mesaj,
                sure_ms=_gecen_ms(bas),
            )
            return EylemSonucu(
                basarili=False,
                eylem_turu=taslak.eylem_turu,
                kayit_id=None,
                mesaj=hata.mesaj,
                hata_kodu=hata.durum_kodu,
            )
        except HTTPException as hata:
            mesaj = str(hata.detail)
            olay_logla(
                logger,
                logging.WARNING,
                "eylem_yurutme_alan_hatasi",
                "Eylem servis hatasıyla reddedildi.",
                kullanici_id=self.kullanici_id,
                eylem_turu=taslak.eylem_turu,
                hata_kodu=hata.status_code,
                hata_mesaji=mesaj,
                sure_ms=_gecen_ms(bas),
            )
            return EylemSonucu(
                basarili=False,
                eylem_turu=taslak.eylem_turu,
                kayit_id=None,
                mesaj=mesaj,
                hata_kodu=hata.status_code,
            )
        except ValidationError as hata:
            mesaj = _pydantic_hata_mesaji(hata)
            olay_logla(
                logger,
                logging.WARNING,
                "eylem_yurutme_alan_hatasi",
                "Eylem yükü doğrulama hatası.",
                kullanici_id=self.kullanici_id,
                eylem_turu=taslak.eylem_turu,
                hata_kodu=422,
                hata_mesaji=mesaj,
                sure_ms=_gecen_ms(bas),
            )
            return EylemSonucu(
                basarili=False,
                eylem_turu=taslak.eylem_turu,
                kayit_id=None,
                mesaj=mesaj,
                hata_kodu=422,
            )
        except IntegrityError:
            olay_logla(
                logger,
                logging.WARNING,
                "eylem_yurutme_kisit_hatasi",
                "Eylem veritabanı kısıt veya çakışma hatası verdi.",
                exc_info=True,
                kullanici_id=self.kullanici_id,
                eylem_turu=taslak.eylem_turu,
                sure_ms=_gecen_ms(bas),
            )
            return EylemSonucu(
                basarili=False,
                eylem_turu=taslak.eylem_turu,
                kayit_id=None,
                mesaj="Veritabanı kısıtı veya çakışma nedeniyle eylem tamamlanamadı.",
                hata_kodu=409,
            )
        except SQLAlchemyError as hata:
            olay_logla(
                logger,
                logging.ERROR,
                "eylem_yurutme_sistem_hatasi",
                "Eylem yürütülürken veritabanı hatası oluştu.",
                exc_info=True,
                kullanici_id=self.kullanici_id,
                eylem_turu=taslak.eylem_turu,
                hata_turu=type(hata).__name__,
                sure_ms=_gecen_ms(bas),
            )
            return EylemSonucu(
                basarili=False,
                eylem_turu=taslak.eylem_turu,
                kayit_id=None,
                mesaj="Eylem yürütülürken beklenmeyen bir sistem hatası oluştu.",
                hata_kodu=500,
            )
        except Exception as hata:  # noqa: BLE001
            olay_logla(
                logger,
                logging.ERROR,
                "eylem_yurutme_sistem_hatasi",
                "Eylem yürütülürken beklenmeyen bir hata oluştu.",
                exc_info=True,
                kullanici_id=self.kullanici_id,
                eylem_turu=taslak.eylem_turu,
                hata_turu=type(hata).__name__,
                sure_ms=_gecen_ms(bas),
            )
            return EylemSonucu(
                basarili=False,
                eylem_turu=taslak.eylem_turu,
                kayit_id=None,
                mesaj="Eylem yürütülürken beklenmeyen bir sistem hatası oluştu.",
                hata_kodu=500,
            )
