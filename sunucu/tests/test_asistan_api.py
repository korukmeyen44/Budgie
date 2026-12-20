"""FastAPI /asistan uç noktaları, buffered SSE akışı, HITL kilidi ve hesap silme testleri."""

from datetime import date
import json
import threading
from typing import Any

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, BaseMessage, ToolMessage
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.asistan.depolama import CheckpointYoneticisi
from app.asistan.graf import AsistanGrafi, RotaKarari
from app.asistan.semalar import IzOzeti
from app.asistan.yonlendirici import asistan_grafi_getir
from app.ayarlar import ayarlar
from app.main import app
from app.modeller import AsistanMesaji, AsistanOturumu, Islem, Kategori


class EsnekSahteModel:
    """Senaryoya göre rota, araç çağrısı veya metin döndüren deterministik sahte model."""

    def __init__(
        self,
        model_adi: str,
        yanit_fabrikasi,
        *,
        bagli_araclar: list[Any] | None = None,
        yapisal_sema: Any = None,
    ) -> None:
        self.model_name = model_adi
        self._yanit_fabrikasi = yanit_fabrikasi
        self._bagli_araclar = list(bagli_araclar or [])
        self._yapisal_sema = yapisal_sema

    def bind_tools(self, tools: list[Any], **_kwargs: Any) -> "EsnekSahteModel":
        return EsnekSahteModel(
            self.model_name,
            self._yanit_fabrikasi,
            bagli_araclar=tools,
            yapisal_sema=self._yapisal_sema,
        )

    def with_structured_output(self, schema: Any, **_kwargs: Any) -> "EsnekSahteModel":
        return EsnekSahteModel(
            self.model_name,
            self._yanit_fabrikasi,
            bagli_araclar=self._bagli_araclar,
            yapisal_sema=schema,
        )

    def invoke(self, messages: list[BaseMessage], **_kwargs: Any) -> Any:
        return self._yanit_fabrikasi(
            messages=messages,
            araclar=self._bagli_araclar,
            yapisal_sema=self._yapisal_sema,
        )


class EsnekModelSaglayici:
    """Test grafına özelleştirilmiş hızlı ve güçlü sahte modeller enjekte eder."""

    def __init__(self, yanit_fabrikasi) -> None:
        self._hizli = EsnekSahteModel("sahte-hizli", yanit_fabrikasi)
        self._guclu = EsnekSahteModel("sahte-guclu", yanit_fabrikasi)

    def hizli_model_getir(self) -> EsnekSahteModel:
        return self._hizli

    def guclu_model_getir(self) -> EsnekSahteModel:
        return self._guclu


def _kullanici_olustur_ve_giris(
    istemci: TestClient,
    kullanici_adi: str,
    sifre: str = "Sifre1234!",
) -> tuple[int, dict[str, str]]:
    kayit = istemci.post(
        "/auth/kayit",
        json={"kullaniciAdi": kullanici_adi, "sifre": sifre},
    )
    assert kayit.status_code == 201
    kullanici_id = kayit.json()["id"]

    giris = istemci.post(
        "/auth/token",
        data={"username": kullanici_adi, "password": sifre},
    )
    assert giris.status_code == 200
    token = giris.json()["access_token"]
    return kullanici_id, {"Authorization": f"Bearer {token}"}


def _sse_olaylarini_ayristir(ham_metin: str) -> list[tuple[str, dict[str, Any]]]:
    """text/event-stream gövdesini (olay_turu, veri_dict) listesine dönüştürür."""
    olaylar: list[tuple[str, dict[str, Any]]] = []
    for blok in ham_metin.strip().split("\n\n"):
        if not blok.strip():
            continue
        olay_turu = ""
        veri_satirlari: list[str] = []
        for satir in blok.splitlines():
            if satir.startswith("event:"):
                olay_turu = satir.split(":", 1)[1].strip()
            elif satir.startswith("data:"):
                veri_satirlari.append(satir.split(":", 1)[1].strip())
        if olay_turu and veri_satirlari:
            olaylar.append((olay_turu, json.loads("\n".join(veri_satirlari))))
    return olaylar


def _graf_override_ayarla(
    izole_checkpoint: CheckpointYoneticisi,
    yanit_fabrikasi,
) -> None:
    def _sagla() -> AsistanGrafi:
        return AsistanGrafi(
            checkpointer=izole_checkpoint,
            model_saglayici=EsnekModelSaglayici(yanit_fabrikasi),
            zaman_asimi_saniye=ayarlar.asistan_zaman_asimi_saniye,
        )

    app.dependency_overrides[asistan_grafi_getir] = _sagla


def _hesap_ve_gider_kategorisi_olustur(
    istemci: TestClient,
    api_oturumu: Session,
    baslik: dict[str, str],
    acilis_kurus: int = 125_050,
) -> tuple[int, int]:
    kategori = Kategori(kullanici_id=None, ad="Market", tur="gider")
    api_oturumu.add(kategori)
    api_oturumu.commit()
    api_oturumu.refresh(kategori)

    hesap = istemci.post(
        "/hesaplar",
        json={"ad": "Ana Banka", "tur": "banka", "acilisKurus": acilis_kurus},
        headers=baslik,
    )
    assert hesap.status_code == 201
    return hesap.json()["id"], kategori.id


