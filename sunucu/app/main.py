from contextlib import AsyncExitStack, asynccontextmanager
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.types import ASGIApp, Receive, Scope, Send

from .asistan.gunluk import asistan_gunluklemesini_yapilandir
from .asistan.yonlendirici import checkpoint_yoneticisini_kapat
from .asistan.yonlendirici import router as asistan_router
from .ayarlar import ayarlar
from .butceler import router as butceler_router
from .hesaplar import router as hesaplar_router
from .ice_aktarma import router as ice_aktarma_router
from .islemler import router as islemler_router
from .kategoriler import router as kategoriler_router
from .kimlik import router as kimlik_router
from .mcp_sunucu import mcp_anahtarlar_router, mcp_yoneticisi
from .raporlar import router as raporlar_router
from .tekrarlayan import router as tekrarlayan_router
from .veritabani import veritabani_oturumu, veritabanini_olustur
from .yonetim import router as yonetim_router


@asynccontextmanager
async def yasam_dongusu(_uygulama: FastAPI):
    asistan_gunluklemesini_yapilandir(ayarlar.asistan_log_seviyesi)
    # Sunucu her açıldığında eksik tablolar varsa oluşturur; mevcut kalıcı veriye dokunmaz.
    veritabanini_olustur()
    try:
        async with AsyncExitStack() as yigin:
            if ayarlar.mcp_etkin:
                await yigin.enter_async_context(mcp_yoneticisi.calistir())
            yield
    finally:
        checkpoint_yoneticisini_kapat()


class _McpYolYonlendirici:
    """/mcp ve /mcp/ isteklerini 307 yönlendirmesi üretmeden doğrudan MCP ASGI katmanına iletir."""

    def __init__(self, uygulama: ASGIApp) -> None:
        self._uygulama = uygulama

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] == "http"
            and ayarlar.mcp_etkin
            and scope.get("path") in ("/mcp", "/mcp/")
        ):
            await mcp_yoneticisi.asgi_uygula(scope, receive, send)
            return
        await self._uygulama(scope, receive, send)


app = FastAPI(title="Budgie", lifespan=yasam_dongusu)

_BELGE_YOLLARI = ("/docs", "/redoc", "/openapi.json")


@app.middleware("http")
async def guvenlik_basliklari_ekle(istek: Request, sonraki):
    """Tüm yanıtlara güvenlik başlıkları ekler (CORSMiddleware en dış katman olarak korunur)."""
    yanit = await sonraki(istek)
    yanit.headers.setdefault("X-Content-Type-Options", "nosniff")
    yanit.headers.setdefault("X-Frame-Options", "DENY")
    yanit.headers.setdefault("Referrer-Policy", "no-referrer")
    yanit.headers.setdefault(
        "Permissions-Policy",
        "camera=(), microphone=(), geolocation=()",
    )
    yanit.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
    if istek.url.path not in _BELGE_YOLLARI:
        yanit.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'none'; frame-ancestors 'none'",
        )
    if istek.url.path.startswith("/auth/") or istek.url.path in ("/mcp", "/mcp/"):
        yanit.headers.setdefault("Cache-Control", "no-store")
    return yanit


app.add_middleware(_McpYolYonlendirici)
app.add_middleware(
    CORSMiddleware,
    allow_origins=ayarlar.cors_koken_listesi,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(kimlik_router)
app.include_router(mcp_anahtarlar_router)
app.include_router(hesaplar_router)
app.include_router(ice_aktarma_router)
app.include_router(kategoriler_router)
app.include_router(islemler_router)
app.include_router(butceler_router)
app.include_router(raporlar_router)
app.include_router(tekrarlayan_router)
app.include_router(yonetim_router)
app.include_router(asistan_router)


class SaglikYaniti(BaseModel):
    durum: Literal["hazir"]


@app.get("/saglik")
def saglik(oturum: Annotated[Session, Depends(veritabani_oturumu)]) -> SaglikYaniti:
    # İstek başına açılan oturum üzerinden veritabanı bağlantısının çalıştığını doğrular.
    try:
        oturum.execute(select(1))
    except SQLAlchemyError as hata:
        raise HTTPException(status_code=503, detail="Veritabanına ulaşılamıyor.") from hata
    return SaglikYaniti(durum="hazir")
