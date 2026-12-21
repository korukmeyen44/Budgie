"""MCP kişisel erişim anahtarı (PAT) üretimi, doğrulaması ve /auth/mcp-anahtarlari API'si."""

from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import UTC, datetime, timedelta
import hashlib
import hmac
import logging
import secrets
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import Field, StrictInt, field_validator
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from ..asistan.gunluk import olay_logla
from ..guvenlik import mevcut_kullanici
from ..modeller import Kullanici, McpAnahtari
from ..semalar import CamelModel
from ..veritabani import veritabani_oturumu

MCP_ANAHTAR_ONEKI = "bg_mcp_"
MAKS_KULLANICI_ANAHTARI = 10
SON_KULLANILMA_ARALIGI_SANIYE = 60
_ANAHTAR_ONEK_UZUNLUGU = 14

logger = logging.getLogger("app.mcp_sunucu")
router = APIRouter(prefix="/auth/mcp-anahtarlari", tags=["mcp-anahtarlari"])


def utc_simdi() -> datetime:
    """UTC saat dilimli güncel zaman damgasını döndürür."""
    return datetime.now(UTC)


def utc_normallestir(deger: datetime) -> datetime:
    """Naive veya farklı saat dilimli datetime değerini UTC-aware biçime çevirir."""
    if deger.tzinfo is None or deger.utcoffset() is None:
        return deger.replace(tzinfo=UTC)
    return deger.astimezone(UTC)


def _opsiyonel_utc_normallestir(deger: datetime | None) -> datetime | None:
    if deger is None:
        return None
    return utc_normallestir(deger)


def mcp_anahtari_ozetle(ham_anahtar: str) -> str:
    """Ham MCP anahtarının küçük harf SHA-256 hex özetini hesaplar."""
    return hashlib.sha256(ham_anahtar.encode("utf-8")).hexdigest().lower()


def mcp_anahtari_uret() -> tuple[str, str, str]:
    """Yeni bir PAT üretir ve (ham_anahtar, onek_14_karakter, sha256_hex) döndürür."""
    ham_anahtar = f"{MCP_ANAHTAR_ONEKI}{secrets.token_urlsafe(32)}"
    onek = ham_anahtar[:_ANAHTAR_ONEK_UZUNLUGU]
    ozet = mcp_anahtari_ozetle(ham_anahtar)
    return ham_anahtar, onek, ozet


class McpAnahtariOlusturGirdisi(CamelModel):
    """Yeni MCP kişisel erişim anahtarı oluşturma girdi şeması."""

    ad: str = Field(min_length=1, max_length=80)
    gecerlilik_gunu: StrictInt | None = Field(default=None, ge=1, le=365)

    @field_validator("ad")
    @classmethod
    def ad_dogrula(cls, deger: str) -> str:
        temiz = deger.strip()
        if not temiz:
            raise ValueError("Anahtar adı boş olamaz.")
        return temiz


class McpAnahtariCiktisi(CamelModel):
    """Ham anahtar ve özet içermeyen MCP anahtarı liste çıktı şeması."""

    id: int
    ad: str
    anahtar_oneki: str
    olusturulma_zamani: datetime
    son_kullanilma_zamani: datetime | None
    son_gecerlilik_zamani: datetime | None


class YeniMcpAnahtariCiktisi(CamelModel):
    """Yalnız oluşturma yanıtında ham anahtarı bir kez döndüren çıktı şeması."""

    id: int
    ad: str
    anahtar_oneki: str
    anahtar: str
    olusturulma_zamani: datetime
    son_gecerlilik_zamani: datetime | None


