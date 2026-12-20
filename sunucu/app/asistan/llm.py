"""LLM sağlayıcı soyutlaması ve Gemini model adaptörü."""

import logging
import threading
import time
from typing import Any, Protocol

from ..ayarlar import Ayarlar
from .gunluk import olay_logla
from .hatalar import AsistanHatasi, AsistanYapilandirmaHatasi, llm_hatasini_siniflandir

logger = logging.getLogger(__name__)

__all__ = [
    "AsistanHatasi",
    "AsistanYapilandirmaHatasi",
    "GeminiModelSaglayici",
    "ModelSaglayici",
    "llm_hatasini_siniflandir",
]


class ModelSaglayici(Protocol):
    """Çoklu ajan grafına hızlı ve güçlü sohbet modelleri sağlayan arayüz."""

    def hizli_model_getir(self) -> Any:
        """Yönlendirme, araç çağırma ve hafif doğrulama için hızlı modeli döndürür."""
        ...

    def guclu_model_getir(self) -> Any:
        """Derin analiz sentezi için güçlü modeli döndürür."""
        ...


class GeminiModelSaglayici:
    """Ayarlar üzerinden Google Gemini sohbet modellerini tembel biçimde oluşturur."""

    def __init__(self, ayarlar: Ayarlar) -> None:
        self._ayarlar = ayarlar
        self._kilit = threading.Lock()
        self._hizli_model: Any | None = None
        self._guclu_model: Any | None = None

    def _yapilandirma_dogrula(self) -> str:
        saglayici = self._ayarlar.llm_saglayici.strip().casefold()
        if saglayici and saglayici != "gemini":
            mesaj = f"Desteklenmeyen LLM sağlayıcısı: '{self._ayarlar.llm_saglayici}'."
            olay_logla(
                logger,
                logging.ERROR,
                "llm_yapilandirma_hatasi",
                mesaj,
                saglayici=self._ayarlar.llm_saglayici,
            )
            raise AsistanYapilandirmaHatasi(mesaj)
        anahtar = self._ayarlar.gemini_api_key.strip()
        if not anahtar:
            mesaj = "GEMINI_API_KEY tanımlı değil. Asistanı kullanmak için API anahtarı ayarlayın."
            olay_logla(
                logger,
                logging.ERROR,
                "llm_yapilandirma_hatasi",
                "GEMINI_API_KEY eksik veya boş.",
                saglayici=saglayici or "gemini",
            )
            raise AsistanYapilandirmaHatasi(mesaj)
        return anahtar

    def _model_olustur(self, model_adi: str, sicaklik: float) -> Any:
        anahtar = self._yapilandirma_dogrula()
        temiz_model = model_adi.strip()
        if not temiz_model:
            olay_logla(
                logger,
                logging.ERROR,
                "llm_model_adi_eksik",
                "LLM model adı tanımlı değil.",
                saglayici="gemini",
            )
            raise AsistanYapilandirmaHatasi("LLM model adı tanımlı değil.")

        bas = time.monotonic()
        olay_logla(
            logger,
            logging.INFO,
            "llm_model_olusturuluyor",
            "Gemini modeli başlatılıyor.",
            saglayici="gemini",
            model=temiz_model,
            sicaklik=sicaklik,
            zaman_asimi_saniye=self._ayarlar.asistan_zaman_asimi_saniye,
        )
        try:
            from langchain_google_genai import ChatGoogleGenerativeAI
        except ImportError as hata:
            olay_logla(
                logger,
                logging.ERROR,
                "llm_paket_eksik",
                "langchain-google-genai paketi içe aktarılamadı.",
                exc_info=True,
                model=temiz_model,
            )
            raise AsistanYapilandirmaHatasi("langchain-google-genai paketi kurulu değil.") from hata

        try:
            model = ChatGoogleGenerativeAI(
                model=temiz_model,
                google_api_key=anahtar,
                temperature=sicaklik,
                timeout=self._ayarlar.asistan_zaman_asimi_saniye,
                max_retries=1,
            )
        except Exception as hata:
            sinifli = llm_hatasini_siniflandir(hata, model_adi=temiz_model)
            olay_logla(
                logger,
                logging.ERROR,
                "llm_model_olusturma_hatasi",
                "Gemini modeli oluşturulurken hata oluştu.",
                exc_info=True,
                model=temiz_model,
                hata_kodu=sinifli.kod,
                hata_turu=type(hata).__name__,
                detay=sinifli.detay,
            )
            raise sinifli from hata

        sure_ms = int((time.monotonic() - bas) * 1000)
        olay_logla(
            logger,
            logging.INFO,
            "llm_model_hazir",
            "Gemini modeli başarıyla oluşturuldu.",
            model=temiz_model,
            sure_ms=sure_ms,
        )
        return model

    def hizli_model_getir(self) -> Any:
        """Yönlendirici, uzman ajanlar ve hafif doğrulayıcı için hızlı Gemini modelini döndürür."""
        with self._kilit:
            if self._hizli_model is None:
                self._hizli_model = self._model_olustur(
                    model_adi=self._ayarlar.gemini_hizli_model,
                    sicaklik=0,
                )
            return self._hizli_model

    def guclu_model_getir(self) -> Any:
        """Derin analiz sentezleyicisi için güçlü Gemini modelini döndürür."""
        with self._kilit:
            if self._guclu_model is None:
                self._guclu_model = self._model_olustur(
                    model_adi=self._ayarlar.gemini_guclu_model,
                    sicaklik=0.2,
                )
            return self._guclu_model