def _islem_taslak_yanit_fabrikasi(hesap_id: int, kategori_id: int):
    def fabrika(*, messages: list[BaseMessage], araclar: list[Any], yapisal_sema: Any):
        if yapisal_sema is not None and yapisal_sema.__name__ == "RotaKarari":
            return RotaKarari(rota="eylem", gerekce="yeni islem ekleme")
        if any(isinstance(m, ToolMessage) for m in messages):
            return AIMessage(content="İşlem taslağı hazırlandı. Onayınızı bekliyorum.")
        return AIMessage(
            content="",
            tool_calls=[
                {
                    "id": "cagri-taslak-1",
                    "name": "islem_ekleme_taslagi_hazirla",
                    "args": {
                        "hesap_id": hesap_id,
                        "kategori_id": kategori_id,
                        "tutar_kurus": 25_000,
                        "tarih": date.today().isoformat(),
                        "aciklama": "Haftalık market alışverişi",
                    },
                }
            ],
        )

    return fabrika


@pytest.fixture(autouse=True)
def _varsayilan_sahte_api_anahtari(monkeypatch: pytest.MonkeyPatch) -> None:
    """SSE testlerinin CI'da gerçek GEMINI_API_KEY olmadan çalışmasını sağlar."""
    monkeypatch.setattr(ayarlar, "gemini_api_key", "sahte-test-gemini-anahtari")


def test_asistan_kimliksiz_401(api_istemcisi: TestClient) -> None:
    """Tüm /asistan uç noktaları JWT olmadan 401 döndürür."""
    assert api_istemcisi.get("/asistan/oturumlar").status_code == 401
    assert api_istemcisi.post("/asistan/oturumlar", json={}).status_code == 401
    assert api_istemcisi.get("/asistan/oturumlar/ornek-id").status_code == 401
    assert api_istemcisi.delete("/asistan/oturumlar/ornek-id").status_code == 401
    assert (
        api_istemcisi.post(
            "/asistan/oturumlar/ornek-id/mesajlar",
            json={"mesaj": "Merhaba"},
        ).status_code
        == 401
    )
    assert (
        api_istemcisi.post(
            "/asistan/oturumlar/ornek-id/eylem-karari",
            json={"karar": "onayla"},
        ).status_code
        == 401
    )


def test_oturum_crud_ve_baska_kullanici_404(
    api_istemcisi: TestClient,
    api_oturumu: Session,
    izole_checkpoint: CheckpointYoneticisi,
) -> None:
    """Oturum CRUD akışı çalışır; başka kullanıcı 404 alır; silme DB ve checkpoint'i temizler."""
    _, baslik_a = _kullanici_olustur_ve_giris(api_istemcisi, "asistan_a")
    _, baslik_b = _kullanici_olustur_ve_giris(api_istemcisi, "asistan_b")

    olustur = api_istemcisi.post("/asistan/oturumlar", json={}, headers=baslik_a)
    assert olustur.status_code == 201
    oturum_a = olustur.json()
    oturum_id = oturum_a["id"]
    assert oturum_a["baslik"] == "Yeni Sohbet"
    assert oturum_a["bekleyenOnayVarMi"] is False
    assert oturum_a["sonMesajOzeti"] is None
    assert "olusturulmaZamani" in oturum_a
    assert "guncellenmeZamani" in oturum_a

    ozel = api_istemcisi.post(
        "/asistan/oturumlar",
        json={"baslik": "Mart Planı"},
        headers=baslik_a,
    )
    assert ozel.status_code == 201
    assert ozel.json()["baslik"] == "Mart Planı"

    # Mesaj göndererek checkpoint oluştur
    with api_istemcisi.stream(
        "POST",
        f"/asistan/oturumlar/{oturum_id}/mesajlar",
        json={"mesaj": "Merhaba asistan"},
        headers=baslik_a,
    ) as yanit:
        assert yanit.status_code == 200
        _ = yanit.read()

    assert (
        izole_checkpoint.saver.get_tuple({"configurable": {"thread_id": oturum_id}})
        is not None
    )

    liste = api_istemcisi.get("/asistan/oturumlar", headers=baslik_a)
    assert liste.status_code == 200
    assert len(liste.json()) == 2
    assert {o["id"] for o in liste.json()} == {oturum_id, ozel.json()["id"]}

    detay = api_istemcisi.get(f"/asistan/oturumlar/{oturum_id}", headers=baslik_a)
    assert detay.status_code == 200
    assert detay.json()["id"] == oturum_id
    assert len(detay.json()["mesajlar"]) == 2

    # Başka kullanıcı tüm oturum işlemlerinde 404 alır
    assert api_istemcisi.get(f"/asistan/oturumlar/{oturum_id}", headers=baslik_b).status_code == 404
    assert (
        api_istemcisi.delete(f"/asistan/oturumlar/{oturum_id}", headers=baslik_b).status_code == 404
    )
    assert (
        api_istemcisi.post(
            f"/asistan/oturumlar/{oturum_id}/mesajlar",
            json={"mesaj": "Yetkisiz erişim"},
            headers=baslik_b,
        ).status_code
        == 404
    )
    assert (
        api_istemcisi.post(
            f"/asistan/oturumlar/{oturum_id}/eylem-karari",
            json={"karar": "onayla"},
            headers=baslik_b,
        ).status_code
        == 404
    )

    # Kendi oturumunu silme -> 204 + DB ve checkpoint temiz
    silme = api_istemcisi.delete(f"/asistan/oturumlar/{oturum_id}", headers=baslik_a)
    assert silme.status_code == 204
    assert api_istemcisi.get(f"/asistan/oturumlar/{oturum_id}", headers=baslik_a).status_code == 404

    api_oturumu.expire_all()
    assert api_oturumu.get(AsistanOturumu, oturum_id) is None
    assert (
        api_oturumu.scalar(
            select(func.count())
            .select_from(AsistanMesaji)
            .where(AsistanMesaji.oturum_id == oturum_id)
        )
        == 0
    )
    assert (
        izole_checkpoint.saver.get_tuple({"configurable": {"thread_id": oturum_id}}) is None
    )


