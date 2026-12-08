from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .guvenlik import (
    erisim_belirteci_olustur,
    mevcut_kullanici,
    sifre_dogrula,
    sifre_ozetle,
)
from .modeller import Kullanici
from .semalar import CamelModel
from .veritabani import veritabani_oturumu

router = APIRouter(prefix="/auth", tags=["kimlik"])


class KayitGirdisi(CamelModel):
    """Yeni kullanıcı kaydı için girdi şeması."""

    kullanici_adi: str = Field(min_length=3, max_length=100)
    sifre: str = Field(min_length=6, max_length=72)

    @field_validator("kullanici_adi")
    @classmethod
    def kullanici_adi_dogrula(cls, deger: str) -> str:
        temiz = deger.strip()
        if len(temiz) < 3:
            raise ValueError("Kullanıcı adı en az 3 karakter olmalıdır.")
        if any(karakter.isspace() for karakter in temiz):
            raise ValueError("Kullanıcı adı boşluk içeremez.")
        return temiz

    @field_validator("sifre")
    @classmethod
    def sifre_bayt_siniri_dogrula(cls, deger: str) -> str:
        if len(deger.encode("utf-8")) > 72:
            raise ValueError("Şifre en fazla 72 bayt olabilir.")
        return deger


class KullaniciCiktisi(CamelModel):
    """Şifre özeti içermeyen güvenli kullanıcı çıktı şeması."""

    id: int
    kullanici_adi: str
    rol: Literal["kullanici", "yonetici"]


class TokenYaniti(BaseModel):
    """OAuth2 password akışı ile uyumlu belirteç yanıt şeması."""

    access_token: str
    token_type: Literal["bearer"] = "bearer"


@router.post("/kayit", status_code=201, response_model=KullaniciCiktisi)
def kayit_ol(
    girdi: KayitGirdisi,
    oturum: Annotated[Session, Depends(veritabani_oturumu)],
) -> KullaniciCiktisi:
    """Yeni kullanıcıyı her zaman 'kullanici' rolüyle kaydeder."""
    mevcut = oturum.scalar(
        select(Kullanici).where(Kullanici.kullanici_adi == girdi.kullanici_adi)
    )
    if mevcut is not None:
        raise HTTPException(status_code=409, detail="Bu kullanıcı adı zaten kayıtlı.")

    yeni_kullanici = Kullanici(
        kullanici_adi=girdi.kullanici_adi,
        sifre_ozeti=sifre_ozetle(girdi.sifre),
        rol="kullanici",
    )
    oturum.add(yeni_kullanici)
    try:
        oturum.commit()
    except IntegrityError as hata:
        oturum.rollback()
        raise HTTPException(status_code=409, detail="Bu kullanıcı adı zaten kayıtlı.") from hata

    oturum.refresh(yeni_kullanici)
    return KullaniciCiktisi.model_validate(yeni_kullanici)


@router.post("/token", response_model=TokenYaniti)
def giris_yap(
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    oturum: Annotated[Session, Depends(veritabani_oturumu)],
) -> TokenYaniti:
    """Kullanıcı adı ve şifreyi doğrulayıp JWT erişim belirteci döndürür."""
    kullanici_adi = form.username.strip()
    kullanici = oturum.scalar(
        select(Kullanici).where(Kullanici.kullanici_adi == kullanici_adi)
    )
    if kullanici is None or not sifre_dogrula(form.password, kullanici.sifre_ozeti):
        raise HTTPException(
            status_code=401,
            detail="Kullanıcı adı veya şifre hatalı.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    belirtec = erisim_belirteci_olustur(kullanici.id, kullanici.rol)
    return TokenYaniti(access_token=belirtec)


@router.get("/ben", response_model=KullaniciCiktisi)
def mevcut_kullanici_bilgisi(
    kullanici: Annotated[Kullanici, Depends(mevcut_kullanici)],
) -> KullaniciCiktisi:
    """Geçerli oturumdaki kullanıcının temel bilgilerini döndürür."""
    return KullaniciCiktisi.model_validate(kullanici)
