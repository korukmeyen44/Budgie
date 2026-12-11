import csv
import hashlib
import io
import math
import re
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Literal

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

AZAMI_DOSYA_BOYUTU = 5 * 1024 * 1024  # 5 MB
_BASLIK_TARAMA_SINIRI = 30

_TURKCE_SADALESTIRME = str.maketrans(
    {
        "İ": "i",
        "I": "i",
        "ı": "i",
        "Ş": "s",
        "ş": "s",
        "Ğ": "g",
        "ğ": "g",
        "Ü": "u",
        "ü": "u",
        "Ö": "o",
        "ö": "o",
        "Ç": "c",
        "ç": "c",
    }
)

_ALT_BILGI_ONEKLERI = (
    "sicil numarasi:",
    "ticaret unvani:",
    "ticari merkez adresi:",
    "internet sitesi adresi:",
)

_GELIR_DEGERLERI = {"a", "alacak", "gelir", "credit", "+"}
_GIDER_DEGERLERI = {"b", "borc", "gider", "debit", "-"}

_ISO_TARIH_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
_TR_TARIH_RE = re.compile(r"^(\d{1,2})[./](\d{1,2})[./](\d{4})$")


@dataclass(frozen=True)
class SatirHatasi:
    satir_no: int
    mesaj: str


@dataclass(frozen=True)
class AyristirilanSatir:
    satir_no: int
    tarih: date
    tutar_kurus: int
    tur: Literal["gelir", "gider"]
    aciklama: str
    banka_islem_no: str
    islem_tipi: str
    satir_parmak_izi: str


@dataclass(frozen=True)
class AyristirmaSonucu:
    bicim: Literal["csv", "xlsx"]
    sablon: Literal["vakifbank", "genel"]
    dosya_sha256: str
    satirlar: list[AyristirilanSatir]


class DokumHatasi(Exception):
    """Döküm dosyası veya satırları geçersiz olduğunda fırlatılır."""

    def __init__(self, mesaj: str, satir_hatalari: list[SatirHatasi] | None = None) -> None:
        super().__init__(mesaj)
        self.mesaj = mesaj
        self.satir_hatalari = satir_hatalari or []


@dataclass(frozen=True)
class _SutunHaritasi:
    baslik_satir_indeksi: int
    sablon: Literal["vakifbank", "genel"]
    tarih_idx: int
    tutar_idx: int
    aciklama_idx: int | None
    islem_idx: int | None
    tur_idx: int | None
    islem_no_idx: int | None


def metin_normallestir(metin: str) -> str:
    """Türkçe karakterleri ASCII karşılıklarına indirger ve boşlukları tekler."""
    temiz = metin.translate(_TURKCE_SADALESTIRME).replace("\u0307", "").lower()
    return " ".join(temiz.split())


def _hucre_metni(deger: object) -> str:
    if deger is None:
        return ""
    if isinstance(deger, bool):
        return str(deger)
    if isinstance(deger, float) and deger.is_integer():
        return str(int(deger))
    return " ".join(str(deger).split())


def tarih_coz(deger: object) -> date | None:
    """Excel tarih nesnesi veya DD.MM.YYYY / YYYY-MM-DD metninden tarih çözer."""
    if deger is None or isinstance(deger, bool):
        return None
    if isinstance(deger, datetime):
        return deger.date()
    if isinstance(deger, date):
        return deger
    if not isinstance(deger, str):
        return None

    temiz = " ".join(deger.split())
    if not temiz:
        return None

    ilk_parca = temiz.split(" ")[0]
    iso_eslesme = _ISO_TARIH_RE.match(ilk_parca)
    if iso_eslesme:
        try:
            yil, ay, gun = map(int, iso_eslesme.groups())
            return date(yil, ay, gun)
        except ValueError:
            return None

    tr_eslesme = _TR_TARIH_RE.match(ilk_parca)
    if tr_eslesme:
        try:
            gun, ay, yil = map(int, tr_eslesme.groups())
            return date(yil, ay, gun)
        except ValueError:
            return None

    return None


