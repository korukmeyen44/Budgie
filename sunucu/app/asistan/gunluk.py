"""Asistan modülü için gizli veri maskelemeli, yapılandırılmış stdlib günlükleme yardımcıları."""

import logging
import re
from typing import Any

_GECERLI_SEVIYELER = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")
_BUDGIE_ISLEYICI_BAYRAGI = "_budgie_asistan_isleyici"

_GOOGLE_ANAHTAR_RE = re.compile(r"AIza[0-9A-Za-z\-_]{10,}")
_BEARER_RE = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._\-]+")
_MCP_ANAHTAR_RE = re.compile(r"bg_mcp_[A-Za-z0-9_\-]+")
_API_ANAHTAR_PARAM_RE = re.compile(
    r"(?i)(api[_-]?key|google_api_key)\s*[:=]\s*[^\s&,'\"}\)]+"
)
_SATIR_SONU_RE = re.compile(r"[\r\n\t]+")


def hassas_metin_maskele(metin: str) -> str:
    """Metin içindeki API anahtarı, MCP PAT ve Bearer belirteci gibi gizli bilgileri maskeler."""
    sonuc = _GOOGLE_ANAHTAR_RE.sub("[GIZLI_ANAHTAR]", metin)
    sonuc = _BEARER_RE.sub("Bearer [GIZLI_BELIRTEC]", sonuc)
    sonuc = _MCP_ANAHTAR_RE.sub("[GIZLI_MCP_ANAHTARI]", sonuc)
    sonuc = _API_ANAHTAR_PARAM_RE.sub(r"\1=[GIZLI]", sonuc)
    return sonuc


def _deger_bicimle(deger: Any, maks_uzunluk: int = 240) -> str:
    """Log bağlam değerini tek satırlı, maskelenmiş ve kırpılmış biçime dönüştürür."""
    if isinstance(deger, bool):
        return "true" if deger else "false"
    if isinstance(deger, (list, tuple, set)):
        ogeler = [_deger_bicimle(oge, maks_uzunluk=80) for oge in deger]
        ham = "[" + ",".join(ogeler) + "]"
    else:
        ham = str(deger)

    temiz = _SATIR_SONU_RE.sub(" ", ham).strip()
    temiz = hassas_metin_maskele(temiz)
    if len(temiz) > maks_uzunluk:
        return temiz[: maks_uzunluk - 1].rstrip() + "…"
    return temiz


def _logger_yapilandir(logger_adi: str, seviye_kodu: int) -> logging.Logger:
    """Belirtilen logger'ı yinelenen işleyici eklemeden standart biçimleyiciyle yapılandırır."""
    hedef_logger = logging.getLogger(logger_adi)
    hedef_logger.setLevel(seviye_kodu)
    hedef_logger.propagate = True

    if not any(getattr(h, _BUDGIE_ISLEYICI_BAYRAGI, False) for h in hedef_logger.handlers):
        isleyici = logging.StreamHandler()
        isleyici.setFormatter(
            logging.Formatter(
                "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
                datefmt="%Y-%m-%d %H:%M:%S",
            )
        )
        setattr(isleyici, _BUDGIE_ISLEYICI_BAYRAGI, True)
        hedef_logger.addHandler(isleyici)

    return hedef_logger


def asistan_gunluklemesini_yapilandir(seviye: str = "INFO") -> logging.Logger:
    """app.asistan ve app.mcp_sunucu günlükçülerini yinelenen işleyici eklemeden yapılandırır."""
    norm_seviye = seviye.strip().upper()
    if norm_seviye not in _GECERLI_SEVIYELER:
        norm_seviye = "INFO"

    seviye_kodu = getattr(logging, norm_seviye)
    asistan_logger = _logger_yapilandir("app.asistan", seviye_kodu)
    _logger_yapilandir("app.mcp_sunucu", seviye_kodu)
    return asistan_logger


def olay_logla(
    logger: logging.Logger,
    seviye: int,
    olay: str,
    mesaj: str,
    /,
    *,
    exc_info: Any = False,
    **baglam: Any,
) -> None:
    """Olay kodu, maskelenmiş açıklama ve anahtar=değer bağlamıyla standart log satırı yazar."""
    temiz_mesaj = hassas_metin_maskele(_SATIR_SONU_RE.sub(" ", str(mesaj)).strip())
    parcalar = [
        f"{anahtar}={_deger_bicimle(deger)}"
        for anahtar, deger in baglam.items()
        if deger is not None
    ]
    if parcalar:
        logger.log(seviye, "[%s] %s | %s", olay, temiz_mesaj, " ".join(parcalar), exc_info=exc_info)
    else:
        logger.log(seviye, "[%s] %s", olay, temiz_mesaj, exc_info=exc_info)
