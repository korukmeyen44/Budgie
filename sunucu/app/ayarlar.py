from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


SUNUCU_DIZINI = Path(__file__).resolve().parents[1]


class Ayarlar(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=SUNUCU_DIZINI / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    veritabani_url: str = f"sqlite:///{(SUNUCU_DIZINI / 'budgie.db').as_posix()}"


ayarlar = Ayarlar()
