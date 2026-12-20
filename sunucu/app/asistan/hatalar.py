"""Asistan katmanı için yapılandırılmış hata hiyerarşisi ve LLM hata sınıflandırıcısı."""

import sqlite3
from typing import Any

from .gunluk import hassas_metin_maskele


class AsistanHatasi(Exception):
    """Tüm asistan özel hatalarının taban sınıfı."""

    kod: str = "asistan_hatasi"
    durum_kodu: int = 500
    yeniden_denenebilir: bool = False
    varsayilan_mesaj: str = "Asistan işlemi sırasında beklenmeyen bir hata oluştu."

    def __init__(
        self,
        mesaj: str | None = None,
        *,
        kod: str | None = None,
        durum_kodu: int | None = None,
        yeniden_denenebilir: bool | None = None,
        detay: str | None = None,
    ) -> None:
        self.mesaj = mesaj if mesaj is not None else self.varsayilan_mesaj
        self.kod = kod if kod is not None else self.__class__.kod
        self.durum_kodu = durum_kodu if durum_kodu is not None else self.__class__.durum_kodu
        self.yeniden_denenebilir = (
            yeniden_denenebilir
            if yeniden_denenebilir is not None
            else self.__class__.yeniden_denenebilir
        )
        self.detay = hassas_metin_maskele(detay) if detay else None
        super().__init__(self.mesaj)


class AsistanYapilandirmaHatasi(AsistanHatasi):
    """Asistan LLM sağlayıcısı yapılandırması eksik veya geçersiz olduğunda fırlatılır."""

    kod = "yapilandirma_hatasi"
    durum_kodu = 503
    yeniden_denenebilir = False
    varsayilan_mesaj = "Asistan yapılandırması eksik veya geçersiz."


class AsistanKimlikHatasi(AsistanHatasi):
    """Sağlayıcı API anahtarı geçersiz veya yetkisiz olduğunda fırlatılır."""

    kod = "llm_kimlik_hatasi"
    durum_kodu = 503
    yeniden_denenebilir = False
    varsayilan_mesaj = (
        "Yapay zekâ sağlayıcısı kimlik doğrulaması başarısız oldu. "
        "API anahtarını ve yetkilerini kontrol edin."
    )


class AsistanKotaHatasi(AsistanHatasi):
    """LLM sağlayıcısı hız/kota sınırına ulaştığında fırlatılır."""

    kod = "llm_kota_asimi"
    durum_kodu = 429
    yeniden_denenebilir = True
    varsayilan_mesaj = (
        "Yapay zekâ sağlayıcısı istek veya kota sınırına ulaştı. "
        "Lütfen kısa bir süre sonra tekrar deneyin."
    )


class AsistanModelBulunamadiHatasi(AsistanHatasi):
    """Yapılandırılan LLM modeli bulunamadığında veya kullanılamadığında fırlatılır."""

    kod = "llm_model_bulunamadi"
    durum_kodu = 503
    yeniden_denenebilir = False
    varsayilan_mesaj = "Yapılandırılan yapay zekâ modeli bulunamadı veya kullanılamıyor."


class AsistanZamanAsimiHatasi(AsistanHatasi):
    """LLM çağrısı veya graf yürütmesi zaman aşımına uğradığında fırlatılır."""

    kod = "zaman_asimi"
    durum_kodu = 504
    yeniden_denenebilir = True
    varsayilan_mesaj = "Asistan yanıt süresi aşıldı. Lütfen tekrar deneyin."


class AsistanBaglantiHatasi(AsistanHatasi):
    """LLM servisine ağ bağlantısı kurulamadığında veya 5xx döndüğünde fırlatılır."""

    kod = "llm_baglanti_hatasi"
    durum_kodu = 503
    yeniden_denenebilir = True
    varsayilan_mesaj = (
        "Yapay zekâ servisine şu anda ulaşılamıyor. Lütfen biraz sonra tekrar deneyin."
    )


