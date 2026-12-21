import logging
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .asistan.depolama import CheckpointYoneticisi
from .asistan.gunluk import olay_logla
from .asistan.yonlendirici import (
    checkpoint_yoneticisi_getir,
    oturum_kilitleri_birak_hepsi,
    oturum_kilitleri_edin_hepsi,
)
from .ayarlar import ayarlar
from .guvenlik import (
    erisim_belirteci_olustur,
    giris_hiz_sinirlayici,
    istemci_ip_al,
    mevcut_kullanici,
    sifre_dogrula,
    sifre_ozetle,
)
from .modeller import (
    AsistanMesaji,
    AsistanOturumu,
    Butce,
    Hesap,
    IceAktarma,
    Islem,
    Kategori,
    Kullanici,
    McpAnahtari,
    TekrarlayanIslem,
)
from .semalar import CamelModel
from .veritabani import veritabani_oturumu

logger = logging.getLogger(__name__)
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
    istek: Request,
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    oturum: Annotated[Session, Depends(veritabani_oturumu)],
) -> TokenYaniti:
    """Kullanıcı adı ve şifreyi doğrulayıp JWT erişim belirteci döndürür."""
    izinli, kalan_saniye = giris_hiz_sinirlayici.kontrol_et(
        istemci_ip_al(istek),
        ayarlar.giris_hiz_siniri,
        ayarlar.giris_hiz_pencere_saniye,
    )
    if not izinli:
        raise HTTPException(
            status_code=429,
            detail="Çok fazla giriş denemesi. Lütfen biraz bekleyip tekrar deneyin.",
            headers={"Retry-After": str(kalan_saniye)},
        )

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


@router.delete("/ben", status_code=204)
def hesabimi_sil(
    kullanici: Annotated[Kullanici, Depends(mevcut_kullanici)],
    oturum: Annotated[Session, Depends(veritabani_oturumu)],
    checkpoint_yoneticisi: Annotated[CheckpointYoneticisi, Depends(checkpoint_yoneticisi_getir)],
) -> Response:
    """Oturumdaki kullanıcıyı ve kullanıcıya ait tüm finansal verileri kalıcı olarak siler."""
    if kullanici.rol == "yonetici":
        yonetici_sayisi = (
            oturum.scalar(
                select(func.count()).select_from(Kullanici).where(Kullanici.rol == "yonetici")
            )
            or 0
        )
        if yonetici_sayisi <= 1:
            raise HTTPException(
                status_code=409,
                detail="Sistemdeki son yönetici hesabı silinemez.",
            )

    kullanici_id = kullanici.id
    thread_ids = list(
        oturum.scalars(
            select(AsistanOturumu.id).where(AsistanOturumu.kullanici_id == kullanici_id)
        ).all()
    )
    alindi, edinilen_idleri = oturum_kilitleri_edin_hepsi(thread_ids)
    if not alindi:
        olay_logla(
            logger,
            logging.WARNING,
            "hesap_silme_oturum_kilitli",
            "Aktif asistan işlemi nedeniyle hesap silme reddedildi.",
            kullanici_id=kullanici_id,
            oturum_sayisi=len(thread_ids),
        )
        raise HTTPException(
            status_code=409,
            detail=(
                "Devam eden bir asistan işlemi bulunduğu için hesap silme şu anda yapılamıyor. "
                "Lütfen işlem tamamlandıktan sonra tekrar deneyin."
            ),
        )

    try:
        # Okuma görüntüsünü yenileyip kilit alımı sırasında yeni oturum açılmadığını doğrula.
        oturum.rollback()
        guncel_thread_ids = list(
            oturum.scalars(
                select(AsistanOturumu.id).where(AsistanOturumu.kullanici_id == kullanici_id)
            ).all()
        )
        if set(guncel_thread_ids) != set(thread_ids):
            olay_logla(
                logger,
                logging.WARNING,
                "hesap_silme_yaris_durumu",
                "Kilit alımı sırasında yeni asistan oturumu açıldığı için hesap silme iptal edildi.",
                kullanici_id=kullanici_id,
                onceki_sayisi=len(thread_ids),
                guncel_sayisi=len(guncel_thread_ids),
            )
            raise HTTPException(
                status_code=409,
                detail=(
                    "Hesabınızda yeni bir asistan oturumu başlatıldığı için silme iptal edildi. "
                    "Lütfen tekrar deneyin."
                ),
            )

        # Önce ayrı checkpoint SQLite dosyası temizlenir; hata olursa budgie.db değişmeden 500 döner.
        try:
            checkpoint_yoneticisi.threadleri_sil(guncel_thread_ids)
        except Exception as hata:
            olay_logla(
                logger,
                logging.ERROR,
                "hesap_silme_checkpoint_hatasi",
                "Hesap silme sırasında asistan checkpoint kayıtları temizlenemedi.",
                exc_info=True,
                kullanici_id=kullanici_id,
                oturum_sayisi=len(guncel_thread_ids),
            )
            raise HTTPException(
                status_code=500,
                detail="Sohbet geçmişi temizlenemediği için hesap silme tamamlanamadı.",
            ) from hata

        # SQLite üzerinde ON DELETE RESTRICT kurallarına takılmamak için tüm alt veriler
        # bağımlılık sırasıyla tek transaction içinde silinir; ortak varsayılan kategorilere dokunulmaz.
        for tablo in (
            AsistanMesaji,
            AsistanOturumu,
            McpAnahtari,
            Islem,
            Butce,
            TekrarlayanIslem,
            IceAktarma,
            Hesap,
            Kategori,
        ):
            oturum.execute(delete(tablo).where(tablo.kullanici_id == kullanici_id))

        oturum.execute(delete(Kullanici).where(Kullanici.id == kullanici_id))
        oturum.commit()
        return Response(status_code=204)
    finally:
        oturum_kilitleri_birak_hepsi(edinilen_idleri)
