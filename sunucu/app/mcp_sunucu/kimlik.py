"""MCP Streamable HTTP için PAT doğrulama, hız sınırlama ve kullanıcı bağlamı ASGI katmanı."""

from contextlib import contextmanager
from contextvars import ContextVar
import json
import logging
from typing import Any

import anyio
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from ..asistan.araclar import OturumFabrikasi
from ..asistan.gunluk import olay_logla
from ..ayarlar import ayarlar
from ..guvenlik import mcp_hiz_sinirlayici, mcp_kimlik_hiz_sinirlayici
from ..veritabani import motor
from .anahtarlar import (
    MCP_ANAHTAR_ONEKI,
    pat_dogrula_ve_kayit_getir,
    son_kullanilma_guncelle_en_iyi_caba,
)

logger = logging.getLogger("app.mcp_sunucu")

mcp_kullanici_id_baglami: ContextVar[int | None] = ContextVar(
    "mcp_kullanici_id",
    default=None,
)

_oturum_fabrikasi_gecersiz_kilan: OturumFabrikasi | None = None

_GUVENLIK_BASLIKLARI: tuple[tuple[bytes, bytes], ...] = (
    (b"cache-control", b"no-store"),
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"referrer-policy", b"no-referrer"),
    (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
    (b"cross-origin-opener-policy", b"same-origin"),
    (b"content-security-policy", b"default-src 'none'; frame-ancestors 'none'"),
)


@contextmanager
def _varsayilan_oturum_fabrikasi():
    with Session(motor) as oturum:
        yield oturum


def mcp_oturum_fabrikasi_ayarla(fabrika: OturumFabrikasi | None) -> None:
    """Testlerde izole DB oturum fabrikası bağlamak veya sıfırlamak için kullanılır."""
    global _oturum_fabrikasi_gecersiz_kilan
    _oturum_fabrikasi_gecersiz_kilan = fabrika


def mcp_oturum_fabrikasi_getir() -> OturumFabrikasi:
    """Etkin MCP oturum fabrikasını döndürür."""
    if _oturum_fabrikasi_gecersiz_kilan is not None:
        return _oturum_fabrikasi_gecersiz_kilan
    return _varsayilan_oturum_fabrikasi


def aktif_mcp_kullanici_id_getir() -> int:
    """Geçerli ASGI isteğinin doğrulanmış kullanıcı kimliğini döndürür."""
    kullanici_id = mcp_kullanici_id_baglami.get()
    if kullanici_id is None:
        raise RuntimeError("Etkin MCP kullanıcı bağlamı bulunamadı.")
    return kullanici_id


def _guvenlik_basliklarini_ekle(
    basliklar: list[tuple[bytes, bytes]],
) -> list[tuple[bytes, bytes]]:
    sonuc = list(basliklar)
    mevcut = {anahtar.lower() for anahtar, _ in sonuc}
    for anahtar, deger in _GUVENLIK_BASLIKLARI:
        if anahtar not in mevcut:
            sonuc.append((anahtar, deger))
    return sonuc


def _guvenlik_basliklari_send_sarmala(send: Send) -> Send:
    async def sarmalanmis_send(mesaj: Message) -> None:
        if mesaj["type"] == "http.response.start":
            guncel_mesaj = dict(mesaj)
            guncel_mesaj["headers"] = _guvenlik_basliklarini_ekle(
                list(mesaj.get("headers", []))
            )
            await send(guncel_mesaj)
            return
        await send(mesaj)

    return sarmalanmis_send


async def json_yanit_gonder(
    send: Send,
    durum_kodu: int,
    govde: dict[str, Any],
    *,
    ek_basliklar: list[tuple[bytes, bytes]] | None = None,
) -> None:
    """Güvenlik başlıkları ve Cache-Control: no-store ile erken JSON ASGI yanıtı gönderir."""
    veri = json.dumps(govde, ensure_ascii=False).encode("utf-8")
    basliklar: list[tuple[bytes, bytes]] = [
        (b"content-type", b"application/json; charset=utf-8"),
        (b"content-length", str(len(veri)).encode("ascii")),
    ]
    if ek_basliklar:
        basliklar.extend(ek_basliklar)
    basliklar = _guvenlik_basliklarini_ekle(basliklar)
    await send(
        {
            "type": "http.response.start",
            "status": durum_kodu,
            "headers": basliklar,
        }
    )
    await send(
        {
            "type": "http.response.body",
            "body": veri,
            "more_body": False,
        }
    )


def _istemci_ip_al(scope: Scope) -> str:
    istemci = scope.get("client")
    if istemci and istemci[0]:
        return str(istemci[0])
    return "bilinmiyor"


def _bearer_pat_ayikla(scope: Scope) -> str | None:
    auth_basliklari = [
        deger
        for anahtar, deger in scope.get("headers", [])
        if anahtar.lower() == b"authorization"
    ]
    if len(auth_basliklari) != 1:
        return None
    try:
        ham_deger = auth_basliklari[0].decode("latin-1").strip()
    except UnicodeDecodeError:
        return None

    parcalar = ham_deger.split(None, 1)
    if len(parcalar) != 2 or parcalar[0].lower() != "bearer":
        return None

    ham_anahtar = parcalar[1].strip()
    if (
        not ham_anahtar
        or any(karakter.isspace() for karakter in ham_anahtar)
        or not ham_anahtar.startswith(MCP_ANAHTAR_ONEKI)
        or len(ham_anahtar) <= len(MCP_ANAHTAR_ONEKI)
    ):
        return None
    return ham_anahtar