class McpAnahtarServisi:
    """Oturumdaki kullanıcının MCP kişisel erişim anahtarlarını yöneten servis."""

    def __init__(self, oturum: Session, kullanici_id: int) -> None:
        self.oturum = oturum
        self.kullanici_id = kullanici_id

    @staticmethod
    def _cikti_olustur(kayit: McpAnahtari) -> McpAnahtariCiktisi:
        return McpAnahtariCiktisi(
            id=kayit.id,
            ad=kayit.ad,
            anahtar_oneki=kayit.anahtar_oneki,
            olusturulma_zamani=utc_normallestir(kayit.olusturulma_zamani),
            son_kullanilma_zamani=_opsiyonel_utc_normallestir(kayit.son_kullanilma_zamani),
            son_gecerlilik_zamani=_opsiyonel_utc_normallestir(kayit.son_gecerlilik_zamani),
        )

    def listele(self) -> list[McpAnahtariCiktisi]:
        kayitlar = self.oturum.scalars(
            select(McpAnahtari)
            .where(McpAnahtari.kullanici_id == self.kullanici_id)
            .order_by(McpAnahtari.olusturulma_zamani.desc(), McpAnahtari.id.desc())
        ).all()
        return [self._cikti_olustur(kayit) for kayit in kayitlar]

    def olustur(self, girdi: McpAnahtariOlusturGirdisi) -> YeniMcpAnahtariCiktisi:
        mevcut_sayisi = (
            self.oturum.scalar(
                select(func.count())
                .select_from(McpAnahtari)
                .where(McpAnahtari.kullanici_id == self.kullanici_id)
            )
            or 0
        )
        if mevcut_sayisi >= MAKS_KULLANICI_ANAHTARI:
            raise HTTPException(
                status_code=409,
                detail=f"En fazla {MAKS_KULLANICI_ANAHTARI} adet MCP anahtarı oluşturabilirsiniz.",
            )

        ham_anahtar, onek, ozet = mcp_anahtari_uret()
        simdi = utc_simdi()
        son_gecerlilik = (
            simdi + timedelta(days=girdi.gecerlilik_gunu)
            if girdi.gecerlilik_gunu is not None
            else None
        )

        kayit = McpAnahtari(
            kullanici_id=self.kullanici_id,
            ad=girdi.ad,
            anahtar_oneki=onek,
            anahtar_ozeti=ozet,
            olusturulma_zamani=simdi,
            son_gecerlilik_zamani=son_gecerlilik,
        )
        self.oturum.add(kayit)
        try:
            self.oturum.commit()
        except IntegrityError as hata:
            self.oturum.rollback()
            raise HTTPException(
                status_code=409,
                detail="MCP anahtarı oluşturulamadı; lütfen tekrar deneyin.",
            ) from hata

        self.oturum.refresh(kayit)
        olay_logla(
            logger,
            logging.INFO,
            "mcp_anahtari_olusturuldu",
            "Yeni MCP erişim anahtarı oluşturuldu.",
            kullanici_id=self.kullanici_id,
            anahtar_id=kayit.id,
            sureli=son_gecerlilik is not None,
        )
        return YeniMcpAnahtariCiktisi(
            id=kayit.id,
            ad=kayit.ad,
            anahtar_oneki=kayit.anahtar_oneki,
            anahtar=ham_anahtar,
            olusturulma_zamani=utc_normallestir(kayit.olusturulma_zamani),
            son_gecerlilik_zamani=_opsiyonel_utc_normallestir(kayit.son_gecerlilik_zamani),
        )

    def sil(self, anahtar_id: int) -> None:
        sonuc = self.oturum.execute(
            delete(McpAnahtari).where(
                McpAnahtari.id == anahtar_id,
                McpAnahtari.kullanici_id == self.kullanici_id,
            )
        )
        if sonuc.rowcount == 0:
            self.oturum.rollback()
            raise HTTPException(status_code=404, detail="MCP anahtarı bulunamadı.")

        self.oturum.commit()
        olay_logla(
            logger,
            logging.INFO,
            "mcp_anahtari_iptal_edildi",
            "MCP erişim anahtarı kalıcı olarak silindi.",
            kullanici_id=self.kullanici_id,
            anahtar_id=anahtar_id,
        )


