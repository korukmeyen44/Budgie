"""FastAPI /asistan REST ve buffered SSE yönlendiricisi."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
import json
import logging
import threading
import time
from typing import Annotated, Any
import uuid

from fastapi import APIRouter, Body, Depends, HTTPException, Response
from fastapi.responses import StreamingResponse
from pydantic import ValidationError
from sqlalchemy import delete, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ..ayarlar import ayarlar
from ..guvenlik import asistan_hiz_sinirlayici, mevcut_kullanici
from ..modeller import AsistanMesaji, AsistanOturumu, Kullanici
from ..veritabani import motor, veritabani_oturumu
from .araclar import OturumFabrikasi
from .depolama import CheckpointYoneticisi
from .graf import AsistanGrafi
from .gunluk import olay_logla
from .hatalar import AsistanDepolamaHatasi, AsistanHatasi, llm_hatasini_siniflandir
from .llm import GeminiModelSaglayici
from .semalar import (
    EylemDurumu,
    EylemKararGirdisi,
    EylemKararYaniti,
    EylemSonucu,
    EylemTaslagi,
    IzOzeti,
    MesajCiktisi,
    MesajGonderGirdisi,
    OturumDetayCiktisi,
    OturumOlusturGirdisi,
    OturumOzetiCiktisi,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/asistan", tags=["asistan"])

_VARSAYILAN_BASLIK = "Yeni Sohbet"
_MAKS_BASLIK_UZUNLUGU = 60
_MAKS_OZET_UZUNLUGU = 120

_MESGUL_OTURUM_MESAJI = (
    "Bu oturumda devam eden bir işlem var. Lütfen tamamlanmasını bekleyin."
)


class _OturumKilitYoneticisi:
    """Oturum bazlı bloklamayan kilit tablosu; aktif iş yokken girdileri temizler."""

    def __init__(self) -> None:
        self._ana_kilit = threading.Lock()
        self._kilitler: dict[str, tuple[threading.Lock, int]] = {}

    def _edin_kilitsiz(self, oturum_id: str) -> bool:
        kayit = self._kilitler.get(oturum_id)
        if kayit is None:
            kilit = threading.Lock()
            sayac = 0
        else:
            kilit, sayac = kayit
        if not kilit.acquire(blocking=False):
            return False
        self._kilitler[oturum_id] = (kilit, sayac + 1)
        return True

    def _birak_kilitsiz(self, oturum_id: str) -> None:
        kayit = self._kilitler.get(oturum_id)
        if kayit is None:
            return
        kilit, sayac = kayit
        if kilit.locked():
            kilit.release()
        kalan = sayac - 1
        if kalan <= 0:
            self._kilitler.pop(oturum_id, None)
        else:
            self._kilitler[oturum_id] = (kilit, kalan)

    def edin(self, oturum_id: str) -> bool:
        """Oturum kilidini bloklamadan almayı dener; başarılıysa True döner."""
        with self._ana_kilit:
            return self._edin_kilitsiz(oturum_id)

    def birak(self, oturum_id: str) -> None:
        """Alınan oturum kilidini bırakır ve aktif kullanım kalmadıysa tablodan siler."""
        with self._ana_kilit:
            self._birak_kilitsiz(oturum_id)

    def edin_hepsi(self, oturum_idleri: list[str]) -> tuple[bool, list[str]]:
        """Verilen oturum kilitlerini ölü kilitlenme olmadan sıralı ve atomik biçimde edinir."""
        sirali_idleri = sorted(set(oturum_idleri))
        if not sirali_idleri:
            return True, []
        with self._ana_kilit:
            edinilenler: list[str] = []
            for oturum_id in sirali_idleri:
                if not self._edin_kilitsiz(oturum_id):
                    for alinan_id in reversed(edinilenler):
                        self._birak_kilitsiz(alinan_id)
                    return False, []
                edinilenler.append(oturum_id)
            return True, edinilenler

    def birak_hepsi(self, oturum_idleri: list[str]) -> None:
        """Edinilmiş tüm oturum kilitlerini ters sırada serbest bırakır."""
        if not oturum_idleri:
            return
        with self._ana_kilit:
            for oturum_id in reversed(oturum_idleri):
                self._birak_kilitsiz(oturum_id)


_checkpoint_kilidi = threading.Lock()
_oturum_kilitleri = _OturumKilitYoneticisi()
_checkpoint_yoneticisi: CheckpointYoneticisi | None = None
_asistan_grafi: AsistanGrafi | None = None
_graf_checkpointer_ref: CheckpointYoneticisi | None = None


def oturum_kilitleri_edin_hepsi(oturum_idleri: list[str]) -> tuple[bool, list[str]]:
    """Birden fazla oturum kilidini atomik ve bloklamadan edinir."""
    return _oturum_kilitleri.edin_hepsi(oturum_idleri)


def oturum_kilitleri_birak_hepsi(oturum_idleri: list[str]) -> None:
    """Daha önce edinilmiş oturum kilitlerini serbest bırakır."""
    _oturum_kilitleri.birak_hepsi(oturum_idleri)


def checkpoint_yoneticisi_getir() -> CheckpointYoneticisi:
    """Uygulama seviyesinde tembel CheckpointYoneticisi örneği döndürür."""
    global _checkpoint_yoneticisi
    with _checkpoint_kilidi:
        if _checkpoint_yoneticisi is None:
            try:
                _checkpoint_yoneticisi = CheckpointYoneticisi(ayarlar.asistan_checkpoint_db_yolu)
            except AsistanDepolamaHatasi as hata:
                olay_logla(
                    logger,
                    logging.ERROR,
                    "checkpoint_baslatma_hatasi",
                    "Asistan oturum belleği başlatılamadı.",
                    exc_info=True,
                    db_yolu=ayarlar.asistan_checkpoint_db_yolu,
                    detay=hata.detay,
                )
                raise HTTPException(
                    status_code=503,
                    detail="Asistan oturum belleği başlatılamadı.",
                ) from hata
        return _checkpoint_yoneticisi


def checkpoint_yoneticisini_kapat() -> None:
    """Uygulama kapanışında paylaşılan checkpoint SQLite bağlantısını kapatır."""
    global _checkpoint_yoneticisi, _asistan_grafi, _graf_checkpointer_ref
    with _checkpoint_kilidi:
        if _checkpoint_yoneticisi is not None:
            _checkpoint_yoneticisi.kapat()
            _checkpoint_yoneticisi = None
            olay_logla(
                logger,
                logging.INFO,
                "checkpoint_yoneticisi_kapatildi",
                "Paylaşılan checkpoint yöneticisi kapatıldı.",
            )
        _asistan_grafi = None
        _graf_checkpointer_ref = None


def asistan_oturum_fabrikasi_getir() -> OturumFabrikasi:
    """Graf düğümleri için kısa ömürlü SQLAlchemy oturum fabrikası döndürür."""

    @contextmanager
    def fabrika() -> Iterator[Session]:
        with Session(motor) as oturum:
            yield oturum

    return fabrika


def asistan_grafi_getir(
    checkpointer: Annotated[CheckpointYoneticisi, Depends(checkpoint_yoneticisi_getir)],
) -> AsistanGrafi:
    """LangGraph multi-agent graf örneğini döndürür."""
    global _asistan_grafi, _graf_checkpointer_ref
    with _checkpoint_kilidi:
        if checkpointer is _checkpoint_yoneticisi:
            if _asistan_grafi is None or _graf_checkpointer_ref is not checkpointer:
                _asistan_grafi = AsistanGrafi(
                    checkpointer=checkpointer,
                    model_saglayici=GeminiModelSaglayici(ayarlar),
                    zaman_asimi_saniye=ayarlar.asistan_zaman_asimi_saniye,
                )
                _graf_checkpointer_ref = checkpointer
            return _asistan_grafi

    return AsistanGrafi(
        checkpointer=checkpointer,
        model_saglayici=GeminiModelSaglayici(ayarlar),
        zaman_asimi_saniye=ayarlar.asistan_zaman_asimi_saniye,
    )


def _simdi_utc() -> datetime:
    """Veritabanı kayıtları için saat dilimsiz UTC zaman damgası üretir."""
    return datetime.now(UTC).replace(tzinfo=None)


def _metin_kisalt(metin: str, maks_uzunluk: int) -> str:
    """Boşlukları sıkıştırır ve metni belirtilen karakter sınırına kısaltır."""
    temiz = " ".join(metin.split())
    if len(temiz) <= maks_uzunluk:
        return temiz
    return temiz[: maks_uzunluk - 1].rstrip() + "…"


def _gecen_ms(baslangic: float) -> int:
    return int((time.monotonic() - baslangic) * 1000)


def _iz_ozeti_coz(
    ham: str | None,
    *,
    mesaj_id: int | None = None,
    oturum_id: str | None = None,
) -> IzOzeti | None:
    if not ham:
        return None
    try:
        return IzOzeti.model_validate(json.loads(ham))
    except (json.JSONDecodeError, ValidationError, TypeError):
        olay_logla(
            logger,
            logging.ERROR,
            "iz_ozeti_cozme_hatasi",
            "Kayıtlı analiz izi JSON verisi çözümlenemedi.",
            exc_info=True,
            mesaj_id=mesaj_id,
            oturum_id=oturum_id,
        )
        return None


def _eylem_taslagi_coz(
    ham: str | None,
    *,
    mesaj_id: int | None = None,
    oturum_id: str | None = None,
) -> EylemTaslagi | None:
    if not ham:
        return None
    try:
        return EylemTaslagi.model_validate(json.loads(ham))
    except (json.JSONDecodeError, ValidationError, TypeError):
        olay_logla(
            logger,
            logging.ERROR,
            "eylem_taslagi_cozme_hatasi",
            "Kayıtlı eylem taslağı JSON verisi çözümlenemedi.",
            exc_info=True,
            mesaj_id=mesaj_id,
            oturum_id=oturum_id,
        )
        return None


def _mesaj_ciktisi_olustur(kayit: AsistanMesaji) -> MesajCiktisi:
    return MesajCiktisi(
        id=kayit.id,
        rol=kayit.rol,  # type: ignore[arg-type]
        icerik=kayit.icerik,
        iz_ozeti=_iz_ozeti_coz(
            kayit.iz_ozeti_json,
            mesaj_id=kayit.id,
            oturum_id=kayit.oturum_id,
        ),
        eylem_taslagi=_eylem_taslagi_coz(
            kayit.eylem_taslagi_json,
            mesaj_id=kayit.id,
            oturum_id=kayit.oturum_id,
        ),
        eylem_durumu=kayit.eylem_durumu,  # type: ignore[arg-type]
        olusturulma_zamani=kayit.olusturulma_zamani,
    )


def _oturum_al_ve_dogrula(
    oturum: Session,
    oturum_id: str,
    kullanici_id: int,
    *,
    yenile: bool = False,
) -> AsistanOturumu:
    sorgu = select(AsistanOturumu).where(
        AsistanOturumu.id == oturum_id,
        AsistanOturumu.kullanici_id == kullanici_id,
    )
    if yenile:
        sorgu = sorgu.execution_options(populate_existing=True)
    kayit = oturum.scalar(sorgu)
    if kayit is None:
        olay_logla(
            logger,
            logging.WARNING,
            "oturum_bulunamadi",
            "Asistan oturumu bulunamadı veya kullanıcıya ait değil.",
            oturum_id=oturum_id,
            kullanici_id=kullanici_id,
        )
        raise HTTPException(status_code=404, detail="Asistan oturumu bulunamadı.")
    return kayit


def _bekleyen_onay_mesaji_bul(
    oturum: Session,
    oturum_id: str,
    kullanici_id: int,
) -> AsistanMesaji | None:
    return oturum.scalar(
        select(AsistanMesaji)
        .where(
            AsistanMesaji.oturum_id == oturum_id,
            AsistanMesaji.kullanici_id == kullanici_id,
            AsistanMesaji.eylem_durumu == "onay_bekliyor",
        )
        .order_by(AsistanMesaji.id.desc())
        .limit(1)
    )


def _hiz_siniri_denetle(kullanici_id: int) -> None:
    izinli, kalan_saniye = asistan_hiz_sinirlayici.kontrol_et(
        f"kullanici:{kullanici_id}",
        ayarlar.asistan_hiz_siniri,
        ayarlar.asistan_hiz_pencere_saniye,
    )
    if not izinli:
        olay_logla(
            logger,
            logging.WARNING,
            "hiz_siniri_asildi",
            "Kullanıcı asistan hız sınırını aştı.",
            kullanici_id=kullanici_id,
            sinir=ayarlar.asistan_hiz_siniri,
            pencere_saniye=ayarlar.asistan_hiz_pencere_saniye,
            kalan_saniye=kalan_saniye,
        )
        raise HTTPException(
            status_code=429,
            detail="Çok fazla asistan isteği. Lütfen biraz bekleyip tekrar deneyin.",
            headers={"Retry-After": str(kalan_saniye)},
        )


def _yapilandirma_denetle() -> None:
    saglayici = ayarlar.llm_saglayici.strip().casefold()
    if saglayici and saglayici != "gemini":
        olay_logla(
            logger,
            logging.ERROR,
            "yapilandirma_eksik_veya_gecersiz",
            "Desteklenmeyen LLM sağlayıcısı yapılandırılmış.",
            saglayici=ayarlar.llm_saglayici,
            neden="desteklenmeyen_saglayici",
        )
        raise HTTPException(
            status_code=503,
            detail=f"Desteklenmeyen LLM sağlayıcısı: '{ayarlar.llm_saglayici}'.",
        )
    if not ayarlar.gemini_api_key.strip():
        olay_logla(
            logger,
            logging.ERROR,
            "yapilandirma_eksik_veya_gecersiz",
            "GEMINI_API_KEY tanımlı değil.",
            saglayici=saglayici or "gemini",
            neden="api_anahtari_eksik",
        )
        raise HTTPException(
            status_code=503,
            detail="GEMINI_API_KEY tanımlı değil. Asistanı kullanmak için API anahtarı ayarlayın.",
        )
    if not ayarlar.gemini_hizli_model.strip() or not ayarlar.gemini_guclu_model.strip():
        olay_logla(
            logger,
            logging.ERROR,
            "yapilandirma_eksik_veya_gecersiz",
            "Gemini model adları eksik.",
            saglayici=saglayici or "gemini",
            neden="model_adi_eksik",
        )
        raise HTTPException(
            status_code=503,
            detail="Asistan model yapılandırması eksik. GEMINI_HIZLI_MODEL ve GEMINI_GUCLU_MODEL ayarlayın.",
        )


def _sse_olay_bicimle(tur: str, veri: dict[str, Any]) -> str:
    govde = json.dumps(veri, ensure_ascii=False, default=str)
    return f"event: {tur}\ndata: {govde}\n\n"


@router.get("/oturumlar", response_model=list[OturumOzetiCiktisi])
def oturumlari_listele(
    kullanici: Annotated[Kullanici, Depends(mevcut_kullanici)],
    oturum: Annotated[Session, Depends(veritabani_oturumu)],
) -> list[OturumOzetiCiktisi]:
    """Kullanıcının asistan oturumlarını en güncel olandan başlayarak listeler."""
    bas = time.monotonic()
    try:
        kayitlar = list(
            oturum.scalars(
                select(AsistanOturumu)
                .where(AsistanOturumu.kullanici_id == kullanici.id)
                .order_by(AsistanOturumu.guncellenme_zamani.desc(), AsistanOturumu.id.desc())
            ).all()
        )
        if not kayitlar:
            olay_logla(
                logger,
                logging.DEBUG,
                "oturumlar_listelendi",
                "Kullanıcının asistan oturumları listelendi.",
                kullanici_id=kullanici.id,
                oturum_sayisi=0,
                sure_ms=_gecen_ms(bas),
            )
            return []

        oturum_idleri = [k.id for k in kayitlar]

        bekleyen_idler = set(
            oturum.scalars(
                select(AsistanMesaji.oturum_id)
                .where(
                    AsistanMesaji.kullanici_id == kullanici.id,
                    AsistanMesaji.oturum_id.in_(oturum_idleri),
                    AsistanMesaji.eylem_durumu == "onay_bekliyor",
                )
                .distinct()
            ).all()
        )

        son_id_alt_sorgusu = (
            select(func.max(AsistanMesaji.id).label("son_id"))
            .where(
                AsistanMesaji.kullanici_id == kullanici.id,
                AsistanMesaji.oturum_id.in_(oturum_idleri),
            )
            .group_by(AsistanMesaji.oturum_id)
            .subquery()
        )
        son_mesajlar = list(
            oturum.scalars(
                select(AsistanMesaji).join(
                    son_id_alt_sorgusu,
                    AsistanMesaji.id == son_id_alt_sorgusu.c.son_id,
                )
            ).all()
        )
        son_ozet_haritasi = {
            m.oturum_id: _metin_kisalt(m.icerik, _MAKS_OZET_UZUNLUGU) for m in son_mesajlar
        }
    except SQLAlchemyError as hata:
        olay_logla(
            logger,
            logging.ERROR,
            "oturumlar_listeleme_hatasi",
            "Asistan oturumları listelenirken veritabanı hatası oluştu.",
            exc_info=True,
            kullanici_id=kullanici.id,
            sure_ms=_gecen_ms(bas),
        )
        raise HTTPException(
            status_code=503,
            detail="Asistan oturumları şu anda yüklenemiyor.",
        ) from hata

    olay_logla(
        logger,
        logging.DEBUG,
        "oturumlar_listelendi",
        "Kullanıcının asistan oturumları listelendi.",
        kullanici_id=kullanici.id,
        oturum_sayisi=len(kayitlar),
        bekleyen_onay_sayisi=len(bekleyen_idler),
        sure_ms=_gecen_ms(bas),
    )
    return [
        OturumOzetiCiktisi(
            id=k.id,
            baslik=k.baslik,
            olusturulma_zamani=k.olusturulma_zamani,
            guncellenme_zamani=k.guncellenme_zamani,
            bekleyen_onay_var_mi=k.id in bekleyen_idler,
            son_mesaj_ozeti=son_ozet_haritasi.get(k.id),
        )
        for k in kayitlar
    ]


@router.post("/oturumlar", status_code=201, response_model=OturumOzetiCiktisi)
def oturum_olustur(
    kullanici: Annotated[Kullanici, Depends(mevcut_kullanici)],
    oturum: Annotated[Session, Depends(veritabani_oturumu)],
    girdi: OturumOlusturGirdisi = Body(default_factory=OturumOlusturGirdisi),
) -> OturumOzetiCiktisi:
    """Yeni bir asistan sohbet oturumu oluşturur."""
    simdi = _simdi_utc()
    kayit = AsistanOturumu(
        id=str(uuid.uuid4()),
        kullanici_id=kullanici.id,
        baslik=girdi.baslik or _VARSAYILAN_BASLIK,
        olusturulma_zamani=simdi,
        guncellenme_zamani=simdi,
    )
    try:
        oturum.add(kayit)
        oturum.commit()
        oturum.refresh(kayit)
    except SQLAlchemyError as hata:
        oturum.rollback()
        olay_logla(
            logger,
            logging.ERROR,
            "oturum_olusturma_hatasi",
            "Yeni asistan oturumu oluşturulamadı.",
            exc_info=True,
            kullanici_id=kullanici.id,
        )
        raise HTTPException(
            status_code=503,
            detail="Yeni asistan oturumu oluşturulamadı.",
        ) from hata

    olay_logla(
        logger,
        logging.INFO,
        "oturum_olusturuldu",
        "Yeni asistan oturumu oluşturuldu.",
        oturum_id=kayit.id,
        kullanici_id=kullanici.id,
        ozel_baslik=bool(girdi.baslik),
    )
    return OturumOzetiCiktisi(
        id=kayit.id,
        baslik=kayit.baslik,
        olusturulma_zamani=kayit.olusturulma_zamani,
        guncellenme_zamani=kayit.guncellenme_zamani,
        bekleyen_onay_var_mi=False,
        son_mesaj_ozeti=None,
    )


@router.get("/oturumlar/{oturum_id}", response_model=OturumDetayCiktisi)
def oturum_detayi_getir(
    oturum_id: str,
    kullanici: Annotated[Kullanici, Depends(mevcut_kullanici)],
    oturum: Annotated[Session, Depends(veritabani_oturumu)],
) -> OturumDetayCiktisi:
    """Seçili oturumun üst bilgisini ve kronolojik mesaj geçmişini döndürür."""
    bas = time.monotonic()
    kayit = _oturum_al_ve_dogrula(oturum, oturum_id, kullanici.id)
    mesajlar = list(
        oturum.scalars(
            select(AsistanMesaji)
            .where(
                AsistanMesaji.oturum_id == oturum_id,
                AsistanMesaji.kullanici_id == kullanici.id,
            )
            .order_by(AsistanMesaji.id.asc())
        ).all()
    )
    olay_logla(
        logger,
        logging.DEBUG,
        "oturum_detayi_getirildi",
        "Asistan oturum detayı getirildi.",
        oturum_id=oturum_id,
        kullanici_id=kullanici.id,
        mesaj_sayisi=len(mesajlar),
        sure_ms=_gecen_ms(bas),
    )
    return OturumDetayCiktisi(
        id=kayit.id,
        baslik=kayit.baslik,
        olusturulma_zamani=kayit.olusturulma_zamani,
        guncellenme_zamani=kayit.guncellenme_zamani,
        mesajlar=[_mesaj_ciktisi_olustur(m) for m in mesajlar],
    )


@router.delete("/oturumlar/{oturum_id}", status_code=204)
def oturum_sil(
    oturum_id: str,
    kullanici: Annotated[Kullanici, Depends(mevcut_kullanici)],
    oturum: Annotated[Session, Depends(veritabani_oturumu)],
    checkpointer: Annotated[CheckpointYoneticisi, Depends(checkpoint_yoneticisi_getir)],
) -> Response:
    """Oturumu, mesajlarını ve ilgili LangGraph checkpoint durumunu kalıcı siler."""
    bas = time.monotonic()
    kullanici_id = kullanici.id
    _oturum_al_ve_dogrula(oturum, oturum_id, kullanici_id)
    if not _oturum_kilitleri.edin(oturum_id):
        olay_logla(
            logger,
            logging.WARNING,
            "oturum_kilitli",
            "Aktif işlem nedeniyle oturum silinemedi.",
            islem="oturum_sil",
            oturum_id=oturum_id,
            kullanici_id=kullanici_id,
        )
        raise HTTPException(status_code=409, detail=_MESGUL_OTURUM_MESAJI)

    try:
        _oturum_al_ve_dogrula(oturum, oturum_id, kullanici_id, yenile=True)
        try:
            checkpointer.thread_sil(oturum_id)
        except Exception as hata:
            olay_logla(
                logger,
                logging.ERROR,
                "oturum_checkpoint_silme_hatasi",
                "Oturum checkpoint kayıtları temizlenemedi.",
                exc_info=True,
                oturum_id=oturum_id,
                kullanici_id=kullanici_id,
            )
            raise HTTPException(
                status_code=500,
                detail="Oturum geçmişi temizlenemediği için silme tamamlanamadı.",
            ) from hata

        try:
            oturum.execute(
                delete(AsistanMesaji).where(
                    AsistanMesaji.oturum_id == oturum_id,
                    AsistanMesaji.kullanici_id == kullanici_id,
                )
            )
            oturum.execute(
                delete(AsistanOturumu).where(
                    AsistanOturumu.id == oturum_id,
                    AsistanOturumu.kullanici_id == kullanici_id,
                )
            )
            oturum.commit()
        except SQLAlchemyError as hata:
            oturum.rollback()
            olay_logla(
                logger,
                logging.ERROR,
                "oturum_veritabani_silme_hatasi",
                "Oturum veritabanı kayıtları silinemedi.",
                exc_info=True,
                oturum_id=oturum_id,
                kullanici_id=kullanici_id,
            )
            raise HTTPException(
                status_code=500,
                detail="Oturum kayıtları silinirken veritabanı hatası oluştu.",
            ) from hata

        olay_logla(
            logger,
            logging.INFO,
            "oturum_silindi",
            "Asistan oturumu ve checkpoint kayıtları silindi.",
            oturum_id=oturum_id,
            kullanici_id=kullanici_id,
            sure_ms=_gecen_ms(bas),
        )
        return Response(status_code=204)
    finally:
        _oturum_kilitleri.birak(oturum_id)


@router.post("/oturumlar/{oturum_id}/mesajlar")
def mesaj_gonder(
    oturum_id: str,
    girdi: MesajGonderGirdisi,
    kullanici: Annotated[Kullanici, Depends(mevcut_kullanici)],
    oturum: Annotated[Session, Depends(veritabani_oturumu)],
    graf: Annotated[AsistanGrafi, Depends(asistan_grafi_getir)],
    oturum_fabrikasi: Annotated[OturumFabrikasi, Depends(asistan_oturum_fabrikasi_getir)],
) -> StreamingResponse:
    """Kullanıcı mesajını multi-agent graf üzerinde çalıştırıp buffered SSE akışı döndürür."""
    # SSE başlamadan önce tüm ön kontroller tamamlanır; böylece gerçek HTTP kodları döner.
    kullanici_id = kullanici.id
    _oturum_al_ve_dogrula(oturum, oturum_id, kullanici_id)
    if not _oturum_kilitleri.edin(oturum_id):
        olay_logla(
            logger,
            logging.WARNING,
            "oturum_kilitli",
            "Aktif işlem nedeniyle yeni mesaj kabul edilmedi.",
            islem="mesaj_gonder",
            oturum_id=oturum_id,
            kullanici_id=kullanici_id,
        )
        raise HTTPException(status_code=409, detail=_MESGUL_OTURUM_MESAJI)

    kilit_akisa_devredildi = False
    try:
        oturum_kaydi = _oturum_al_ve_dogrula(oturum, oturum_id, kullanici_id, yenile=True)
        if _bekleyen_onay_mesaji_bul(oturum, oturum_id, kullanici_id) is not None:
            olay_logla(
                logger,
                logging.WARNING,
                "bekleyen_onay_engeli",
                "Onay bekleyen eylem varken yeni mesaj gönderimi reddedildi.",
                oturum_id=oturum_id,
                kullanici_id=kullanici_id,
            )
            raise HTTPException(
                status_code=409,
                detail="Bu oturumda onay bekleyen bir eylem var. Lütfen önce onaylayın veya reddedin.",
            )
        _yapilandirma_denetle()
        _hiz_siniri_denetle(kullanici_id)

        mevcut_kullanici_mesaj_sayisi = (
            oturum.scalar(
                select(func.count())
                .select_from(AsistanMesaji)
                .where(
                    AsistanMesaji.oturum_id == oturum_id,
                    AsistanMesaji.kullanici_id == kullanici_id,
                    AsistanMesaji.rol == "kullanici",
                )
            )
            or 0
        )

        simdi = _simdi_utc()
        ilk_mesaj = mevcut_kullanici_mesaj_sayisi == 0
        if ilk_mesaj and oturum_kaydi.baslik == _VARSAYILAN_BASLIK:
            oturum_kaydi.baslik = _metin_kisalt(girdi.mesaj, _MAKS_BASLIK_UZUNLUGU)
        oturum_kaydi.guncellenme_zamani = simdi

        try:
            oturum.add(
                AsistanMesaji(
                    oturum_id=oturum_id,
                    kullanici_id=kullanici_id,
                    rol="kullanici",
                    icerik=girdi.mesaj,
                    eylem_durumu="yok",
                    olusturulma_zamani=simdi,
                )
            )
            oturum.commit()
        except SQLAlchemyError as hata:
            oturum.rollback()
            olay_logla(
                logger,
                logging.ERROR,
                "kullanici_mesaji_kayit_hatasi",
                "Kullanıcı mesajı veritabanına kaydedilemedi.",
                exc_info=True,
                oturum_id=oturum_id,
                kullanici_id=kullanici_id,
            )
            raise HTTPException(
                status_code=503,
                detail="Mesajınız kaydedilemedi. Lütfen tekrar deneyin.",
            ) from hata

        olay_logla(
            logger,
            logging.INFO,
            "kullanici_mesaji_kaydedildi",
            "Kullanıcı mesajı kaydedildi ve SSE akışı başlatılıyor.",
            oturum_id=oturum_id,
            kullanici_id=kullanici_id,
            mesaj_uzunlugu=len(girdi.mesaj),
            ilk_mesaj=ilk_mesaj,
        )

        def olay_akisi() -> Iterator[str]:
            akis_bas = time.monotonic()
            bekleyen_taslak: dict[str, Any] | None = None
            try:
                for olay in graf.calistir(
                    oturum_id=oturum_id,
                    kullanici_id=kullanici_id,
                    oturum_fabrikasi=oturum_fabrikasi,
                    mesaj=girdi.mesaj,
                ):
                    if olay.tur == "eylem_onayi":
                        taslak_degeri = olay.veri.get("eylemTaslagi")
                        if isinstance(taslak_degeri, dict):
                            bekleyen_taslak = taslak_degeri
                        continue

                    if olay.tur == "hata":
                        olay_logla(
                            logger,
                            logging.WARNING,
                            "sse_hata_gonderildi",
                            "SSE akışı hata olayı iletildi.",
                            oturum_id=oturum_id,
                            kullanici_id=kullanici_id,
                            hata_kodu=olay.veri.get("kod"),
                            sure_ms=_gecen_ms(akis_bas),
                        )
                        yield _sse_olay_bicimle(olay.tur, olay.veri)
                        continue

                    if olay.tur == "tamamlandi":
                        iz_ozeti_veri = olay.veri.get("izOzeti")
                        eylem_durumu = str(olay.veri.get("eylemDurumu") or "yok")
                        yanit_metni = str(olay.veri.get("metin") or "")
                        kayit_zamani = _simdi_utc()

                        try:
                            with oturum_fabrikasi() as db:
                                aktif_oturum = db.get(AsistanOturumu, oturum_id)
                                if aktif_oturum is None:
                                    olay_logla(
                                        logger,
                                        logging.WARNING,
                                        "akis_oturum_bulunamadi",
                                        "Yanıt kaydedilirken oturum bulunamadı.",
                                        oturum_id=oturum_id,
                                        kullanici_id=kullanici_id,
                                    )
                                    yield _sse_olay_bicimle(
                                        "hata",
                                        {
                                            "kod": "oturum_bulunamadi",
                                            "mesaj": "Oturum artık mevcut olmadığı için yanıt kaydedilemedi.",
                                        },
                                    )
                                    return
                                asistan_mesaji = AsistanMesaji(
                                    oturum_id=oturum_id,
                                    kullanici_id=kullanici_id,
                                    rol="asistan",
                                    icerik=yanit_metni,
                                    iz_ozeti_json=(
                                        json.dumps(iz_ozeti_veri, ensure_ascii=False)
                                        if iz_ozeti_veri is not None
                                        else None
                                    ),
                                    eylem_taslagi_json=(
                                        json.dumps(bekleyen_taslak, ensure_ascii=False)
                                        if bekleyen_taslak is not None
                                        else None
                                    ),
                                    eylem_durumu=eylem_durumu,
                                    olusturulma_zamani=kayit_zamani,
                                )
                                db.add(asistan_mesaji)
                                aktif_oturum.guncellenme_zamani = kayit_zamani
                                db.commit()
                                db.refresh(asistan_mesaji)
                                mesaj_id = asistan_mesaji.id
                        except SQLAlchemyError:
                            olay_logla(
                                logger,
                                logging.ERROR,
                                "asistan_mesaji_kayit_hatasi",
                                "Asistan yanıtı veritabanına kaydedilemedi.",
                                exc_info=True,
                                oturum_id=oturum_id,
                                kullanici_id=kullanici_id,
                                sure_ms=_gecen_ms(akis_bas),
                            )
                            yield _sse_olay_bicimle(
                                "hata",
                                {
                                    "kod": "depolama_hatasi",
                                    "mesaj": "Asistan yanıtı veritabanına kaydedilemedi.",
                                },
                            )
                            return

                        olay_logla(
                            logger,
                            logging.INFO,
                            "sse_akis_tamamlandi",
                            "Asistan SSE akışı tamamlandı.",
                            oturum_id=oturum_id,
                            kullanici_id=kullanici_id,
                            mesaj_id=mesaj_id,
                            eylem_durumu=eylem_durumu,
                            sure_ms=_gecen_ms(akis_bas),
                        )

                        if bekleyen_taslak is not None:
                            yield _sse_olay_bicimle(
                                "eylem_onayi",
                                {
                                    "mesajId": mesaj_id,
                                    "eylemTaslagi": bekleyen_taslak,
                                },
                            )

                        yield _sse_olay_bicimle(
                            "tamamlandi",
                            {
                                "mesajId": mesaj_id,
                                "izOzeti": iz_ozeti_veri,
                                "eylemDurumu": eylem_durumu,
                            },
                        )
                        continue

                    yield _sse_olay_bicimle(olay.tur, olay.veri)
            except GeneratorExit:
                olay_logla(
                    logger,
                    logging.INFO,
                    "sse_istemci_baglantisi_kesildi",
                    "İstemci SSE akış bağlantısını kapattı.",
                    oturum_id=oturum_id,
                    kullanici_id=kullanici_id,
                    sure_ms=_gecen_ms(akis_bas),
                )
                raise
            except Exception as hata:  # noqa: BLE001
                sinifli = llm_hatasini_siniflandir(hata)
                olay_logla(
                    logger,
                    logging.ERROR,
                    "sse_akis_hatasi",
                    "Asistan SSE akışı hatası.",
                    exc_info=True,
                    oturum_id=oturum_id,
                    kullanici_id=kullanici_id,
                    hata_kodu=sinifli.kod,
                    hata_turu=type(hata).__name__,
                    detay=sinifli.detay,
                    sure_ms=_gecen_ms(akis_bas),
                )
                sse_kodu = (
                    sinifli.kod
                    if isinstance(hata, AsistanHatasi) or sinifli.kod != "graf_hatasi"
                    else "akis_hatasi"
                )
                yield _sse_olay_bicimle(
                    "hata",
                    {
                        "kod": sse_kodu,
                        "mesaj": sinifli.mesaj,
                    },
                )
            finally:
                _oturum_kilitleri.birak(oturum_id)

        yanit = StreamingResponse(
            olay_akisi(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
            },
        )
        kilit_akisa_devredildi = True
        return yanit
    finally:
        if not kilit_akisa_devredildi:
            _oturum_kilitleri.birak(oturum_id)


@router.post("/oturumlar/{oturum_id}/eylem-karari", response_model=EylemKararYaniti)
def eylem_karari_ver(
    oturum_id: str,
    girdi: EylemKararGirdisi,
    kullanici: Annotated[Kullanici, Depends(mevcut_kullanici)],
    oturum: Annotated[Session, Depends(veritabani_oturumu)],
    graf: Annotated[AsistanGrafi, Depends(asistan_grafi_getir)],
    oturum_fabrikasi: Annotated[OturumFabrikasi, Depends(asistan_oturum_fabrikasi_getir)],
) -> EylemKararYaniti:
    """Onay bekleyen HITL yazma taslağını onaylar veya reddeder."""
    bas = time.monotonic()
    kullanici_id = kullanici.id
    _oturum_al_ve_dogrula(oturum, oturum_id, kullanici_id)
    if not _oturum_kilitleri.edin(oturum_id):
        olay_logla(
            logger,
            logging.WARNING,
            "oturum_kilitli",
            "Aktif işlem nedeniyle eylem kararı kabul edilmedi.",
            islem="eylem_karari_ver",
            oturum_id=oturum_id,
            kullanici_id=kullanici_id,
        )
        raise HTTPException(status_code=409, detail=_MESGUL_OTURUM_MESAJI)

    try:
        _oturum_al_ve_dogrula(oturum, oturum_id, kullanici_id, yenile=True)
        bekleyen_mesaj = _bekleyen_onay_mesaji_bul(oturum, oturum_id, kullanici_id)
        if bekleyen_mesaj is None:
            olay_logla(
                logger,
                logging.WARNING,
                "bekleyen_eylem_yok",
                "Onay bekleyen eylem bulunamadı.",
                oturum_id=oturum_id,
                kullanici_id=kullanici_id,
                karar=girdi.karar,
            )
            raise HTTPException(
                status_code=409,
                detail="Bu oturumda onay bekleyen eylem bulunmuyor.",
            )

        taslak = _eylem_taslagi_coz(
            bekleyen_mesaj.eylem_taslagi_json,
            mesaj_id=bekleyen_mesaj.id,
            oturum_id=oturum_id,
        )
        if taslak is None:
            olay_logla(
                logger,
                logging.WARNING,
                "bekleyen_taslak_okunamadi",
                "Bekleyen eylem taslağı okunamadı.",
                oturum_id=oturum_id,
                kullanici_id=kullanici_id,
                mesaj_id=bekleyen_mesaj.id,
            )
            raise HTTPException(
                status_code=409,
                detail="Bekleyen eylem taslağı okunamadı.",
            )

        _hiz_siniri_denetle(kullanici_id)
        bekleyen_mesaj_id = bekleyen_mesaj.id

        try:
            sonuc_metni, eylem_sonucu, iz_ozeti = graf.karar_uygula(
                oturum_id=oturum_id,
                kullanici_id=kullanici_id,
                oturum_fabrikasi=oturum_fabrikasi,
                karar=girdi.karar,
            )
        except ValueError as hata:
            olay_logla(
                logger,
                logging.WARNING,
                "eylem_karari_gecersiz_durum",
                "Eylem kararı uygulanırken geçersiz durum hatası.",
                oturum_id=oturum_id,
                kullanici_id=kullanici_id,
                karar=girdi.karar,
                hata_mesaji=str(hata),
            )
            raise HTTPException(status_code=409, detail=str(hata)) from hata
        except AsistanHatasi as hata:
            olay_logla(
                logger,
                logging.ERROR,
                "eylem_karari_asistan_hatasi",
                "Eylem kararı uygulanırken asistan hatası oluştu.",
                exc_info=True,
                oturum_id=oturum_id,
                kullanici_id=kullanici_id,
                karar=girdi.karar,
                hata_kodu=hata.kod,
                durum_kodu=hata.durum_kodu,
                detay=hata.detay,
            )
            raise HTTPException(status_code=hata.durum_kodu, detail=hata.mesaj) from hata
        except Exception as hata:
            olay_logla(
                logger,
                logging.ERROR,
                "eylem_karari_beklenmeyen_hatasi",
                "Eylem kararı uygulanırken beklenmeyen hata oluştu.",
                exc_info=True,
                oturum_id=oturum_id,
                kullanici_id=kullanici_id,
                karar=girdi.karar,
                hata_turu=type(hata).__name__,
            )
            raise HTTPException(
                status_code=500,
                detail="Eylem kararı uygulanırken beklenmeyen bir hata oluştu.",
            ) from hata

        if girdi.karar == "reddet":
            yeni_durum: EylemDurumu = "reddedildi"
            nihai_sonuc = eylem_sonucu or EylemSonucu(
                basarili=False,
                eylem_turu=taslak.eylem_turu,
                kayit_id=None,
                mesaj=sonuc_metni or "Eylem iptal edildi; veritabanında değişiklik yapılmadı.",
                hata_kodu=None,
            )
        elif eylem_sonucu is not None and eylem_sonucu.basarili:
            yeni_durum = "onaylandi"
            nihai_sonuc = eylem_sonucu
        else:
            yeni_durum = "hata"
            nihai_sonuc = eylem_sonucu or EylemSonucu(
                basarili=False,
                eylem_turu=taslak.eylem_turu,
                kayit_id=None,
                mesaj=sonuc_metni or "Eylem yürütülürken hata oluştu.",
                hata_kodu=500,
            )

        simdi = _simdi_utc()
        try:
            with oturum_fabrikasi() as db:
                taslak_kaydi = db.scalar(
                    select(AsistanMesaji).where(
                        AsistanMesaji.id == bekleyen_mesaj_id,
                        AsistanMesaji.oturum_id == oturum_id,
                        AsistanMesaji.kullanici_id == kullanici_id,
                    )
                )
                if taslak_kaydi is None or taslak_kaydi.eylem_durumu != "onay_bekliyor":
                    raise HTTPException(
                        status_code=409,
                        detail="Bu oturumda onay bekleyen eylem bulunmuyor.",
                    )

                taslak_kaydi.eylem_durumu = yeni_durum
                sonuc_mesaji = AsistanMesaji(
                    oturum_id=oturum_id,
                    kullanici_id=kullanici_id,
                    rol="asistan",
                    icerik=sonuc_metni or nihai_sonuc.mesaj,
                    iz_ozeti_json=json.dumps(iz_ozeti.model_dump(by_alias=True), ensure_ascii=False),
                    eylem_taslagi_json=None,
                    eylem_durumu="yok",
                    olusturulma_zamani=simdi,
                )
                db.add(sonuc_mesaji)

                oturum_kaydi = db.get(AsistanOturumu, oturum_id)
                if oturum_kaydi is not None:
                    oturum_kaydi.guncellenme_zamani = simdi

                db.commit()
                db.refresh(taslak_kaydi)
                db.refresh(sonuc_mesaji)

                olay_logla(
                    logger,
                    logging.INFO if yeni_durum != "hata" else logging.WARNING,
                    "eylem_karari_tamamlandi",
                    "Eylem kararı işlendi.",
                    oturum_id=oturum_id,
                    kullanici_id=kullanici_id,
                    karar=girdi.karar,
                    yeni_durum=yeni_durum,
                    eylem_turu=nihai_sonuc.eylem_turu,
                    kayit_id=nihai_sonuc.kayit_id,
                    hata_kodu=nihai_sonuc.hata_kodu,
                    sure_ms=_gecen_ms(bas),
                )
                return EylemKararYaniti(
                    guncellenen_taslak_mesaji=_mesaj_ciktisi_olustur(taslak_kaydi),
                    sonuc_mesaji=_mesaj_ciktisi_olustur(sonuc_mesaji),
                    eylem_sonucu=nihai_sonuc,
                )
        except SQLAlchemyError as hata:
            olay_logla(
                logger,
                logging.ERROR,
                "eylem_karari_kayit_hatasi",
                "Eylem kararı sonucu veritabanına kaydedilemedi.",
                exc_info=True,
                oturum_id=oturum_id,
                kullanici_id=kullanici_id,
                karar=girdi.karar,
            )
            raise HTTPException(
                status_code=500,
                detail="Eylem kararı sonucu kaydedilirken veritabanı hatası oluştu.",
            ) from hata
    finally:
        _oturum_kilitleri.birak(oturum_id)