def test_ilk_mesajda_oturum_basligi_kisaltilarak_atanir(api_istemcisi: TestClient) -> None:
    """İlk kullanıcı mesajında varsayılan oturum başlığı en fazla 60 karakter olacak şekilde atanır."""
    _, baslik = _kullanici_olustur_ve_giris(api_istemcisi, "baslik_test")
    oturum_id = api_istemcisi.post("/asistan/oturumlar", json={}, headers=baslik).json()["id"]

    uzun_mesaj = (
        "Son uc ayin market ve ulasim harcamalarini ayrintili sekilde karsilastirabilir misin"
    )
    assert len(uzun_mesaj) >= 80

    with api_istemcisi.stream(
        "POST",
        f"/asistan/oturumlar/{oturum_id}/mesajlar",
        json={"mesaj": uzun_mesaj},
        headers=baslik,
    ) as yanit:
        assert yanit.status_code == 200
        _ = yanit.read()

    detay = api_istemcisi.get(f"/asistan/oturumlar/{oturum_id}", headers=baslik).json()
    assert detay["baslik"] != "Yeni Sohbet"
    assert 1 <= len(detay["baslik"]) <= 60
    ilk_baslik = detay["baslik"]

    # İkinci mesaj başlığı değiştirmemeli
    with api_istemcisi.stream(
        "POST",
        f"/asistan/oturumlar/{oturum_id}/mesajlar",
        json={"mesaj": "Ikinci bir kisa soru"},
        headers=baslik,
    ) as yanit2:
        assert yanit2.status_code == 200
        _ = yanit2.read()

    detay2 = api_istemcisi.get(f"/asistan/oturumlar/{oturum_id}", headers=baslik).json()
    assert detay2["baslik"] == ilk_baslik


