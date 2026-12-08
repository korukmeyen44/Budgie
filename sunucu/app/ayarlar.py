from pathlib import Path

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


ayarlar = Ayarlar()
