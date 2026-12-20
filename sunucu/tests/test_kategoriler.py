from datetime import date

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modeller import Hesap, Islem, Kategori


def _kullanici_kaydet_ve_belirtec_al(
    istemci: TestClient,
    kullanici_adi: str,
    sifre: str = "Sifre1234",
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
    belirtec = giris.json()["access_token"]
    return kullanici_id, {"Authorization": f"Bearer {belirtec}"}


def test_kategoriler_listeleme_ve_tur_suzgeci(
    api_istemcisi: TestClient,
    api_oturumu: Session,
) -> None:
    """Z2 ve Z5: Kullanıcı varsayılan ve kendi özel kategorilerini görür; başkasının özelini görmez."""
    _, baslik_a = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "kat_a")
    _, baslik_b = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "kat_b")

    api_oturumu.add_all(
        [
            Kategori(kullanici_id=None, ad="Maaş", tur="gelir"),
            Kategori(kullanici_id=None, ad="Market", tur="gider"),
        ]
    )
    api_oturumu.commit()

    kat_a = api_istemcisi.post(
        "/kategoriler",
        json={"ad": "Freelance", "tur": "gelir"},
        headers=baslik_a,
    )
    assert kat_a.status_code == 201
    assert kat_a.json()["varsayilan"] is False

    kat_b = api_istemcisi.post(
        "/kategoriler",
        json={"ad": "B Özel", "tur": "gider"},
        headers=baslik_b,
    )
    assert kat_b.status_code == 201

    liste_a = api_istemcisi.get("/kategoriler", headers=baslik_a)
    assert liste_a.status_code == 200
    adlar_a = [k["ad"] for k in liste_a.json()]
    assert set(adlar_a) == {"Maaş", "Market", "Freelance"}
    assert "B Özel" not in adlar_a

    gelir_a = api_istemcisi.get("/kategoriler?tur=gelir", headers=baslik_a)
    assert gelir_a.status_code == 200
    assert [k["ad"] for k in gelir_a.json()] == ["Maaş", "Freelance"]

    gider_a = api_istemcisi.get("/kategoriler?tur=gider", headers=baslik_a)
    assert gider_a.status_code == 200
    assert [k["ad"] for k in gider_a.json()] == ["Market"]


def test_kategori_olusturma_gecersiz_422(
    api_istemcisi: TestClient,
    api_oturumu: Session,
) -> None:
    """Boş ad veya geçersiz tür ile kategori oluşturma 422 döndürür."""
    _, baslik = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "kat_gecersiz")

    for govde in (
        {"ad": "", "tur": "gider"},
        {"ad": "   ", "tur": "gelir"},
        {"ad": "Yatırım", "tur": "transfer"},
        {"tur": "gider"},
    ):
        yanit = api_istemcisi.post("/kategoriler", json=govde, headers=baslik)
        assert yanit.status_code == 422

    assert api_oturumu.scalar(select(func.count()).select_from(Kategori)) == 0


def test_kategori_silme_kurallari(
    api_istemcisi: TestClient,
    api_oturumu: Session,
) -> None:
    """Kendi boş kategorisi 204, yabancı 404, varsayılan 403, kullanılan 409 döner."""
    kullanici_a_id, baslik_a = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "sil_kat_a")
    _, baslik_b = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "sil_kat_b")

    varsayilan = Kategori(kullanici_id=None, ad="Market", tur="gider")
    api_oturumu.add(varsayilan)
    api_oturumu.commit()

    ozel_bos = api_istemcisi.post(
        "/kategoriler",
        json={"ad": "Hobi", "tur": "gider"},
        headers=baslik_a,
    ).json()
    ozel_kullanilan = api_istemcisi.post(
        "/kategoriler",
        json={"ad": "Kitap", "tur": "gider"},
        headers=baslik_a,
    ).json()
    ozel_b = api_istemcisi.post(
        "/kategoriler",
        json={"ad": "B Kategorisi", "tur": "gelir"},
        headers=baslik_b,
    ).json()

    hesap_a = Hesap(kullanici_id=kullanici_a_id, ad="Cüzdan", tur="nakit", acilis_kurus=10_000)
    api_oturumu.add(hesap_a)
    api_oturumu.flush()
    api_oturumu.add(
        Islem(
            kullanici_id=kullanici_a_id,
            hesap_id=hesap_a.id,
            kategori_id=ozel_kullanilan["id"],
            tutar_kurus=2_500,
            tarih=date(2026, 11, 5),
            aciklama="Roman",
        )
    )
    api_oturumu.commit()

    # Başkasının özel kategorisi -> 404
    assert api_istemcisi.delete(f"/kategoriler/{ozel_b['id']}", headers=baslik_a).status_code == 404

    # Varsayılan kategori -> 403
    assert api_istemcisi.delete(f"/kategoriler/{varsayilan.id}", headers=baslik_a).status_code == 403

    # İşlemde kullanılan kendi özel kategorisi -> 409
    assert (
        api_istemcisi.delete(f"/kategoriler/{ozel_kullanilan['id']}", headers=baslik_a).status_code
        == 409
    )

    # Kendi boş özel kategorisi -> 204
    assert api_istemcisi.delete(f"/kategoriler/{ozel_bos['id']}", headers=baslik_a).status_code == 204
    assert api_istemcisi.delete(f"/kategoriler/{ozel_bos['id']}", headers=baslik_a).status_code == 404


def test_kategori_uc_noktalari_kimliksiz_401(api_istemcisi: TestClient) -> None:
    """O2: Kimliksiz kategori istekleri 401 döndürür."""
    assert api_istemcisi.get("/kategoriler").status_code == 401
    assert (
        api_istemcisi.post(
            "/kategoriler",
            json={"ad": "Test", "tur": "gider"},
        ).status_code
        == 401
    )
    assert api_istemcisi.delete("/kategoriler/1").status_code == 401


def test_kategori_yinelenen_ad_ve_tur_cakismasi_409(
    api_istemcisi: TestClient,
    api_oturumu: Session,
) -> None:
    """Aynı türde ve büyük/küçük harf duyarsız adla varsayılan veya özel kategori tekrarı 409 döner."""
    _, baslik_a = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "kat_dup_a")
    _, baslik_b = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "kat_dup_b")

    api_oturumu.add(Kategori(kullanici_id=None, ad="Market", tur="gider"))
    api_oturumu.commit()

    # Varsayılan kategoriyle aynı ad ve tür -> 409
    assert (
        api_istemcisi.post(
            "/kategoriler",
            json={"ad": "market", "tur": "gider"},
            headers=baslik_a,
        ).status_code
        == 409
    )

    # Kendi özel kategorisini oluşturma -> 201
    assert (
        api_istemcisi.post(
            "/kategoriler",
            json={"ad": "Freelance", "tur": "gelir"},
            headers=baslik_a,
        ).status_code
        == 201
    )

    # Aynı özel kategori (farklı büyük/küçük harf) -> 409
    assert (
        api_istemcisi.post(
            "/kategoriler",
            json={"ad": "freelance", "tur": "gelir"},
            headers=baslik_a,
        ).status_code
        == 409
    )

    # Aynı ad, farklı tür -> 201
    assert (
        api_istemcisi.post(
            "/kategoriler",
            json={"ad": "Freelance", "tur": "gider"},
            headers=baslik_a,
        ).status_code
        == 201
    )

    # Başka kullanıcı aynı özel kategoriyi açabilir -> 201
    assert (
        api_istemcisi.post(
            "/kategoriler",
            json={"ad": "Freelance", "tur": "gelir"},
            headers=baslik_b,
        ).status_code
        == 201
    )