def _ondalik_metni_ayristir(isaretsiz: str) -> Decimal | None:
    if not isaretsiz or not re.fullmatch(r"[0-9.,]+", isaretsiz):
        return None
    if not any(karakter.isdigit() for karakter in isaretsiz):
        return None

    virgul_sayisi = isaretsiz.count(",")
    nokta_sayisi = isaretsiz.count(".")

    if virgul_sayisi > 0 and nokta_sayisi > 0:
        if isaretsiz.rfind(".") > isaretsiz.rfind(","):
            # EN biçimi: 6,000.00
            duz = isaretsiz.replace(",", "")
        else:
            # TR biçimi: 54.428,14
            duz = isaretsiz.replace(".", "").replace(",", ".")
    elif virgul_sayisi > 0:
        if virgul_sayisi == 1:
            sol, sag = isaretsiz.split(",")
            if not sol or not sag:
                return None
            if len(sag) in (1, 2):
                duz = f"{sol}.{sag}"
            elif len(sag) == 3 and 1 <= len(sol) <= 3:
                duz = f"{sol}{sag}"
            else:
                return None
        else:
            parcalar = isaretsiz.split(",")
            if not all(parcalar) or not all(len(p) == 3 for p in parcalar[1:]):
                return None
            duz = "".join(parcalar)
    elif nokta_sayisi > 0:
        if nokta_sayisi == 1:
            sol, sag = isaretsiz.split(".")
            if not sol or not sag:
                return None
            if len(sag) in (1, 2):
                duz = isaretsiz
            elif len(sag) == 3 and sol != "0" and 1 <= len(sol) <= 3:
                duz = f"{sol}{sag}"
            else:
                return None
        else:
            parcalar = isaretsiz.split(".")
            if not all(parcalar) or not all(len(p) == 3 for p in parcalar[1:]):
                return None
            duz = "".join(parcalar)
    else:
        duz = isaretsiz

    try:
        return Decimal(duz)
    except InvalidOperation:
        return None


