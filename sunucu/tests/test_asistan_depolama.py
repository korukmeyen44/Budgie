from datetime import datetime, timezone
import uuid

import pytest
from langgraph.checkpoint.base import empty_checkpoint
from pydantic import ValidationError
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.asistan.depolama import CheckpointYoneticisi
from app.asistan.semalar import (
    EylemKararGirdisi,
    EylemSonucu,
    EylemTaslagi,
    IzAdimi,
    IzOzeti,
    MesajCiktisi,
    MesajGonderGirdisi,
    OturumOlusturGirdisi,
)
from app.ayarlar import Ayarlar
from app.modeller import AsistanMesaji, AsistanOturumu, Kullanici


def test_ayarlar_gemini_anahtari_bosken_yuklenir(monkeypatch: pytest.MonkeyPatch) -> None:
    """GEMINI_API_KEY tanımlı değilken Ayarlar varsayılan değerlerle yüklenebilmelidir."""
    monkeypatch.setenv("SECRET_KEY", "a" * 32)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    yeni = Ayarlar(_env_file=None)

    assert yeni.llm_saglayici == "gemini"
    assert yeni.gemini_api_key == ""
    assert yeni.gemini_hizli_model == "gemini-2.5-flash"
    assert yeni.gemini_guclu_model == "gemini-2.5-pro"
    assert yeni.asistan_hiz_siniri == 15
    assert yeni.asistan_hiz_pencere_saniye == 60
    assert yeni.asistan_zaman_asimi_saniye == 60
    assert yeni.asistan_checkpoint_db_yolu.endswith("budgie_asistan_checkpoint.db")