class AsistanGuvenlikEngeliHatasi(AsistanHatasi):
    """İstek veya yanıt LLM güvenlik politikaları tarafından engellendiğinde fırlatılır."""

    kod = "llm_guvenlik_engeli"
    durum_kodu = 422
    yeniden_denenebilir = False
    varsayilan_mesaj = (
        "İstek veya yanıt yapay zekâ güvenlik politikaları nedeniyle engellendi."
    )


class AsistanCiktiHatasi(AsistanHatasi):
    """LLM beklenen yapısal çıktıyı veya geçerli JSON biçimini üretmediğinde fırlatılır."""

    kod = "llm_gecersiz_cikti"
    durum_kodu = 502
    yeniden_denenebilir = True
    varsayilan_mesaj = (
        "Yapay zekâ modeli beklenen biçimde yanıt üretemedi. Lütfen sorunuzu tekrar deneyin."
    )


class AsistanDepolamaHatasi(AsistanHatasi):
    """SQLite checkpoint veya uygulama veritabanı hatası oluştuğunda fırlatılır."""

    kod = "depolama_hatasi"
    durum_kodu = 500
    yeniden_denenebilir = True
    varsayilan_mesaj = "Asistan veritabanı veya oturum belleği işlemi sırasında hata oluştu."


class AsistanGrafHatasi(AsistanHatasi):
    """Sınıflandırılamayan graf çalıştırma hatalarında fırlatılır."""

    kod = "graf_hatasi"
    durum_kodu = 500
    yeniden_denenebilir = False
    varsayilan_mesaj = "Asistan yanıt üretirken beklenmeyen bir hata oluştu."


_ZAMAN_ASIMI_SINIFLARI = frozenset(
    {"TimeoutError", "DeadlineExceeded", "ReadTimeout", "ConnectTimeout", "TimeoutException"}
)
_KIMLIK_SINIFLARI = frozenset(
    {"Unauthenticated", "PermissionDenied", "AuthenticationError"}
)
_KOTA_SINIFLARI = frozenset(
    {"ResourceExhausted", "RateLimitError", "TooManyRequests"}
)
_GUVENLIK_SINIFLARI = frozenset(
    {"BlockedPromptException", "StopCandidateException"}
)
_CIKTI_SINIFLARI = frozenset(
    {"OutputParserException", "ValidationError", "JSONDecodeError"}
)
_DEPOLAMA_SINIFLARI = frozenset(
    {"SQLAlchemyError", "OperationalError", "DatabaseError", "IntegrityError"}
)
_BAGLANTI_SINIFLARI = frozenset(
    {
        "ServiceUnavailable",
        "InternalServerError",
        "APIConnectionError",
        "ConnectError",
        "ConnectionError",
        "ConnectionResetError",
        "OSError",
    }
)


def _durum_kodu_cikar(hata: BaseException) -> set[int]:
    kodlar: set[int] = set()
    for ozellik in ("status_code", "http_status", "code"):
        deger: Any = getattr(hata, ozellik, None)
        if isinstance(deger, bool) or deger is None:
            continue
        if isinstance(deger, int):
            kodlar.add(deger)
        else:
            alt = getattr(deger, "value", None)
            if isinstance(alt, int) and not isinstance(alt, bool):
                kodlar.add(alt)
    return kodlar


