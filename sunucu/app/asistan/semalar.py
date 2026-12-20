"""Asistan REST API ve iç durumlar için CamelModel tabanlı Pydantic şemaları."""

from datetime import datetime
from typing import Any, Literal

from pydantic import Field, field_validator

from ..semalar import CamelModel

EylemTuru = Literal[
    "islem_olustur",
    "butce_olustur",
    "butce_guncelle",
    "tekrarlayan_olustur",
]

EylemDurumu = Literal[
    "yok",
    "onay_bekliyor",
    "onaylandi",
    "reddedildi",
    "hata",
]


class IzAdimi(CamelModel):
    """Çoklu ajan grafındaki tek bir düğüm çalışmasının özet iz kaydı."""

    dugum: str
    model: str | None = None
    araclar: list[str] = Field(default_factory=list)
    sure_ms: int = 0
    not_bilgisi: str | None = None


class IzOzeti(CamelModel):
    """Kullanıcıya gösterilen ve veritabanında saklanan analiz izi özeti."""

    rota: str
    sure_ms: int
    ajanlar: list[str] = Field(default_factory=list)
    araclar: list[str] = Field(default_factory=list)
    dogrulama_onayli: bool = True
    dogrulama_notu: str | None = None
    duzeltme_yapildi: bool = False
    token_toplam: int | None = None
    adimlar: list[IzAdimi] = Field(default_factory=list)


class EylemTaslagi(CamelModel):
    """Kullanıcı onayı bekleyen doğrulanmış yazma eylemi taslağı."""

    eylem_turu: EylemTuru
    ozet: str
    yuk: dict[str, Any]
    gosterim_alanlari: dict[str, str] = Field(default_factory=dict)


class EylemSonucu(CamelModel):
    """Onaylanan veya reddedilen yazma eyleminin yürütme sonucu."""

    basarili: bool
    eylem_turu: EylemTuru
    kayit_id: int | None = None
    mesaj: str
    hata_kodu: int | None = None


class OturumOlusturGirdisi(CamelModel):
    """Yeni asistan sohbet oturumu açma isteği."""

    baslik: str | None = Field(default=None, max_length=160)

    @field_validator("baslik")
    @classmethod
    def baslik_temizle(cls, deger: str | None) -> str | None:
        if deger is None:
            return None
        temiz = deger.strip()
        return temiz or None


class OturumOzetiCiktisi(CamelModel):
    """Asistan oturum listesi ve oluşturma yanıtı şeması."""

    id: str
    baslik: str
    olusturulma_zamani: datetime
    guncellenme_zamani: datetime
    bekleyen_onay_var_mi: bool = False
    son_mesaj_ozeti: str | None = None


class MesajCiktisi(CamelModel):
    """Tek bir asistan veya kullanıcı mesajının API çıktısı."""

    id: int
    rol: Literal["kullanici", "asistan"]
    icerik: str
    iz_ozeti: IzOzeti | None = None
    eylem_taslagi: EylemTaslagi | None = None
    eylem_durumu: EylemDurumu = "yok"
    olusturulma_zamani: datetime


class OturumDetayCiktisi(CamelModel):
    """Oturum üst bilgisi ve kronolojik mesaj geçmişi."""

    id: str
    baslik: str
    olusturulma_zamani: datetime
    guncellenme_zamani: datetime
    mesajlar: list[MesajCiktisi] = Field(default_factory=list)


class MesajGonderGirdisi(CamelModel):
    """Kullanıcıdan asistana yeni mesaj gönderme isteği."""

    mesaj: str = Field(min_length=1, max_length=2000)

    @field_validator("mesaj")
    @classmethod
    def mesaj_bos_olamaz(cls, deger: str) -> str:
        temiz = deger.strip()
        if not temiz:
            raise ValueError("Mesaj boş olamaz.")
        return temiz


class EylemKararGirdisi(CamelModel):
    """Bekleyen HITL yazma taslağı için kullanıcı kararı."""

    karar: Literal["onayla", "reddet"]


class EylemKararYaniti(CamelModel):
    """Onay/red kararı sonrası güncellenen taslak, sonuç mesajı ve yürütme çıktısı."""

    guncellenen_taslak_mesaji: MesajCiktisi
    sonuc_mesaji: MesajCiktisi
    eylem_sonucu: EylemSonucu