def tutar_kurusa_cevir(deger: object) -> tuple[int, bool] | None:
    """Sayı veya TR/EN parasal metni (işaretli_kuruş, açık_artı_var_mı) çiftine çevirir."""
    if deger is None or isinstance(deger, bool):
        return None

    if isinstance(deger, (int, float, Decimal)):
        if isinstance(deger, float) and not math.isfinite(deger):
            return None
        try:
            ondalik = Decimal(str(deger))
        except InvalidOperation:
            return None
        kurus = int((ondalik * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        return kurus, False

    if not isinstance(deger, str):
        return None

    temiz = deger.strip()
    if not temiz:
        return None

    # Para birimi ve boşlukları temizle
    temiz = re.sub(r"(?i)\b(?:tl|try)\b", "", temiz).replace("₺", "").strip()
    temiz = temiz.replace(" ", "")
    if not temiz:
        return None

    acik_arti = False
    eksi = False
    if temiz[0] == "+":
        acik_arti = True
        temiz = temiz[1:]
    elif temiz[0] == "-":
        eksi = True
        temiz = temiz[1:]

    ondalik = _ondalik_metni_ayristir(temiz)
    if ondalik is None:
        return None

    kurus = int((ondalik * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    if eksi:
        kurus = -kurus
    return kurus, acik_arti


def _aciklama_birlestir(islem_tipi: str, aciklama: str) -> str:
    temiz_tip = " ".join(islem_tipi.split())
    temiz_aciklama = " ".join(aciklama.split())

    if temiz_tip and temiz_aciklama:
        if metin_normallestir(temiz_tip) in metin_normallestir(temiz_aciklama):
            birlesik = temiz_aciklama
        else:
            birlesik = f"{temiz_tip} - {temiz_aciklama}"
    else:
        birlesik = temiz_tip or temiz_aciklama

    return birlesik[:500]


def _sutun_bul(basliklar: list[str], adaylar: tuple[str, ...]) -> int | None:
    for aday in adaylar:
        if aday in basliklar:
            return basliklar.index(aday)
    return None


def _baslik_satirini_bul(satirlar: list[list[object]]) -> _SutunHaritasi | None:
    for indeks, satir in enumerate(satirlar[:_BASLIK_TARAMA_SINIRI]):
        norm_hucreler = [metin_normallestir(_hucre_metni(h)) for h in satir]
        if not any(norm_hucreler):
            continue

        tutar_idx = _sutun_bul(norm_hucreler, ("tutar", "miktar", "amount"))
        if tutar_idx is None:
            continue

        tarih_idx = _sutun_bul(
            norm_hucreler,
            (
                "islem tarihi",
                "tarih",
                "hareket tarih",
                "hareket tarihi",
                "date",
                "transaction date",
            ),
        )
        if tarih_idx is None:
            continue

        aciklama_idx = _sutun_bul(
            norm_hucreler,
            ("aciklama", "description", "detay"),
        )
        islem_idx = _sutun_bul(
            norm_hucreler,
            ("islem", "islem tipi", "islem turu"),
        )
        tur_idx = _sutun_bul(
            norm_hucreler,
            ("b/a", "tur", "yon", "type", "borc/alacak"),
        )
        islem_no_idx = _sutun_bul(
            norm_hucreler,
            ("islem no", "referans", "ref no", "fis no"),
        )

        vakifbank_isareti = any(
            anahtar in norm_hucreler
            for anahtar in ("b/a", "islem no", "fis no", "hesap no", "hareket tarih")
        )
        if vakifbank_isareti and (aciklama_idx is not None or islem_idx is not None):
            sablon: Literal["vakifbank", "genel"] = "vakifbank"
        else:
            sablon = "genel"

        return _SutunHaritasi(
            baslik_satir_indeksi=indeks,
            sablon=sablon,
            tarih_idx=tarih_idx,
            tutar_idx=tutar_idx,
            aciklama_idx=aciklama_idx,
            islem_idx=islem_idx,
            tur_idx=tur_idx,
            islem_no_idx=islem_no_idx,
        )

    return None


def _alt_bilgi_satiri_mi(
    hucreler: list[object],
    harita: _SutunHaritasi,
) -> bool:
    if harita.sablon != "vakifbank":
        return False

    tarih_bos = harita.tarih_idx >= len(hucreler) or not _hucre_metni(hucreler[harita.tarih_idx])
    tutar_bos = harita.tutar_idx >= len(hucreler) or not _hucre_metni(hucreler[harita.tutar_idx])
    if not (tarih_bos and tutar_bos):
        return False

    dolu_metinler = [metin_normallestir(_hucre_metni(h)) for h in hucreler if _hucre_metni(h)]
    if not dolu_metinler:
        return True

    ilk = dolu_metinler[0]
    return any(ilk.startswith(onek) for onek in _ALT_BILGI_ONEKLERI)


def _xlsx_satirlari_oku(icerik: bytes) -> list[list[object]]:
    try:
        calisma_kitabi = load_workbook(
            io.BytesIO(icerik),
            read_only=True,
            data_only=True,
        )
    except (InvalidFileException, KeyError, OSError, ValueError, EOFError) as hata:
        raise DokumHatasi(
            "Excel (.xlsx) dosyası açılamadı veya geçersiz biçimde."
        ) from hata
    except Exception as hata:
        raise DokumHatasi(
            "Excel (.xlsx) dosyası açılamadı veya geçersiz biçimde."
        ) from hata

    try:
        if not calisma_kitabi.sheetnames:
            raise DokumHatasi("Excel dosyasında okunabilir bir çalışma sayfası yok.")
        sayfa = calisma_kitabi[calisma_kitabi.sheetnames[0]]
        return [list(satir) for satir in sayfa.iter_rows(values_only=True)]
    finally:
        calisma_kitabi.close()


def _csv_satirlari_oku(icerik: bytes) -> tuple[list[list[object]], _SutunHaritasi]:
    metin: str | None = None
    for kodlama in ("utf-8-sig", "utf-8", "cp1254", "iso-8859-9"):
        try:
            metin = icerik.decode(kodlama)
            break
        except UnicodeDecodeError:
            continue

    if metin is None or not metin.strip():
        raise DokumHatasi("CSV dosyası okunamadı veya boş.")

    for ayirici in (";", ",", "\t"):
        satirlar: list[list[object]] = list(csv.reader(io.StringIO(metin), delimiter=ayirici))
        harita = _baslik_satirini_bul(satirlar)
        if harita is not None:
            return satirlar, harita

    raise DokumHatasi(
        "CSV dosyasında beklenen sütun başlıkları (Tarih ve Tutar) bulunamadı."
    )


def _hucre_al(satir: list[object], idx: int | None) -> object:
    if idx is None or idx >= len(satir):
        return None
    return satir[idx]


def dokum_ayristir(dosya_adi: str, icerik: bytes) -> AyristirmaSonucu:
    """Bankadan alınan .xlsx veya .csv dökümünü doğrulayıp işlem satırlarına dönüştürür."""
    uzanti = Path(dosya_adi or "").suffix.lower()
    if uzanti == ".xlsx":
        bicim: Literal["csv", "xlsx"] = "xlsx"
    elif uzanti == ".csv":
        bicim = "csv"
    else:
        raise DokumHatasi(
            "Desteklenmeyen dosya türü. Yalnızca .xlsx ve .csv dosyaları yüklenebilir."
        )

    if not icerik:
        raise DokumHatasi("Yüklenen hesap dökümü dosyası boş.")

    if len(icerik) > AZAMI_DOSYA_BOYUTU:
        raise DokumHatasi("Dosya boyutu en fazla 5 MB olabilir.")

    dosya_sha256 = hashlib.sha256(icerik).hexdigest()

    if bicim == "xlsx":
        satirlar = _xlsx_satirlari_oku(icerik)
        harita = _baslik_satirini_bul(satirlar)
        if harita is None:
            raise DokumHatasi(
                "Excel dosyasında beklenen sütun başlıkları (Tarih ve Tutar) bulunamadı."
            )
    else:
        satirlar, harita = _csv_satirlari_oku(icerik)

    satir_hatalari: list[SatirHatasi] = []
    ham_satirlar: list[tuple[int, date, int, Literal["gelir", "gider"], str, str, str]] = []

    for indeks in range(harita.baslik_satir_indeksi + 1, len(satirlar)):
        hucreler = satirlar[indeks]
        satir_no = indeks + 1

        if not any(_hucre_metni(h) for h in hucreler):
            continue
        if _alt_bilgi_satiri_mi(hucreler, harita):
            continue

        tarih = tarih_coz(_hucre_al(hucreler, harita.tarih_idx))
        if tarih is None:
            satir_hatalari.append(
                SatirHatasi(satir_no=satir_no, mesaj="Geçerli bir işlem tarihi bulunamadı.")
            )
            continue

        tutar_sonucu = tutar_kurusa_cevir(_hucre_al(hucreler, harita.tutar_idx))
        if tutar_sonucu is None:
            satir_hatalari.append(
                SatirHatasi(satir_no=satir_no, mesaj="Tutar okunamadı veya geçersiz.")
            )
            continue

        isaretli_kurus, acik_arti = tutar_sonucu
        if isaretli_kurus == 0:
            satir_hatalari.append(
                SatirHatasi(satir_no=satir_no, mesaj="İşlem tutarı sıfır olamaz.")
            )
            continue

        tur_ham = _hucre_metni(_hucre_al(hucreler, harita.tur_idx))
        if tur_ham:
            norm_tur = metin_normallestir(tur_ham)
            if norm_tur in _GELIR_DEGERLERI:
                tur: Literal["gelir", "gider"] = "gelir"
            elif norm_tur in _GIDER_DEGERLERI:
                tur = "gider"
            else:
                satir_hatalari.append(
                    SatirHatasi(
                        satir_no=satir_no,
                        mesaj=f"Geçersiz işlem yönü değeri: '{tur_ham}'.",
                    )
                )
                continue

            if isaretli_kurus < 0 and tur == "gelir":
                satir_hatalari.append(
                    SatirHatasi(
                        satir_no=satir_no,
                        mesaj="Negatif tutarlı satır alacak (gelir) olarak işaretlenemez.",
                    )
                )
                continue
            if isaretli_kurus > 0 and tur == "gider" and (
                harita.sablon == "vakifbank" or acik_arti
            ):
                satir_hatalari.append(
                    SatirHatasi(
                        satir_no=satir_no,
                        mesaj="Pozitif tutarlı VakıfBank satırı borç (gider) olarak işaretlenemez.",
                    )
                )
                continue
        else:
            tur = "gelir" if isaretli_kurus > 0 else "gider"

        tutar_kurus = abs(isaretli_kurus)
        islem_tipi = _hucre_metni(_hucre_al(hucreler, harita.islem_idx))
        ham_aciklama = _hucre_metni(_hucre_al(hucreler, harita.aciklama_idx))
        aciklama = _aciklama_birlestir(islem_tipi, ham_aciklama)
        banka_islem_no = _hucre_metni(_hucre_al(hucreler, harita.islem_no_idx))[:64]

        ham_satirlar.append(
            (satir_no, tarih, tutar_kurus, tur, aciklama, banka_islem_no, islem_tipi)
        )

    if satir_hatalari:
        ornek_hatalar = "; ".join(
            f"Satır {h.satir_no}: {h.mesaj}" for h in satir_hatalari[:5]
        )
        ek_sayi = len(satir_hatalari) - 5
        ek_metin = f" (+{ek_sayi} hata daha)" if ek_sayi > 0 else ""
        raise DokumHatasi(
            f"Hesap dökümünde hatalı satırlar bulundu: {ornek_hatalar}{ek_metin}",
            satir_hatalari=satir_hatalari,
        )

    if not ham_satirlar:
        raise DokumHatasi("Dosyada aktarılacak geçerli işlem satırı bulunamadı.")

    tekrar_sayaci: Counter[tuple[date, int, str, str, str]] = Counter()
    ayristirilanlar: list[AyristirilanSatir] = []

    for satir_no, tarih, tutar_kurus, tur, aciklama, banka_islem_no, islem_tipi in ham_satirlar:
        norm_aciklama = metin_normallestir(aciklama)
        anahtar = (tarih, tutar_kurus, tur, banka_islem_no, norm_aciklama)
        tekrar_sayaci[anahtar] += 1
        tekrar_no = tekrar_sayaci[anahtar]

        parmak_izi_kaynagi = (
            f"{tarih.isoformat()}|{tutar_kurus}|{tur}|{banka_islem_no}|{norm_aciklama}|{tekrar_no}"
        )
        parmak_izi = hashlib.sha256(parmak_izi_kaynagi.encode("utf-8")).hexdigest()

        ayristirilanlar.append(
            AyristirilanSatir(
                satir_no=satir_no,
                tarih=tarih,
                tutar_kurus=tutar_kurus,
                tur=tur,
                aciklama=aciklama,
                banka_islem_no=banka_islem_no,
                islem_tipi=islem_tipi,
                satir_parmak_izi=parmak_izi,
            )
        )

    return AyristirmaSonucu(
        bicim=bicim,
        sablon=harita.sablon,
        dosya_sha256=dosya_sha256,
        satirlar=ayristirilanlar,
    )