def llm_hatasini_siniflandir(
    hata: BaseException,
    *,
    model_adi: str | None = None,
) -> AsistanHatasi:
    """Ham istisna zincirini inceleyip maskelenmiş detaylı bir AsistanHatasi alt sınıfına çevirir."""
    if isinstance(hata, AsistanHatasi):
        return hata

    sinif_adlari: set[str] = set()
    durum_kodlari: set[int] = set()
    mesaj_parcalari: list[str] = []
    sqlite_hatasi = False
    zaman_asimi_tipi = False

    ziyaret_edilenler: set[int] = set()
    kuyruk: list[BaseException] = [hata]
    while kuyruk:
        guncel = kuyruk.pop(0)
        kimlik = id(guncel)
        if kimlik in ziyaret_edilenler:
            continue
        ziyaret_edilenler.add(kimlik)

        if isinstance(guncel, TimeoutError):
            zaman_asimi_tipi = True
        if isinstance(guncel, sqlite3.Error):
            sqlite_hatasi = True

        for cls in type(guncel).__mro__:
            sinif_adlari.add(cls.__name__)

        durum_kodlari.update(_durum_kodu_cikar(guncel))

        ham_mesaj = str(guncel).strip()
        if ham_mesaj:
            mesaj_parcalari.append(hassas_metin_maskele(ham_mesaj))

        for sonraki in (guncel.__cause__, guncel.__context__):
            if sonraki is not None and id(sonraki) not in ziyaret_edilenler:
                kuyruk.append(sonraki)

    birlesik_metin = " | ".join(mesaj_parcalari).casefold()
    ilk_mesaj = mesaj_parcalari[0] if mesaj_parcalari else ""
    detay = f"{type(hata).__name__}: {ilk_mesaj}" if ilk_mesaj else type(hata).__name__
    if model_adi:
        detay = f"{detay} (model={model_adi})"

    if (
        zaman_asimi_tipi
        or bool(sinif_adlari & _ZAMAN_ASIMI_SINIFLARI)
        or bool(durum_kodlari & {408, 504})
        or any(ifade in birlesik_metin for ifade in ("deadline exceeded", "timed out", "timeout"))
    ):
        return AsistanZamanAsimiHatasi(detay=detay)

    if (
        bool(durum_kodlari & {401, 403})
        or bool(sinif_adlari & _KIMLIK_SINIFLARI)
        or any(
            ifade in birlesik_metin
            for ifade in (
                "api_key_invalid",
                "api key not valid",
                "invalid api key",
                "permission_denied",
                "unauthenticated",
            )
        )
    ):
        return AsistanKimlikHatasi(detay=detay)

    if (
        429 in durum_kodlari
        or bool(sinif_adlari & _KOTA_SINIFLARI)
        or any(
            ifade in birlesik_metin
            for ifade in ("resource_exhausted", "quota", "rate limit", "too many requests")
        )
    ):
        return AsistanKotaHatasi(detay=detay)

    if (
        404 in durum_kodlari
        or "NotFound" in sinif_adlari
        or any(
            ifade in birlesik_metin
            for ifade in ("model not found", "is not found for api version", "not_found")
        )
    ):
        ozel_mesaj = (
            f"Yapılandırılan yapay zekâ modeli ('{model_adi}') bulunamadı veya erişilemiyor."
            if model_adi
            else None
        )
        return AsistanModelBulunamadiHatasi(mesaj=ozel_mesaj, detay=detay)

    if bool(sinif_adlari & _GUVENLIK_SINIFLARI) or any(
        ifade in birlesik_metin
        for ifade in (
            "prohibited_content",
            "safety",
            "recitation",
            "blockedprompt",
            "content_filter",
        )
    ):
        return AsistanGuvenlikEngeliHatasi(detay=detay)

    if bool(sinif_adlari & _CIKTI_SINIFLARI):
        return AsistanCiktiHatasi(detay=detay)

    if sqlite_hatasi or bool(sinif_adlari & _DEPOLAMA_SINIFLARI):
        return AsistanDepolamaHatasi(detay=detay)

    if (
        bool(durum_kodlari & {500, 502, 503})
        or bool(sinif_adlari & _BAGLANTI_SINIFLARI)
        or any(
            ifade in birlesik_metin
            for ifade in ("service unavailable", "overloaded", "connection", "503", "502")
        )
    ):
        return AsistanBaglantiHatasi(detay=detay)

    return AsistanGrafHatasi(detay=detay)
