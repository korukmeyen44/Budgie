from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Komut hangi dizinden çalıştırılırsa çalıştırılsın sunucu/ kökünü sabit olarak bulur.
SUNUCU_DIZINI = Path(__file__).resolve().parents[1]


class Ayarlar(BaseSettings):
    # Ortam değişkenlerini sunucu/.env dosyasından UTF-8 olarak okur;
    # tanımsız ekstra anahtarları hata vermeden yok sayar.
    model_config = SettingsConfigDict(
        env_file=SUNUCU_DIZINI / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # .env içinde VERITABANI_URL verilmezse sunucu/budgie.db disk dosyasını kullanır;
    # veriler RAM yerine bu dosyada tutulduğu için program kapanıp açılsa da kalıcıdır.
    veritabani_url: str = f"sqlite:///{(SUNUCU_DIZINI / 'budgie.db').as_posix()}"
    secret_key: str = Field(min_length=32)
    jwt_algoritma: str = "HS256"
    erisim_belirteci_dakika: int = Field(default=60, ge=1)
    giris_hiz_siniri: int = Field(default=10, ge=1)
    giris_hiz_pencere_saniye: int = Field(default=60, ge=1)
    cors_kokenleri: str = (
        "http://localhost:5173,http://127.0.0.1:5173,"
        "http://localhost:4173,http://127.0.0.1:4173"
    )
    llm_saglayici: str = "gemini"
    gemini_api_key: str = ""
    gemini_hizli_model: str = "gemini-2.5-flash"
    gemini_guclu_model: str = "gemini-2.5-pro"
    asistan_checkpoint_db_yolu: str = str(SUNUCU_DIZINI / "budgie_asistan_checkpoint.db")
    asistan_hiz_siniri: int = Field(default=15, ge=1)
    asistan_hiz_pencere_saniye: int = Field(default=60, ge=1)
    asistan_zaman_asimi_saniye: int = Field(default=60, ge=5)
    asistan_log_seviyesi: str = "INFO"
    mcp_etkin: bool = True
    mcp_hiz_siniri: int = Field(default=60, ge=1)
    mcp_hiz_pencere_saniye: int = Field(default=60, ge=1)
    mcp_kimlik_hiz_siniri: int = Field(default=20, ge=1)
    mcp_izinli_hostlar: str = (
        "localhost,localhost:*,127.0.0.1,127.0.0.1:*,sunucu,sunucu:*"
    )

    @field_validator("asistan_log_seviyesi")
    @classmethod
    def log_seviyesi_dogrula(cls, deger: str) -> str:
        temiz = deger.strip().upper()
        gecerli = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")
        if temiz not in gecerli:
            raise ValueError(
                f"Geçersiz ASISTAN_LOG_SEVIYESI: '{deger}'. "
                f"İzin verilenler: {', '.join(gecerli)}."
            )
        return temiz

    @staticmethod
    def _virgullu_liste_ayir(deger: str) -> list[str]:
        return [parca.strip() for parca in deger.split(",") if parca.strip()]

    @property
    def cors_koken_listesi(self) -> list[str]:
        """Virgülle ayrılmış CORS kökenlerini temizlenmiş liste olarak döndürür."""
        return self._virgullu_liste_ayir(self.cors_kokenleri)

    @property
    def mcp_izinli_host_listesi(self) -> list[str]:
        """Virgülle ayrılmış izinli MCP Host başlıklarını temizlenmiş liste olarak döndürür."""
        return self._virgullu_liste_ayir(self.mcp_izinli_hostlar)


ayarlar = Ayarlar()