def pat_dogrula_ve_kayit_getir(
    oturum: Session,
    ham_anahtar: str,
) -> tuple[int, int, datetime | None] | None:
    """PAT öneki, SHA-256 özeti ve geçerlilik süresini doğrulayıp anahtar bilgisini döndürür."""
    if (
        not isinstance(ham_anahtar, str)
        or not ham_anahtar.startswith(MCP_ANAHTAR_ONEKI)
        or len(ham_anahtar) <= len(MCP_ANAHTAR_ONEKI)
    ):
        return None

    beklenen_ozet = mcp_anahtari_ozetle(ham_anahtar)
    kayit = oturum.scalar(
        select(McpAnahtari).where(McpAnahtari.anahtar_ozeti == beklenen_ozet)
    )
    if kayit is None:
        return None
    if not hmac.compare_digest(kayit.anahtar_ozeti, beklenen_ozet):
        return None

    if kayit.son_gecerlilik_zamani is not None:
        if utc_normallestir(kayit.son_gecerlilik_zamani) <= utc_simdi():
            return None

    return (
        kayit.id,
        kayit.kullanici_id,
        _opsiyonel_utc_normallestir(kayit.son_kullanilma_zamani),
    )


def son_kullanilma_guncelle_en_iyi_caba(
    oturum_fabrikasi: Callable[[], AbstractContextManager[Session]],
    anahtar_id: int,
    onceki_zaman: datetime | None,
) -> None:
    """60 saniyelik kısıtla son kullanılma zamanını günceller; DB hatalarını yükseltmez."""
    simdi = utc_simdi()
    if onceki_zaman is not None:
        gecen_saniye = (simdi - utc_normallestir(onceki_zaman)).total_seconds()
        if gecen_saniye < SON_KULLANILMA_ARALIGI_SANIYE:
            return

    try:
        with oturum_fabrikasi() as oturum:
            oturum.execute(
                update(McpAnahtari)
                .where(McpAnahtari.id == anahtar_id)
                .values(son_kullanilma_zamani=simdi)
            )
            oturum.commit()
    except SQLAlchemyError:
        olay_logla(
            logger,
            logging.WARNING,
            "mcp_son_kullanilma_guncellenemedi",
            "MCP anahtarının son kullanılma zamanı güncellenemedi.",
            exc_info=True,
            anahtar_id=anahtar_id,
        )


@router.get("", response_model=list[McpAnahtariCiktisi])
def mcp_anahtarlarini_listele(
    kullanici: Annotated[Kullanici, Depends(mevcut_kullanici)],
    oturum: Annotated[Session, Depends(veritabani_oturumu)],
) -> list[McpAnahtariCiktisi]:
    """Oturumdaki kullanıcının MCP erişim anahtarlarını en yeniden eskiye listeler."""
    return McpAnahtarServisi(oturum, kullanici.id).listele()


@router.post("", status_code=201, response_model=YeniMcpAnahtariCiktisi)
def mcp_anahtari_olustur(
    girdi: McpAnahtariOlusturGirdisi,
    kullanici: Annotated[Kullanici, Depends(mevcut_kullanici)],
    oturum: Annotated[Session, Depends(veritabani_oturumu)],
) -> YeniMcpAnahtariCiktisi:
    """Yeni bir MCP erişim anahtarı oluşturur ve ham anahtarı yalnız bu yanıtta döndürür."""
    return McpAnahtarServisi(oturum, kullanici.id).olustur(girdi)


@router.delete("/{anahtar_id}", status_code=204)
def mcp_anahtari_sil(
    anahtar_id: int,
    kullanici: Annotated[Kullanici, Depends(mevcut_kullanici)],
    oturum: Annotated[Session, Depends(veritabani_oturumu)],
) -> Response:
    """Kullanıcıya ait belirtilen MCP erişim anahtarını kalıcı olarak siler."""
    McpAnahtarServisi(oturum, kullanici.id).sil(anahtar_id)
    return Response(status_code=204)