def test_mesaj_dogrulama_422_ve_anahtar_yoksa_503(
    api_istemcisi: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Boş veya 2001 karakterlik mesaj 422, GEMINI_API_KEY boşken mesaj 503 ama listeleme 200 döner."""
    _, baslik = _kullanici_olustur_ve_giris(api_istemcisi, "dogrulama_test")
    oturum_id = api_istemcisi.post("/asistan/oturumlar", json={}, headers=baslik).json()["id"]

    monkeypatch.setattr(ayarlar, "gemini_api_key", "")

    for gecersiz in ("", "   ", "a" * 2001):
        yanit = api_istemcisi.post(
            f"/asistan/oturumlar/{oturum_id}/mesajlar",
            json={"mesaj": gecersiz},
            headers=baslik,
        )
        assert yanit.status_code == 422

    anahtarsiz = api_istemcisi.post(
        f"/asistan/oturumlar/{oturum_id}/mesajlar",
        json={"mesaj": "Bakiyem nedir?"},
        headers=baslik,
    )
    assert anahtarsiz.status_code == 503

    liste = api_istemcisi.get("/asistan/oturumlar", headers=baslik)
    assert liste.status_code == 200


def test_asistan_hiz_siniri_429(
    api_istemcisi: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Asistan hız sınırı aşıldığında 429 + Retry-After döner; diğer kullanıcı etkilenmez."""
    _, baslik_a = _kullanici_olustur_ve_giris(api_istemcisi, "hiz_a")
    _, baslik_b = _kullanici_olustur_ve_giris(api_istemcisi, "hiz_b")
    oturum_a = api_istemcisi.post("/asistan/oturumlar", json={}, headers=baslik_a).json()["id"]
    oturum_b = api_istemcisi.post("/asistan/oturumlar", json={}, headers=baslik_b).json()["id"]

    monkeypatch.setattr(ayarlar, "asistan_hiz_siniri", 2)
    monkeypatch.setattr(ayarlar, "asistan_hiz_pencere_saniye", 60)

    for sira in range(2):
        with api_istemcisi.stream(
            "POST",
            f"/asistan/oturumlar/{oturum_a}/mesajlar",
            json={"mesaj": f"Soru {sira + 1}"},
            headers=baslik_a,
        ) as yanit:
            assert yanit.status_code == 200
            _ = yanit.read()

    engelli = api_istemcisi.post(
        f"/asistan/oturumlar/{oturum_a}/mesajlar",
        json={"mesaj": "Soru 3"},
        headers=baslik_a,
    )
    assert engelli.status_code == 429
    assert int(engelli.headers["retry-after"]) >= 1

    # Farklı kullanıcı aynı sınırdan etkilenmemeli
    with api_istemcisi.stream(
        "POST",
        f"/asistan/oturumlar/{oturum_b}/mesajlar",
        json={"mesaj": "B kullanicisi sorusu"},
        headers=baslik_b,
    ) as yanit_b:
        assert yanit_b.status_code == 200
        _ = yanit_b.read()


def test_sse_olay_sirasi_durum_arac_metin_tamamlandi(
    api_istemcisi: TestClient,
    api_oturumu: Session,
    izole_checkpoint: CheckpointYoneticisi,
) -> None:
    """SSE yanıtı durum -> arac -> metin -> tamamlandi sırasıyla akar ve iz_ozeti_json saklanır."""
    _, baslik = _kullanici_olustur_ve_giris(api_istemcisi, "sse_test")
    _hesap_ve_gider_kategorisi_olustur(api_istemcisi, api_oturumu, baslik, acilis_kurus=125_050)

    def fabrika(*, messages: list[BaseMessage], araclar: list[Any], yapisal_sema: Any):
        if yapisal_sema is not None and yapisal_sema.__name__ == "RotaKarari":
            return RotaKarari(rota="hizli_sorgu", gerekce="bakiye sorgusu")
        if any(isinstance(m, ToolMessage) for m in messages):
            return AIMessage(content="Ana Banka hesabınızda 1.250,50 TL bulunuyor.")
        return AIMessage(
            content="",
            tool_calls=[
                {
                    "id": "cagri-bakiye-1",
                    "name": "hesap_bakiyelerini_getir",
                    "args": {},
                }
            ],
        )

    _graf_override_ayarla(izole_checkpoint, fabrika)
    oturum_id = api_istemcisi.post("/asistan/oturumlar", json={}, headers=baslik).json()["id"]

    with api_istemcisi.stream(
        "POST",
        f"/asistan/oturumlar/{oturum_id}/mesajlar",
        json={"mesaj": "Hesap bakiyem nedir?"},
        headers=baslik,
    ) as yanit:
        assert yanit.status_code == 200
        assert yanit.headers["content-type"].startswith("text/event-stream")
        assert yanit.headers["cache-control"] == "no-cache"
        assert yanit.headers["x-accel-buffering"] == "no"
        ham = yanit.read().decode("utf-8")

    olaylar = _sse_olaylarini_ayristir(ham)
    turler = [tur for tur, _ in olaylar]

    ilk_durum = turler.index("durum")
    ilk_arac = turler.index("arac")
    ilk_metin = turler.index("metin")
    tamamlandi_idx = turler.index("tamamlandi")
    assert ilk_durum < ilk_arac < ilk_metin < tamamlandi_idx
    assert tamamlandi_idx == len(turler) - 1

    arac_olaylari = [veri for tur, veri in olaylar if tur == "arac"]
    assert arac_olaylari[0]["durum"] == "basladi"
    assert arac_olaylari[1]["durum"] == "tamamlandi"
    assert arac_olaylari[1]["aracAdi"] == "hesap_bakiyelerini_getir"
    assert isinstance(arac_olaylari[1]["sureMs"], int)

    birlestirilmis_metin = "".join(veri["parca"] for tur, veri in olaylar if tur == "metin")
    assert "1.250,50 TL" in birlestirilmis_metin

    tamamlandi_verisi = olaylar[tamamlandi_idx][1]
    assert isinstance(tamamlandi_verisi["mesajId"], int)
    assert tamamlandi_verisi["eylemDurumu"] == "yok"
    assert tamamlandi_verisi["izOzeti"]["rota"] == "hizli_sorgu"
    assert "hesap_bakiyelerini_getir" in tamamlandi_verisi["izOzeti"]["araclar"]

    api_oturumu.expire_all()
    mesajlar = list(
        api_oturumu.scalars(
            select(AsistanMesaji)
            .where(AsistanMesaji.oturum_id == oturum_id)
            .order_by(AsistanMesaji.id.asc())
        ).all()
    )
    assert [m.rol for m in mesajlar] == ["kullanici", "asistan"]
    assert mesajlar[1].id == tamamlandi_verisi["mesajId"]
    assert mesajlar[1].iz_ozeti_json is not None
    iz = IzOzeti.model_validate(json.loads(mesajlar[1].iz_ozeti_json))
    assert iz.rota == "hizli_sorgu"
    assert "hesap_bakiyelerini_getir" in iz.araclar


def test_hitl_onay_akisi_ve_beklerken_409_kilidi(
    api_istemcisi: TestClient,
    api_oturumu: Session,
    izole_checkpoint: CheckpointYoneticisi,
) -> None:
    """HITL taslağı onay beklerken yeni mesaj 409 döner; onay kaydı oluşturur ve kilidi açar."""
    _, baslik = _kullanici_olustur_ve_giris(api_istemcisi, "hitl_onay")
    hesap_id, kat_id = _hesap_ve_gider_kategorisi_olustur(api_istemcisi, api_oturumu, baslik)

    _graf_override_ayarla(izole_checkpoint, _islem_taslak_yanit_fabrikasi(hesap_id, kat_id))

    bos_oturum_id = api_istemcisi.post("/asistan/oturumlar", json={}, headers=baslik).json()["id"]
    # Bekleyen eylem yokken eylem-karari -> 409
    assert (
        api_istemcisi.post(
            f"/asistan/oturumlar/{bos_oturum_id}/eylem-karari",
            json={"karar": "onayla"},
            headers=baslik,
        ).status_code
        == 409
    )

    oturum_id = api_istemcisi.post("/asistan/oturumlar", json={}, headers=baslik).json()["id"]
    with api_istemcisi.stream(
        "POST",
        f"/asistan/oturumlar/{oturum_id}/mesajlar",
        json={"mesaj": "Market için 250 TL gider ekle"},
        headers=baslik,
    ) as yanit:
        assert yanit.status_code == 200
        olaylar = _sse_olaylarini_ayristir(yanit.read().decode("utf-8"))

    olay_sozlugu = dict(olaylar)
    assert "eylem_onayi" in olay_sozlugu
    assert "tamamlandi" in olay_sozlugu
    onay_olayi = olay_sozlugu["eylem_onayi"]
    tamamlandi_olayi = olay_sozlugu["tamamlandi"]
    assert tamamlandi_olayi["eylemDurumu"] == "onay_bekliyor"
    assert onay_olayi["mesajId"] == tamamlandi_olayi["mesajId"]
    assert onay_olayi["eylemTaslagi"]["eylemTuru"] == "islem_olustur"

    # Oturum listesi bekleyen onay bayrağını gösterir
    liste = api_istemcisi.get("/asistan/oturumlar", headers=baslik).json()
    aktif_ozet = next(o for o in liste if o["id"] == oturum_id)
    assert aktif_ozet["bekleyenOnayVarMi"] is True

    # Henüz DB'ye işlem yazılmamış olmalı
    assert api_oturumu.scalar(select(func.count()).select_from(Islem)) == 0

    # Beklerken yeni mesaj -> 409
    kilitli = api_istemcisi.post(
        f"/asistan/oturumlar/{oturum_id}/mesajlar",
        json={"mesaj": "Başka bir soru"},
        headers=baslik,
    )
    assert kilitli.status_code == 409

    # Onayla -> 200, kayıt oluşur, taslak güncellenir ve yeni mesaj kilidi açılır
    karar = api_istemcisi.post(
        f"/asistan/oturumlar/{oturum_id}/eylem-karari",
        json={"karar": "onayla"},
        headers=baslik,
    )
    assert karar.status_code == 200
    govde = karar.json()
    assert govde["guncellenenTaslakMesaji"]["eylemDurumu"] == "onaylandi"
    assert govde["sonucMesaji"]["rol"] == "asistan"
    assert govde["eylemSonucu"]["basarili"] is True
    assert isinstance(govde["eylemSonucu"]["kayitId"], int)

    api_oturumu.expire_all()
    assert api_oturumu.scalar(select(func.count()).select_from(Islem)) == 1

    # Oturum yeni mesaja açık (hizli_sorgu yanıtı ile)
    def takip_fabrika(*, messages: list[BaseMessage], araclar: list[Any], yapisal_sema: Any):
        if yapisal_sema is not None and yapisal_sema.__name__ == "RotaKarari":
            return RotaKarari(rota="hizli_sorgu", gerekce="takip")
        return AIMessage(content="Devam edebiliyoruz.")

    _graf_override_ayarla(izole_checkpoint, takip_fabrika)
    with api_istemcisi.stream(
        "POST",
        f"/asistan/oturumlar/{oturum_id}/mesajlar",
        json={"mesaj": "Teşekkürler"},
        headers=baslik,
    ) as takip_yanit:
        assert takip_yanit.status_code == 200
        _ = takip_yanit.read()


def test_hitl_reddet_akisi_veritabanina_yazmaz(
    api_istemcisi: TestClient,
    api_oturumu: Session,
    izole_checkpoint: CheckpointYoneticisi,
) -> None:
    """karar='reddet' taslağı reddedildi yapar, sonuç mesajı ekler ve DB'ye yazmaz."""
    _, baslik = _kullanici_olustur_ve_giris(api_istemcisi, "hitl_reddet")
    hesap_id, kat_id = _hesap_ve_gider_kategorisi_olustur(api_istemcisi, api_oturumu, baslik)
    _graf_override_ayarla(izole_checkpoint, _islem_taslak_yanit_fabrikasi(hesap_id, kat_id))

    oturum_id = api_istemcisi.post("/asistan/oturumlar", json={}, headers=baslik).json()["id"]
    with api_istemcisi.stream(
        "POST",
        f"/asistan/oturumlar/{oturum_id}/mesajlar",
        json={"mesaj": "İşlem taslağı oluştur"},
        headers=baslik,
    ) as yanit:
        assert yanit.status_code == 200
        _ = yanit.read()

    karar = api_istemcisi.post(
        f"/asistan/oturumlar/{oturum_id}/eylem-karari",
        json={"karar": "reddet"},
        headers=baslik,
    )
    assert karar.status_code == 200
    govde = karar.json()
    assert govde["guncellenenTaslakMesaji"]["eylemDurumu"] == "reddedildi"
    assert govde["sonucMesaji"]["rol"] == "asistan"
    assert govde["eylemSonucu"]["basarili"] is False
    assert api_oturumu.scalar(select(func.count()).select_from(Islem)) == 0


def test_eylem_karari_alan_hatasinda_200_ve_oturum_kilidi_acilir(
    api_istemcisi: TestClient,
    api_oturumu: Session,
    izole_checkpoint: CheckpointYoneticisi,
) -> None:
    """Taslak sonrası hesap silinirse karar='onayla' HTTP 200 + 'hata' döner ve kilidi açar."""
    _, baslik = _kullanici_olustur_ve_giris(api_istemcisi, "hitl_hata")
    hesap_id, kat_id = _hesap_ve_gider_kategorisi_olustur(api_istemcisi, api_oturumu, baslik)
    _graf_override_ayarla(izole_checkpoint, _islem_taslak_yanit_fabrikasi(hesap_id, kat_id))

    oturum_id = api_istemcisi.post("/asistan/oturumlar", json={}, headers=baslik).json()["id"]
    with api_istemcisi.stream(
        "POST",
        f"/asistan/oturumlar/{oturum_id}/mesajlar",
        json={"mesaj": "Market gideri ekle"},
        headers=baslik,
    ) as yanit:
        assert yanit.status_code == 200
        _ = yanit.read()

    # Onay öncesinde hedef hesabı silerek alan hatası oluştur
    hesap_silme = api_istemcisi.delete(f"/hesaplar/{hesap_id}", headers=baslik)
    assert hesap_silme.status_code == 204

    karar = api_istemcisi.post(
        f"/asistan/oturumlar/{oturum_id}/eylem-karari",
        json={"karar": "onayla"},
        headers=baslik,
    )
    assert karar.status_code == 200
    govde = karar.json()
    assert govde["guncellenenTaslakMesaji"]["eylemDurumu"] == "hata"
    assert govde["eylemSonucu"]["basarili"] is False
    assert govde["sonucMesaji"]["rol"] == "asistan"

    # Kilit açıldığı için yeni mesaj 409 değil 200 SSE başlatır
    def takip_fabrika(*, messages: list[BaseMessage], araclar: list[Any], yapisal_sema: Any):
        if yapisal_sema is not None and yapisal_sema.__name__ == "RotaKarari":
            return RotaKarari(rota="hizli_sorgu", gerekce="yeni soru")
        return AIMessage(content="Yeni soru işlendi.")

    _graf_override_ayarla(izole_checkpoint, takip_fabrika)
    with api_istemcisi.stream(
        "POST",
        f"/asistan/oturumlar/{oturum_id}/mesajlar",
        json={"mesaj": "Şimdi devam edebilir miyiz?"},
        headers=baslik,
    ) as devam:
        assert devam.status_code == 200
        assert devam.headers["content-type"].startswith("text/event-stream")
        _ = devam.read()


def test_hesap_silme_asistan_verilerini_ve_checkpointleri_temizler(
    api_istemcisi: TestClient,
    api_oturumu: Session,
    izole_checkpoint: CheckpointYoneticisi,
) -> None:
    """DELETE /auth/ben kullanıcının asistan oturumlarını, mesajlarını ve checkpoint'lerini siler."""
    kullanici_a_id, baslik_a = _kullanici_olustur_ve_giris(api_istemcisi, "sil_asistan_a")
    kullanici_b_id, baslik_b = _kullanici_olustur_ve_giris(api_istemcisi, "sil_asistan_b")

    oturum_a_id = api_istemcisi.post("/asistan/oturumlar", json={}, headers=baslik_a).json()["id"]
    oturum_b_id = api_istemcisi.post("/asistan/oturumlar", json={}, headers=baslik_b).json()["id"]

    for oid, hdr in ((oturum_a_id, baslik_a), (oturum_b_id, baslik_b)):
        with api_istemcisi.stream(
            "POST",
            f"/asistan/oturumlar/{oid}/mesajlar",
            json={"mesaj": "Merhaba"},
            headers=hdr,
        ) as yanit:
            assert yanit.status_code == 200
            _ = yanit.read()

    silme = api_istemcisi.delete("/auth/ben", headers=baslik_a)
    assert silme.status_code == 204

    api_oturumu.expire_all()
    assert (
        api_oturumu.scalar(
            select(func.count())
            .select_from(AsistanOturumu)
            .where(AsistanOturumu.kullanici_id == kullanici_a_id)
        )
        == 0
    )
    assert (
        api_oturumu.scalar(
            select(func.count())
            .select_from(AsistanMesaji)
            .where(AsistanMesaji.kullanici_id == kullanici_a_id)
        )
        == 0
    )
    assert (
        izole_checkpoint.saver.get_tuple({"configurable": {"thread_id": oturum_a_id}}) is None
    )

    # Kullanıcı B korunur
    assert (
        api_oturumu.scalar(
            select(func.count())
            .select_from(AsistanOturumu)
            .where(AsistanOturumu.kullanici_id == kullanici_b_id)
        )
        == 1
    )
    assert (
        izole_checkpoint.saver.get_tuple({"configurable": {"thread_id": oturum_b_id}})
        is not None
    )


def test_hesap_silme_checkpoint_hatasinda_kullaniciyi_korur(
    api_istemcisi: TestClient,
    api_oturumu: Session,
    izole_checkpoint: CheckpointYoneticisi,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """threadleri_sil hata fırlatırsa DELETE /auth/ben 500 döner ve kullanıcı/DB korunur."""
    kullanici_id, baslik = _kullanici_olustur_ve_giris(api_istemcisi, "korunan_silme")
    oturum_id = api_istemcisi.post("/asistan/oturumlar", json={}, headers=baslik).json()["id"]

    with api_istemcisi.stream(
        "POST",
        f"/asistan/oturumlar/{oturum_id}/mesajlar",
        json={"mesaj": "Saklanması gereken mesaj"},
        headers=baslik,
    ) as yanit:
        assert yanit.status_code == 200
        _ = yanit.read()

    def _hata_firlat(_thread_ids: list[str]) -> None:
        raise RuntimeError("Checkpoint disk hatası")

    monkeypatch.setattr(izole_checkpoint, "threadleri_sil", _hata_firlat)

    silme = api_istemcisi.delete("/auth/ben", headers=baslik)
    assert silme.status_code == 500
    assert (
        silme.json()["detail"]
        == "Sohbet geçmişi temizlenemediği için hesap silme tamamlanamadı."
    )

    assert api_istemcisi.get("/auth/ben", headers=baslik).status_code == 200
    api_oturumu.expire_all()
    assert (
        api_oturumu.scalar(
            select(func.count())
            .select_from(AsistanOturumu)
            .where(AsistanOturumu.kullanici_id == kullanici_id)
        )
        == 1
    )
    assert (
        api_oturumu.scalar(
            select(func.count())
            .select_from(AsistanMesaji)
            .where(AsistanMesaji.kullanici_id == kullanici_id)
        )
        == 2
    )


def test_eylem_karari_eszamanli_tek_200_ve_tek_409_tek_kayit(
    api_istemcisi: TestClient,
    api_oturumu: Session,
    izole_checkpoint: CheckpointYoneticisi,
) -> None:
    """Paralel eylem-karari isteklerinde biri 200 diğeri 409 döner; tek Islem yazılır."""
    _, baslik = _kullanici_olustur_ve_giris(api_istemcisi, "yarisma_onay")
    hesap_id, kat_id = _hesap_ve_gider_kategorisi_olustur(api_istemcisi, api_oturumu, baslik)

    gercek_graf = AsistanGrafi(
        checkpointer=izole_checkpoint,
        model_saglayici=EsnekModelSaglayici(_islem_taslak_yanit_fabrikasi(hesap_id, kat_id)),
        zaman_asimi_saniye=ayarlar.asistan_zaman_asimi_saniye,
    )
    app.dependency_overrides[asistan_grafi_getir] = lambda: gercek_graf

    oturum_id = api_istemcisi.post("/asistan/oturumlar", json={}, headers=baslik).json()["id"]
    with api_istemcisi.stream(
        "POST",
        f"/asistan/oturumlar/{oturum_id}/mesajlar",
        json={"mesaj": "Market gideri ekle"},
        headers=baslik,
    ) as yanit:
        assert yanit.status_code == 200
        _ = yanit.read()

    girildi = threading.Event()
    devam = threading.Event()
    orijinal_karar_uygula = gercek_graf.karar_uygula
    ilk_sonuc: dict[str, Any] = {}

    def _bekleyen_karar_uygula(*args: Any, **kwargs: Any):
        girildi.set()
        assert devam.wait(timeout=5.0), "Test bariyeri zaman aşımına uğradı."
        return orijinal_karar_uygula(*args, **kwargs)

    gercek_graf.karar_uygula = _bekleyen_karar_uygula  # type: ignore[method-assign]

    def _ilk_istek() -> None:
        resp = api_istemcisi.post(
            f"/asistan/oturumlar/{oturum_id}/eylem-karari",
            json={"karar": "onayla"},
            headers=baslik,
        )
        ilk_sonuc["status"] = resp.status_code
        ilk_sonuc["json"] = resp.json()

    t1 = threading.Thread(target=_ilk_istek)
    t1.start()
    try:
        assert girildi.wait(timeout=5.0), "İlk istek karar_uygula içine girmedi."
        ikinci = api_istemcisi.post(
            f"/asistan/oturumlar/{oturum_id}/eylem-karari",
            json={"karar": "onayla"},
            headers=baslik,
        )
        silme_mesgul = api_istemcisi.delete(
            f"/asistan/oturumlar/{oturum_id}",
            headers=baslik,
        )
    finally:
        devam.set()
        t1.join(timeout=5.0)

    assert not t1.is_alive()
    assert sorted([ilk_sonuc["status"], ikinci.status_code]) == [200, 409]
    assert ilk_sonuc["json"]["guncellenenTaslakMesaji"]["eylemDurumu"] == "onaylandi"
    assert ilk_sonuc["json"]["eylemSonucu"]["basarili"] is True
    assert ikinci.status_code == 409
    assert silme_mesgul.status_code == 409

    api_oturumu.expire_all()
    assert api_oturumu.scalar(select(func.count()).select_from(Islem)) == 1


def test_mesaj_gonder_eszamanli_409_ve_akis_sonrasi_kilit_acilir(
    api_istemcisi: TestClient,
    izole_checkpoint: CheckpointYoneticisi,
) -> None:
    """Devam eden SSE akışı sırasında paralel mesaj/silme 409 döner; akış bitince kilit açılır."""
    _, baslik = _kullanici_olustur_ve_giris(api_istemcisi, "yarisma_mesaj")

    def _basit_fabrika(*, messages: list[BaseMessage], araclar: list[Any], yapisal_sema: Any):
        if yapisal_sema is not None and yapisal_sema.__name__ == "RotaKarari":
            return RotaKarari(rota="hizli_sorgu", gerekce="kilit testi")
        return AIMessage(content="Yanıt tamamlandı.")

    gercek_graf = AsistanGrafi(
        checkpointer=izole_checkpoint,
        model_saglayici=EsnekModelSaglayici(_basit_fabrika),
        zaman_asimi_saniye=ayarlar.asistan_zaman_asimi_saniye,
    )
    app.dependency_overrides[asistan_grafi_getir] = lambda: gercek_graf
    oturum_id = api_istemcisi.post("/asistan/oturumlar", json={}, headers=baslik).json()["id"]

    girildi = threading.Event()
    devam = threading.Event()
    orijinal_calistir = gercek_graf.calistir
    ilk_sonuc: dict[str, int] = {}

    def _bekleyen_calistir(*args: Any, **kwargs: Any):
        girildi.set()
        assert devam.wait(timeout=5.0), "SSE bariyeri zaman aşımına uğradı."
        yield from orijinal_calistir(*args, **kwargs)

    gercek_graf.calistir = _bekleyen_calistir  # type: ignore[method-assign]

    def _ilk_akis() -> None:
        with api_istemcisi.stream(
            "POST",
            f"/asistan/oturumlar/{oturum_id}/mesajlar",
            json={"mesaj": "İlk soru"},
            headers=baslik,
        ) as resp:
            ilk_sonuc["status"] = resp.status_code
            _ = resp.read()

    t1 = threading.Thread(target=_ilk_akis)
    t1.start()
    try:
        assert girildi.wait(timeout=5.0), "İlk istek calistir içine girmedi."
        ikinci = api_istemcisi.post(
            f"/asistan/oturumlar/{oturum_id}/mesajlar",
            json={"mesaj": "Paralel soru"},
            headers=baslik,
        )
        silme_mesgul = api_istemcisi.delete(
            f"/asistan/oturumlar/{oturum_id}",
            headers=baslik,
        )
    finally:
        devam.set()
        t1.join(timeout=5.0)

    assert not t1.is_alive()
    assert ilk_sonuc["status"] == 200
    assert ikinci.status_code == 409
    assert silme_mesgul.status_code == 409

    # Kilit serbest bırakıldıktan sonra yeni mesaj 200 döner.
    gercek_graf.calistir = orijinal_calistir  # type: ignore[method-assign]
    with api_istemcisi.stream(
        "POST",
        f"/asistan/oturumlar/{oturum_id}/mesajlar",
        json={"mesaj": "Takip sorusu"},
        headers=baslik,
    ) as takip:
        assert takip.status_code == 200
        _ = takip.read()


def test_hesap_silme_aktif_oturum_kilidi_varken_409_ve_kilit_sizdirmaz(
    api_istemcisi: TestClient,
    api_oturumu: Session,
    izole_checkpoint: CheckpointYoneticisi,
) -> None:
    """Aktif SSE akışı varken DELETE /auth/ben 409 döner; veri ve checkpoint korunur, diğer kilitler sızmaz."""
    kullanici_id, baslik = _kullanici_olustur_ve_giris(api_istemcisi, "silme_kilit_test")

    def _basit_fabrika(*, messages: list[BaseMessage], araclar: list[Any], yapisal_sema: Any):
        if yapisal_sema is not None and yapisal_sema.__name__ == "RotaKarari":
            return RotaKarari(rota="hizli_sorgu", gerekce="hesap silme kilit testi")
        return AIMessage(content="Yanıt tamamlandı.")

    gercek_graf = AsistanGrafi(
        checkpointer=izole_checkpoint,
        model_saglayici=EsnekModelSaglayici(_basit_fabrika),
        zaman_asimi_saniye=ayarlar.asistan_zaman_asimi_saniye,
    )
    app.dependency_overrides[asistan_grafi_getir] = lambda: gercek_graf

    oturum_a = api_istemcisi.post("/asistan/oturumlar", json={}, headers=baslik).json()["id"]
    oturum_b = api_istemcisi.post("/asistan/oturumlar", json={}, headers=baslik).json()["id"]
    diger_oturum, kilitli_oturum = sorted([oturum_a, oturum_b])

    with api_istemcisi.stream(
        "POST",
        f"/asistan/oturumlar/{kilitli_oturum}/mesajlar",
        json={"mesaj": "Önceki mesaj"},
        headers=baslik,
    ) as ilk_tur:
        assert ilk_tur.status_code == 200
        _ = ilk_tur.read()

    girildi = threading.Event()
    devam = threading.Event()
    orijinal_calistir = gercek_graf.calistir
    akis_sonuc: dict[str, int] = {}

    def _bekleyen_calistir(*args: Any, **kwargs: Any):
        girildi.set()
        assert devam.wait(timeout=5.0), "SSE bariyeri zaman aşımına uğradı."
        yield from orijinal_calistir(*args, **kwargs)

    gercek_graf.calistir = _bekleyen_calistir  # type: ignore[method-assign]

    def _sse_istegi() -> None:
        with api_istemcisi.stream(
            "POST",
            f"/asistan/oturumlar/{kilitli_oturum}/mesajlar",
            json={"mesaj": "Devam eden mesaj"},
            headers=baslik,
        ) as resp:
            akis_sonuc["status"] = resp.status_code
            _ = resp.read()

    t1 = threading.Thread(target=_sse_istegi)
    t1.start()
    try:
        assert girildi.wait(timeout=5.0), "SSE isteği calistir içine girmedi."
        silme_mesgul = api_istemcisi.delete("/auth/ben", headers=baslik)
        # İlk oturumun kilidi geri alınmış olmalı; silme girişimi onu sızdırmamalı.
        diger_oturum_silme = api_istemcisi.delete(
            f"/asistan/oturumlar/{diger_oturum}",
            headers=baslik,
        )
    finally:
        devam.set()
        t1.join(timeout=5.0)

    assert not t1.is_alive()
    assert akis_sonuc["status"] == 200
    assert silme_mesgul.status_code == 409
    assert diger_oturum_silme.status_code == 204
    assert api_istemcisi.get("/auth/ben", headers=baslik).status_code == 200

    api_oturumu.expire_all()
    assert api_oturumu.get(AsistanOturumu, kilitli_oturum) is not None
    assert (
        izole_checkpoint.saver.get_tuple({"configurable": {"thread_id": kilitli_oturum}})
        is not None
    )

    # Akış tamamlandıktan sonra hesap silme başarılı olmalı ve tüm veriyi temizlemeli.
    gercek_graf.calistir = orijinal_calistir  # type: ignore[method-assign]
    silme_basarili = api_istemcisi.delete("/auth/ben", headers=baslik)
    assert silme_basarili.status_code == 204
    api_oturumu.expire_all()
    assert (
        api_oturumu.scalar(
            select(func.count())
            .select_from(AsistanOturumu)
            .where(AsistanOturumu.kullanici_id == kullanici_id)
        )
        == 0
    )
    assert (
        izole_checkpoint.saver.get_tuple({"configurable": {"thread_id": kilitli_oturum}}) is None
    )
