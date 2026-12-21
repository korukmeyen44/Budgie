from collections import defaultdict, deque
from datetime import UTC, datetime, timedelta
import math
import threading
import time
from typing import Annotated, Any

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from .ayarlar import ayarlar
from .modeller import Kullanici
from .veritabani import veritabani_oturumu

oauth2_semasi = OAuth2PasswordBearer(tokenUrl="/auth/token")


def sifre_ozetle(sifre: str) -> str:
    """Düz metin şifreyi bcrypt ile tuzlayıp özetler."""
    return bcrypt.hashpw(sifre.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def sifre_dogrula(duz_sifre: str, sifre_ozeti: str) -> bool:
    """Girilen şifrenin kayıtlı bcrypt özetiyle eşleşip eşleşmediğini denetler."""
    try:
        return bcrypt.checkpw(duz_sifre.encode("utf-8"), sifre_ozeti.encode("utf-8"))
    except ValueError:
        # bcrypt 5.x 72 bayt üstündeki girdilerde ValueError fırlatır; girişte 401 dönmelidir.
        return False


def erisim_belirteci_olustur(
    kullanici_id: int,
    rol: str,
    sure_dakika: int | None = None,
) -> str:
    """Verilen kullanıcı kimliği ve rol için imzalı JWT erişim belirteci üretir."""
    simdi = datetime.now(UTC)
    dakika = ayarlar.erisim_belirteci_dakika if sure_dakika is None else sure_dakika
    yuk = {
        "sub": str(kullanici_id),
        "rol": rol,
        "iat": simdi,
        "exp": simdi + timedelta(minutes=dakika),
    }
    return jwt.encode(yuk, ayarlar.secret_key, algorithm=ayarlar.jwt_algoritma)


def erisim_belirteci_coz(belirtec: str) -> dict[str, Any]:
    """JWT erişim belirtecini doğrular ve yükünü döndürür."""
    try:
        return jwt.decode(
            belirtec,
            ayarlar.secret_key,
            algorithms=[ayarlar.jwt_algoritma],
        )
    except jwt.InvalidTokenError as hata:
        raise HTTPException(
            status_code=401,
            detail="Geçersiz veya süresi dolmuş oturum belirteci.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from hata


def mevcut_kullanici(
    belirtec: Annotated[str, Depends(oauth2_semasi)],
    oturum: Annotated[Session, Depends(veritabani_oturumu)],
) -> Kullanici:
    """Bearer belirtecinden oturumdaki kullanıcıyı çözümler ve veritabanından doğrular."""
    yuk = erisim_belirteci_coz(belirtec)
    sub = yuk.get("sub")
    if sub is None:
        raise HTTPException(
            status_code=401,
            detail="Geçersiz veya süresi dolmuş oturum belirteci.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        kullanici_id = int(sub)
    except (TypeError, ValueError) as hata:
        raise HTTPException(
            status_code=401,
            detail="Geçersiz veya süresi dolmuş oturum belirteci.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from hata

    kullanici = oturum.scalar(select(Kullanici).where(Kullanici.id == kullanici_id))
    if kullanici is None:
        raise HTTPException(
            status_code=401,
            detail="Geçersiz veya süresi dolmuş oturum belirteci.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return kullanici


def rol_gerektir(*izinli_roller: str):
    """Yalnızca belirtilen rollerdeki kullanıcıların erişebileceği bağımlılık üretir."""

    def denetle(
        kullanici: Annotated[Kullanici, Depends(mevcut_kullanici)],
    ) -> Kullanici:
        if kullanici.rol not in izinli_roller:
            raise HTTPException(
                status_code=403,
                detail="Bu işlem için yetkiniz yok.",
            )
        return kullanici

    return denetle


class HizSinirlayici:
    """Kayan zaman penceresi (sliding window) tabanlı bellek içi hız sınırlayıcı."""

    def __init__(self) -> None:
        self._kilit = threading.Lock()
        self._kayitlar: dict[str, deque[float]] = defaultdict(deque)

    def _temiz_kuyruk(self, anahtar: str, simdi: float, pencere_saniye: int) -> deque[float]:
        """Pencere dışında kalan eski zaman damgalarını temizleyip kuyruğu döndürür."""
        sinir_zamani = simdi - pencere_saniye
        kuyruk = self._kayitlar[anahtar]
        while kuyruk and kuyruk[0] <= sinir_zamani:
            kuyruk.popleft()
        return kuyruk

    def kontrol_et(
        self,
        anahtar: str,
        sinir: int,
        pencere_saniye: int,
    ) -> tuple[bool, int]:
        """İsteğe izin verilip verilmediğini ve reddedilirse Retry-After süresini döndürür."""
        simdi = time.monotonic()
        with self._kilit:
            kuyruk = self._temiz_kuyruk(anahtar, simdi, pencere_saniye)
            if len(kuyruk) >= sinir:
                kalan = max(1, math.ceil(pencere_saniye - (simdi - kuyruk[0])))
                return False, kalan

            kuyruk.append(simdi)
            return True, 0

    def engelli_mi(
        self,
        anahtar: str,
        sinir: int,
        pencere_saniye: int,
    ) -> tuple[bool, int]:
        """Yeni kayıt eklemeden anahtarın hız sınırını aşıp aşmadığını döndürür."""
        simdi = time.monotonic()
        with self._kilit:
            kuyruk = self._temiz_kuyruk(anahtar, simdi, pencere_saniye)
            if len(kuyruk) >= sinir:
                kalan = max(1, math.ceil(pencere_saniye - (simdi - kuyruk[0])))
                return True, kalan
            return False, 0

    def kaydet(self, anahtar: str, pencere_saniye: int) -> None:
        """Anahtar için kayan pencereye yeni bir olay zaman damgası ekler."""
        simdi = time.monotonic()
        with self._kilit:
            kuyruk = self._temiz_kuyruk(anahtar, simdi, pencere_saniye)
            kuyruk.append(simdi)

    def sifirla(self) -> None:
        """Tüm kayıtlı hız sınırlama sayaçlarını temizler."""
        with self._kilit:
            self._kayitlar.clear()


giris_hiz_sinirlayici = HizSinirlayici()
asistan_hiz_sinirlayici = HizSinirlayici()
mcp_hiz_sinirlayici = HizSinirlayici()
mcp_kimlik_hiz_sinirlayici = HizSinirlayici()


def istemci_ip_al(istek: Request) -> str:
    """Doğrudan TCP eşinden istemci IP adresini alır; sahte başlıkları güvenmez."""
    if istek.client is not None and istek.client.host:
        return istek.client.host
    return "bilinmiyor"