def _pat_dogrula(ham_anahtar: str):
    fabrika = mcp_oturum_fabrikasi_getir()
    with fabrika() as oturum:
        return pat_dogrula_ve_kayit_getir(oturum, ham_anahtar)


class McpKimlikAraKatmani:
    """/mcp isteklerini yalnız bg_mcp_ PAT ile doğrulayan ve hız sınırlayan ASGI ara katmanı."""

    def __init__(self, uygulama: ASGIApp) -> None:
        self._uygulama = uygulama

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._uygulama(scope, receive, send)
            return

        guvenli_send = _guvenlik_basliklari_send_sarmala(send)
        ip = _istemci_ip_al(scope)
        ip_anahtari = f"ip:{ip}"

        engelli, bekleme_sn = mcp_kimlik_hiz_sinirlayici.engelli_mi(
            ip_anahtari,
            ayarlar.mcp_kimlik_hiz_siniri,
            ayarlar.mcp_hiz_pencere_saniye,
        )
        if engelli:
            olay_logla(
                logger,
                logging.WARNING,
                "mcp_kimlik_hiz_siniri_asildi",
                "IP bazlı başarısız MCP kimlik doğrulama sınırı aşıldı.",
                ip=ip,
                tekrar_dene_saniye=bekleme_sn,
            )
            await json_yanit_gonder(
                guvenli_send,
                429,
                {
                    "detail": (
                        "Çok fazla başarısız kimlik doğrulama denemesi. "
                        "Lütfen daha sonra tekrar deneyin."
                    )
                },
                ek_basliklar=[(b"retry-after", str(bekleme_sn).encode("ascii"))],
            )
            return

        ham_anahtar = _bearer_pat_ayikla(scope)
        if ham_anahtar is None:
            mcp_kimlik_hiz_sinirlayici.kaydet(ip_anahtari, ayarlar.mcp_hiz_pencere_saniye)
            olay_logla(
                logger,
                logging.WARNING,
                "mcp_kimlik_basarisiz",
                "MCP isteğinde geçersiz veya eksik Bearer anahtarı.",
                ip=ip,
                sebep="bicim",
            )
            await json_yanit_gonder(
                guvenli_send,
                401,
                {"detail": "Geçersiz veya süresi dolmuş MCP erişim anahtarı."},
                ek_basliklar=[(b"www-authenticate", b"Bearer")],
            )
            return

        try:
            dogrulama = await anyio.to_thread.run_sync(_pat_dogrula, ham_anahtar)
        except SQLAlchemyError:
            olay_logla(
                logger,
                logging.ERROR,
                "mcp_kimlik_db_hatasi",
                "MCP anahtarı doğrulanırken veritabanı hatası oluştu.",
                exc_info=True,
                ip=ip,
            )
            await json_yanit_gonder(
                guvenli_send,
                503,
                {"detail": "Kimlik doğrulama servisi şu anda kullanılamıyor."},
            )
            return

        if dogrulama is None:
            mcp_kimlik_hiz_sinirlayici.kaydet(ip_anahtari, ayarlar.mcp_hiz_pencere_saniye)
            olay_logla(
                logger,
                logging.WARNING,
                "mcp_kimlik_basarisiz",
                "MCP erişim anahtarı doğrulanamadı veya süresi doldu.",
                ip=ip,
                sebep="dogrulama",
            )
            await json_yanit_gonder(
                guvenli_send,
                401,
                {"detail": "Geçersiz veya süresi dolmuş MCP erişim anahtarı."},
                ek_basliklar=[(b"www-authenticate", b"Bearer")],
            )
            return

        anahtar_id, kullanici_id, onceki_zaman = dogrulama
        izinli, bekleme_sn = mcp_hiz_sinirlayici.kontrol_et(
            f"kullanici:{kullanici_id}",
            ayarlar.mcp_hiz_siniri,
            ayarlar.mcp_hiz_pencere_saniye,
        )
        if not izinli:
            olay_logla(
                logger,
                logging.WARNING,
                "mcp_hiz_siniri_asildi",
                "Kullanıcı bazlı MCP hız sınırı aşıldı.",
                kullanici_id=kullanici_id,
                anahtar_id=anahtar_id,
                tekrar_dene_saniye=bekleme_sn,
            )
            await json_yanit_gonder(
                guvenli_send,
                429,
                {"detail": "Çok fazla MCP isteği gönderildi. Lütfen daha sonra tekrar deneyin."},
                ek_basliklar=[(b"retry-after", str(bekleme_sn).encode("ascii"))],
            )
            return

        await anyio.to_thread.run_sync(
            son_kullanilma_guncelle_en_iyi_caba,
            mcp_oturum_fabrikasi_getir(),
            anahtar_id,
            onceki_zaman,
        )

        baglam_belirteci = mcp_kullanici_id_baglami.set(kullanici_id)
        try:
            await self._uygulama(scope, receive, guvenli_send)
        finally:
            mcp_kullanici_id_baglami.reset(baglam_belirteci)
