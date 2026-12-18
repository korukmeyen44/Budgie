from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ayarlar import ayarlar
from app.guvenlik import giris_hiz_sinirlayici, sifre_ozetle
from app.modeller import (
    Butce,
    Hesap,
    IceAktarma,
    Islem,
    Kategori,
    Kullanici,
    TekrarlayanIslem,
)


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


def test_guvenlik_basliklari_tum_yanitlarda_e1(api_istemcisi: TestClient) -> None:
    """E1: Tüm yanıtlarda temel güvenlik başlıkları ve /auth/* için no-store bulunur."""
    saglik = api_istemcisi.get("/saglik")
    assert saglik.status_code == 200
    assert saglik.headers["x-content-type-options"] == "nosniff"
    assert saglik.headers["x-frame-options"] == "DENY"
    assert saglik.headers["referrer-policy"] == "no-referrer"
    assert saglik.headers["permissions-policy"] == "camera=(), microphone=(), geolocation=()"
    assert saglik.headers["cross-origin-opener-policy"] == "same-origin"
    assert saglik.headers["content-security-policy"] == "default-src 'none'; frame-ancestors 'none'"

    yetkisiz = api_istemcisi.get("/auth/ben")
    assert yetkisiz.status_code == 401
    assert yetkisiz.headers["x-content-type-options"] == "nosniff"
    assert yetkisiz.headers["cache-control"] == "no-store"

    hatali_giris = api_istemcisi.post(
        "/auth/token",
        data={"username": "olmayan", "password": "yanlis"},
    )
    assert hatali_giris.status_code == 401
    assert hatali_giris.headers["cache-control"] == "no-store"

    docs = api_istemcisi.get("/docs")
    assert docs.status_code == 200
    assert docs.headers["x-content-type-options"] == "nosniff"
    assert docs.headers.get("content-security-policy") != "default-src 'none'; frame-ancestors 'none'"


def test_giris_hiz_sinirlamasi_429_e1(
    api_istemcisi: TestClient,
    monkeypatch,
) -> None:
    """E1: Giriş uç noktası sınır aşımında 429 ve Retry-After döndürür; sıfırlama ve bağımsız anahtarlar çalışır."""
    api_istemcisi.post(
        "/auth/kayit",
        json={"kullaniciAdi": "hiz_test", "sifre": "DogruSifre1"},
    )
    monkeypatch.setattr(ayarlar, "giris_hiz_siniri", 3)
    monkeypatch.setattr(ayarlar, "giris_hiz_pencere_saniye", 60)

    for _ in range(3):
        yanit = api_istemcisi.post(
            "/auth/token",
            data={"username": "hiz_test", "password": "YanlisSifre1"},
        )
        assert yanit.status_code == 401

    engelli = api_istemcisi.post(
        "/auth/token",
        data={"username": "hiz_test", "password": "DogruSifre1"},
    )
    assert engelli.status_code == 429
    assert int(engelli.headers["retry-after"]) >= 1

    # Bağımsız anahtarın sınırdan etkilenmediğini doğrula.
    izinli, _ = giris_hiz_sinirlayici.kontrol_et("10.0.0.2", 3, 60)
    assert izinli is True

    giris_hiz_sinirlayici.sifirla()
    basarili = api_istemcisi.post(
        "/auth/token",
        data={"username": "hiz_test", "password": "DogruSifre1"},
    )
    assert basarili.status_code == 200