def test_asistan_orm_kisitlari_ve_cascade_silme(izole_motor) -> None:
    """Asistan ORM CHECK kısıtlarını ve Kullanıcı silmede CASCADE davranışını sınar."""
    simdi = datetime.now(timezone.utc)
    oturum_id = str(uuid.uuid4())

    with Session(izole_motor) as db:
        kullanici = Kullanici(
            kullanici_adi="asistan_test_kullanici",
            sifre_ozeti="$2b$12$ornek.ozet.degeri",
            rol="kullanici",
        )
        db.add(kullanici)
        db.flush()
        kullanici_id = kullanici.id

        oturum = AsistanOturumu(
            id=oturum_id,
            kullanici_id=kullanici_id,
            baslik="İlk Sohbet",
            olusturulma_zamani=simdi,
            guncellenme_zamani=simdi,
        )
        db.add(oturum)
        db.commit()

        # Geçersiz rol ('sistem') CHECK kısıtıyla reddedilmeli
        db.add(
            AsistanMesaji(
                oturum_id=oturum_id,
                kullanici_id=kullanici_id,
                rol="sistem",
                icerik="Geçersiz rol denemesi",
                eylem_durumu="yok",
                olusturulma_zamani=simdi,
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()

        # Geçersiz eylem_durumu ('bilinmeyen') CHECK kısıtıyla reddedilmeli
        db.add(
            AsistanMesaji(
                oturum_id=oturum_id,
                kullanici_id=kullanici_id,
                rol="asistan",
                icerik="Geçersiz durum denemesi",
                eylem_durumu="bilinmeyen",
                olusturulma_zamani=simdi,
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()

        # Geçerli mesajlar kaydedilir
        db.add_all(
            [
                AsistanMesaji(
                    oturum_id=oturum_id,
                    kullanici_id=kullanici_id,
                    rol="kullanici",
                    icerik="Bu ay ne kadar harcadım?",
                    olusturulma_zamani=simdi,
                ),
                AsistanMesaji(
                    oturum_id=oturum_id,
                    kullanici_id=kullanici_id,
                    rol="asistan",
                    icerik="Toplam 1.250,00 TL harcadınız.",
                    eylem_durumu="yok",
                    olusturulma_zamani=simdi,
                ),
            ]
        )
        db.commit()

        # Kullanici silindiğinde AsistanOturumu ve AsistanMesaji CASCADE ile silinmelidir
        db.execute(delete(Kullanici).where(Kullanici.id == kullanici_id))
        db.commit()

        kalan_oturum = db.scalar(
            select(func.count()).select_from(AsistanOturumu).where(
                AsistanOturumu.kullanici_id == kullanici_id
            )
        )
        kalan_mesaj = db.scalar(
            select(func.count()).select_from(AsistanMesaji).where(
                AsistanMesaji.kullanici_id == kullanici_id
            )
        )
        assert kalan_oturum == 0
        assert kalan_mesaj == 0


def test_checkpoint_yoneticisi_thread_siler(tmp_path) -> None:
    """CheckpointYoneticisi tekli ve toplu thread silme işlemlerini doğrular."""
    db_yolu = tmp_path / "checkpoint.db"
    yonetici = CheckpointYoneticisi(db_yolu)
    try:
        for tid in ("t-1", "t-2"):
            yonetici.saver.put(
                {"configurable": {"thread_id": tid, "checkpoint_ns": ""}},
                empty_checkpoint(),
                {"source": "input", "step": 0, "parents": {}},
                {},
            )

        assert yonetici.saver.get_tuple({"configurable": {"thread_id": "t-1"}}) is not None
        assert yonetici.saver.get_tuple({"configurable": {"thread_id": "t-2"}}) is not None

        yonetici.thread_sil("t-1")
        assert yonetici.saver.get_tuple({"configurable": {"thread_id": "t-1"}}) is None
        assert yonetici.saver.get_tuple({"configurable": {"thread_id": "t-2"}}) is not None

        yonetici.threadleri_sil(["t-2"])
        assert yonetici.saver.get_tuple({"configurable": {"thread_id": "t-2"}}) is None
    finally:
        yonetici.kapat()


def test_asistan_semalari_camelcase_ve_dogrulama() -> None:
    """Asistan şemalarının camelCase serileştirme ve giriş doğrulamalarını sınar."""
    with pytest.raises(ValidationError):
        MesajGonderGirdisi(mesaj="   \n\t  ")

    girdi = MesajGonderGirdisi(mesaj="  Bu ay ne kadar harcadım?  ")
    assert girdi.mesaj == "Bu ay ne kadar harcadım?"

    oturum_girdi = OturumOlusturGirdisi(baslik="   ")
    assert oturum_girdi.baslik is None

    karar = EylemKararGirdisi(karar="onayla")
    assert karar.karar == "onayla"

    iz = IzOzeti(
        rota="hizli_sorgu",
        sure_ms=120,
        ajanlar=["yonlendirici", "hizli_analist"],
        araclar=["aylik_ozet_getir"],
        dogrulama_onayli=True,
        adimlar=[IzAdimi(dugum="hizli_analist", model="gemini-2.5-flash", sure_ms=95)],
    )
    taslak = EylemTaslagi(
        eylem_turu="butce_olustur",
        ozet="Market bütçesi (2026-12): 7.500,00 TL",
        yuk={"kategori_id": 1, "ay": "2026-12", "sinir_kurus": 750_000},
        gosterim_alanlari={"Kategori": "Market", "Tutar": "7.500,00 TL"},
    )
    mesaj = MesajCiktisi(
        id=1,
        rol="asistan",
        icerik="Taslak hazırlandı.",
        iz_ozeti=iz,
        eylem_taslagi=taslak,
        eylem_durumu="onay_bekliyor",
        olusturulma_zamani=datetime.now(timezone.utc),
    )
    json_veri = mesaj.model_dump(by_alias=True)
    assert "izOzeti" in json_veri
    assert json_veri["izOzeti"]["sureMs"] == 120
    assert json_veri["eylemTaslagi"]["eylemTuru"] == "butce_olustur"
    assert json_veri["eylemDurumu"] == "onay_bekliyor"

    sonuc = EylemSonucu(
        basarili=True,
        eylem_turu="butce_olustur",
        kayit_id=42,
        mesaj="Bütçe oluşturuldu.",
    )
    assert sonuc.model_dump(by_alias=True)["kayitId"] == 42

