"""LLM sağlayıcı soyutlaması ve Gemini model adaptörü."""

import threading
from typing import Any, Protocol

from ..ayarlar import Ayarlar


class AsistanYapilandirmaHatasi(Exception):
    """Asistan LLM sağlayıcısı yapılandırması eksik veya geçersiz olduğunda fırlatılır."""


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
            raise AsistanYapilandirmaHatasi(
                f"Desteklenmeyen LLM sağlayıcısı: '{self._ayarlar.llm_saglayici}'."
            )
        anahtar = self._ayarlar.gemini_api_key.strip()
        if not anahtar:
            raise AsistanYapilandirmaHatasi(
                "GEMINI_API_KEY tanımlı değil. Asistanı kullanmak için API anahtarı ayarlayın."
            )
        return anahtar

    def _model_olustur(self, model_adi: str, sicaklik: float) -> Any:
        anahtar = self._yapilandirma_dogrula()
        from langchain_google_genai import ChatGoogleGenerativeAI

        return ChatGoogleGenerativeAI(
            model=model_adi,
            google_api_key=anahtar,
            temperature=sicaklik,
            timeout=self._ayarlar.asistan_zaman_asimi_saniye,
            max_retries=1,
        )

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