def test_hesap_silinince_tum_veri_silinir_e1(
    api_istemcisi: TestClient,
    api_oturumu: Session,
) -> None:
    """E1: DELETE /auth/ben kullanıcının tüm tablolarındaki verilerini siler; diğer kullanıcı ve varsayılanlar kalır."""
    assert api_istemcisi.delete("/auth/ben").status_code == 401

    kullanici_a_id, baslik_a = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "silinecek_a")
    kullanici_b_id, baslik_b = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "korunan_b")

    varsayilan_kat = Kategori(kullanici_id=None, ad="Market", tur="gider")
    api_oturumu.add(varsayilan_kat)
    api_oturumu.commit()

    ozel_kat_a = api_istemcisi.post(
        "/kategoriler",
        json={"ad": "A Özel", "tur": "gider"},
        headers=baslik_a,
    ).json()
    hesap_a = api_istemcisi.post(
        "/hesaplar",
        json={"ad": "A Bankası", "tur": "banka", "acilisKurus": 50_000},
        headers=baslik_a,
    ).json()
    hesap_b = api_istemcisi.post(
        "/hesaplar",
        json={"ad": "B Bankası", "tur": "banka", "acilisKurus": 80_000},
        headers=baslik_b,
    ).json()

    # Hem varsayılan hem özel kategoriyle elle işlem, banka dökümü aktarımı, bütçe ve tekrarlayan kural
    assert (
        api_istemcisi.post(
            "/islemler",
            json={
                "hesapId": hesap_a["id"],
                "kategoriId": varsayilan_kat.id,
                "tutarKurus": 10_000,
                "tarih": "2026-11-05",
                "aciklama": "Varsayılan harcama",
            },
            headers=baslik_a,
        ).status_code
        == 201
    )
    assert (
        api_istemcisi.post(
            "/islemler",
            json={
                "hesapId": hesap_a["id"],
                "kategoriId": ozel_kat_a["id"],
                "tutarKurus": 5_000,
                "tarih": "2026-11-06",
                "aciklama": "Özel harcama",
            },
            headers=baslik_a,
        ).status_code
        == 201
    )
    csv_icerik = "Tarih;Tutar;Açıklama\n07.11.2026;-25,00;Döküm harcaması\n".encode("utf-8")
    assert (
        api_istemcisi.post(
            f"/hesaplar/{hesap_a['id']}/dokumler",
            files={"dosya": ("a.csv", csv_icerik, "text/csv")},
            data={"giderKategoriId": str(varsayilan_kat.id)},
            headers=baslik_a,
        ).status_code
        == 201
    )
    assert (
        api_istemcisi.post(
            "/butceler",
            json={"kategoriId": ozel_kat_a["id"], "ay": "2026-11", "sinirKurus": 100_000},
            headers=baslik_a,
        ).status_code
        == 201
    )
    assert (
        api_istemcisi.post(
            "/tekrarlayan-islemler",
            json={
                "hesapId": hesap_a["id"],
                "kategoriId": ozel_kat_a["id"],
                "tutarKurus": 15_000,
                "gun": 1,
                "baslangicAyi": "2026-11",
                "aciklama": "Abonelik",
            },
            headers=baslik_a,
        ).status_code
        == 201
    )

    # B kullanıcısının verisi silinmeden önce hazırlanır.
    assert (
        api_istemcisi.post(
            "/islemler",
            json={
                "hesapId": hesap_b["id"],
                "kategoriId": varsayilan_kat.id,
                "tutarKurus": 20_000,
                "tarih": "2026-11-05",
                "aciklama": "B işlemi",
            },
            headers=baslik_b,
        ).status_code
        == 201
    )

    silme = api_istemcisi.delete("/auth/ben", headers=baslik_a)
    assert silme.status_code == 204
    assert api_istemcisi.get("/auth/ben", headers=baslik_a).status_code == 401

    api_oturumu.expire_all()
    assert api_oturumu.scalar(select(func.count()).select_from(Kullanici).where(Kullanici.id == kullanici_a_id)) == 0
    for tablo in (Hesap, IceAktarma, Islem, Butce, TekrarlayanIslem, Kategori):
        assert (
            api_oturumu.scalar(
                select(func.count()).select_from(tablo).where(tablo.kullanici_id == kullanici_a_id)
            )
            == 0
        )

    # Varsayılan kategori ve B kullanıcısının verileri korunur.
    assert api_oturumu.get(Kategori, varsayilan_kat.id) is not None
    assert api_oturumu.scalar(select(func.count()).select_from(Kullanici).where(Kullanici.id == kullanici_b_id)) == 1
    assert len(api_istemcisi.get("/hesaplar", headers=baslik_b).json()) == 1
    assert api_istemcisi.get("/islemler", headers=baslik_b).json()["toplam"] == 1


def test_son_yonetici_hesabi_silinemez_409_e1(
    api_istemcisi: TestClient,
    api_oturumu: Session,
) -> None:
    """E1: Sistemdeki tek yönetici hesabı DELETE /auth/ben ile silinemez (409)."""
    yonetici = Kullanici(
        kullanici_adi="tek_yonetici",
        sifre_ozeti=sifre_ozetle("Yonetici123!"),
        rol="yonetici",
    )
    api_oturumu.add(yonetici)
    api_oturumu.commit()

    giris = api_istemcisi.post(
        "/auth/token",
        data={"username": "tek_yonetici", "password": "Yonetici123!"},
    )
    assert giris.status_code == 200
    baslik = {"Authorization": f"Bearer {giris.json()['access_token']}"}

    silme = api_istemcisi.delete("/auth/ben", headers=baslik)
    assert silme.status_code == 409
    assert silme.json()["detail"] == "Sistemdeki son yönetici hesabı silinemez."
