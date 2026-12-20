from datetime import date

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modeller import Islem, Kategori, TekrarlayanIslem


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


def _hesap_ac(
    istemci: TestClient,
    baslik: dict[str, str],
    ad: str = "Maaş Hesabı",
    tur: str = "banka",
    acilis_kurus: int = 0,
) -> dict:
    yanit = istemci.post(
        "/hesaplar",
        json={"ad": ad, "tur": tur, "acilisKurus": acilis_kurus},
        headers=baslik,
    )
    assert yanit.status_code == 201
    return yanit.json()


def test_tekrarlayan_crud_ve_dogrulama_422_e5(
    api_istemcisi: TestClient,
    api_oturumu: Session,
) -> None:
    """E5: Tekrarlayan kural oluşturma, listeleme, güncelleme, silme ve 422 doğrulamaları."""
    _, baslik = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "e5_crud")
    kira = Kategori(kullanici_id=None, ad="Kira", tur="gider")
    api_oturumu.add(kira)
    api_oturumu.commit()

    hesap = _hesap_ac(api_istemcisi, baslik)

    gecersizler = [
        {
            "hesapId": hesap["id"],
            "kategoriId": kira.id,
            "tutarKurus": 0,
            "gun": 5,
            "baslangicAyi": "2026-01",
            "aciklama": "Sıfır tutar",
        },
        {
            "hesapId": hesap["id"],
            "kategoriId": kira.id,
            "tutarKurus": 100_000,
            "gun": 0,
            "baslangicAyi": "2026-01",
            "aciklama": "Gün 0",
        },
        {
            "hesapId": hesap["id"],
            "kategoriId": kira.id,
            "tutarKurus": 100_000,
            "gun": 32,
            "baslangicAyi": "2026-01",
            "aciklama": "Gün 32",
        },
        {
            "hesapId": hesap["id"],
            "kategoriId": kira.id,
            "tutarKurus": 100_000,
            "gun": 5,
            "baslangicAyi": "2026-13",
            "aciklama": "Geçersiz ay",
        },
        {
            "hesapId": hesap["id"],
            "kategoriId": kira.id,
            "tutarKurus": 100_000,
            "gun": 5,
            "baslangicAyi": "2026-05",
            "bitisAyi": "2026-04",
            "aciklama": "Bitiş başlangıçtan önce",
        },
    ]
    for govde in gecersizler:
        assert (
            api_istemcisi.post("/tekrarlayan-islemler", json=govde, headers=baslik).status_code
            == 422
        )

    olustur = api_istemcisi.post(
        "/tekrarlayan-islemler",
        json={
            "hesapId": hesap["id"],
            "kategoriId": kira.id,
            "tutarKurus": 1_500_000,
            "gun": 1,
            "baslangicAyi": "2026-01",
            "bitisAyi": "",
            "aciklama": "  Ev kirası  ",
            "etkin": True,
        },
        headers=baslik,
    )
    assert olustur.status_code == 201
    kural = olustur.json()
    assert kural["aciklama"] == "Ev kirası"
    assert kural["bitisAyi"] is None
    assert kural["sonUretilenAy"] is None
    assert kural["etkin"] is True

    liste = api_istemcisi.get("/tekrarlayan-islemler", headers=baslik)
    assert liste.status_code == 200
    assert [k["id"] for k in liste.json()] == [kural["id"]]

    guncelle = api_istemcisi.put(
        f"/tekrarlayan-islemler/{kural['id']}",
        json={
            "hesapId": hesap["id"],
            "kategoriId": kira.id,
            "tutarKurus": 1_750_000,
            "gun": 15,
            "baslangicAyi": "2026-01",
            "bitisAyi": "2026-12",
            "aciklama": "Güncel kira",
            "etkin": False,
        },
        headers=baslik,
    )
    assert guncelle.status_code == 200
    assert guncelle.json()["tutarKurus"] == 1_750_000
    assert guncelle.json()["gun"] == 15
    assert guncelle.json()["bitisAyi"] == "2026-12"
    assert guncelle.json()["etkin"] is False

    detay = api_istemcisi.get(f"/tekrarlayan-islemler/{kural['id']}", headers=baslik)
    assert detay.status_code == 200
    assert detay.json()["aciklama"] == "Güncel kira"

    sil = api_istemcisi.delete(f"/tekrarlayan-islemler/{kural['id']}", headers=baslik)
    assert sil.status_code == 204
    assert (
        api_istemcisi.get(f"/tekrarlayan-islemler/{kural['id']}", headers=baslik).status_code
        == 404
    )


def test_tekrarlayan_kullanici_izolasyonu_404_ve_kimliksiz_401(
    api_istemcisi: TestClient,
    api_oturumu: Session,
) -> None:
    """E5 & O2: Kimliksiz 401, başkasının kuralı/hesabı/kategorisi 404 döner."""
    assert api_istemcisi.get("/tekrarlayan-islemler").status_code == 401
    assert api_istemcisi.post("/tekrarlayan-islemler/uret").status_code == 401

    _, baslik_a = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "e5_iso_a")
    _, baslik_b = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "e5_iso_b")

    kat = Kategori(kullanici_id=None, ad="Fatura", tur="gider")
    api_oturumu.add(kat)
    api_oturumu.commit()

    ozel_b = api_istemcisi.post(
        "/kategoriler",
        json={"ad": "B Abonelik", "tur": "gider"},
        headers=baslik_b,
    ).json()
    hesap_a = _hesap_ac(api_istemcisi, baslik_a, "Hesap A")
    hesap_b = _hesap_ac(api_istemcisi, baslik_b, "Hesap B")

    kural_b = api_istemcisi.post(
        "/tekrarlayan-islemler",
        json={
            "hesapId": hesap_b["id"],
            "kategoriId": kat.id,
            "tutarKurus": 19_900,
            "gun": 10,
            "baslangicAyi": "2026-01",
            "aciklama": "B internet",
        },
        headers=baslik_b,
    ).json()

    assert (
        api_istemcisi.post(
            "/tekrarlayan-islemler",
            json={
                "hesapId": hesap_b["id"],
                "kategoriId": kat.id,
                "tutarKurus": 10_000,
                "gun": 5,
                "baslangicAyi": "2026-01",
                "aciklama": "Yabancı hesap",
            },
            headers=baslik_a,
        ).status_code
        == 404
    )
    assert (
        api_istemcisi.post(
            "/tekrarlayan-islemler",
            json={
                "hesapId": hesap_a["id"],
                "kategoriId": ozel_b["id"],
                "tutarKurus": 10_000,
                "gun": 5,
                "baslangicAyi": "2026-01",
                "aciklama": "Yabancı kategori",
            },
            headers=baslik_a,
        ).status_code
        == 404
    )

    for yanit in (
        api_istemcisi.get(f"/tekrarlayan-islemler/{kural_b['id']}", headers=baslik_a),
        api_istemcisi.put(
            f"/tekrarlayan-islemler/{kural_b['id']}",
            json={
                "hesapId": hesap_a["id"],
                "kategoriId": kat.id,
                "tutarKurus": 100,
                "gun": 1,
                "baslangicAyi": "2026-01",
                "aciklama": "Sızma",
            },
            headers=baslik_a,
        ),
        api_istemcisi.delete(f"/tekrarlayan-islemler/{kural_b['id']}", headers=baslik_a),
    ):
        assert yanit.status_code == 404


def test_tekrarlayan_uretim_ay_sonu_bitis_duraklatma_ve_idempotency_e5(
    api_istemcisi: TestClient,
    api_oturumu: Session,
) -> None:
    """E5: Çoklu ay üretimi, ay sonuna sıkıştırma (28/29 Şubat), bitiş ayı, duraklatma ve idempotency."""
    _, baslik = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "e5_uret")
    kira = Kategori(kullanici_id=None, ad="Kira", tur="gider")
    abonelik = Kategori(kullanici_id=None, ad="Fatura", tur="gider")
    api_oturumu.add_all([kira, abonelik])
    api_oturumu.commit()

    hesap = _hesap_ac(api_istemcisi, baslik, "Maaş", "banka", 500_000)

    # 31. gün: 2024-02 için 29 Şubat, 2026-02 için 28 Şubat olmalıdır; bitisAyi=2024-03 ile durur.
    kural_artik = api_istemcisi.post(
        "/tekrarlayan-islemler",
        json={
            "hesapId": hesap["id"],
            "kategoriId": kira.id,
            "tutarKurus": 100_000,
            "gun": 31,
            "baslangicAyi": "2024-01",
            "bitisAyi": "2024-03",
            "aciklama": "Ay sonu kira",
        },
        headers=baslik,
    ).json()

    # 2026-01 -> 2026-02 (28 gün) ve duraklatılan kural üretilmez.
    kural_normal = api_istemcisi.post(
        "/tekrarlayan-islemler",
        json={
            "hesapId": hesap["id"],
            "kategoriId": abonelik.id,
            "tutarKurus": 25_000,
            "gun": 31,
            "baslangicAyi": "2026-01",
            "bitisAyi": "2026-02",
            "aciklama": "Fiber internet",
        },
        headers=baslik,
    ).json()
    api_istemcisi.post(
        "/tekrarlayan-islemler",
        json={
            "hesapId": hesap["id"],
            "kategoriId": abonelik.id,
            "tutarKurus": 10_000,
            "gun": 5,
            "baslangicAyi": "2026-01",
            "aciklama": "Duraklatılmış",
            "etkin": False,
        },
        headers=baslik,
    )
    api_istemcisi.post(
        "/tekrarlayan-islemler",
        json={
            "hesapId": hesap["id"],
            "kategoriId": abonelik.id,
            "tutarKurus": 15_000,
            "gun": 5,
            "baslangicAyi": "2099-01",
            "aciklama": "Gelecek kural",
            "etkin": True,
        },
        headers=baslik,
    )

    ilk_uretim = api_istemcisi.post("/tekrarlayan-islemler/uret?ay=2026-04", headers=baslik)
    assert ilk_uretim.status_code == 200
    veri = ilk_uretim.json()
    assert veri["hedefAy"] == "2026-04"
    assert veri["uretilenSayisi"] == 5

    tarihler = [o["tarih"] for o in veri["islemler"]]
    assert tarihler == [
        "2024-01-31",
        "2024-02-29",
        "2024-03-31",
        "2026-01-31",
        "2026-02-28",
    ]

    # İkinci üretim çağrısı aynı ay için yine 0 yeni kayıt üretmelidir (idempotent).
    tekrar_uretim = api_istemcisi.post("/tekrarlayan-islemler/uret?ay=2026-04", headers=baslik)
    assert tekrar_uretim.status_code == 200
    assert tekrar_uretim.json()["uretilenSayisi"] == 0

    guncel_artik = api_istemcisi.get(
        f"/tekrarlayan-islemler/{kural_artik['id']}",
        headers=baslik,
    ).json()
    assert guncel_artik["sonUretilenAy"] == "2024-03"

    # Kural silindiğinde önceden üretilmiş işlemler silinmez.
    assert (
        api_istemcisi.delete(f"/tekrarlayan-islemler/{kural_normal['id']}", headers=baslik).status_code
        == 204
    )
    assert api_oturumu.scalar(select(func.count()).select_from(Islem)) == 5
    assert api_oturumu.scalar(select(func.count()).select_from(TekrarlayanIslem)) == 3


def test_tekrarlayan_islemler_listeleme_aninda_kendiliginden_olusturulur_e5(
    api_istemcisi: TestClient,
    api_oturumu: Session,
) -> None:
    """E5: Vadesi bu ayda olan etkin kural GET /islemler çağrısında kendiliğinden oluşturulur."""
    _, baslik = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "e5_otomatik")
    kira = Kategori(kullanici_id=None, ad="Kira", tur="gider")
    api_oturumu.add(kira)
    api_oturumu.commit()

    hesap = _hesap_ac(api_istemcisi, baslik, "Maaş", "banka", 500_000)
    bugun_ayi = date.today().strftime("%Y-%m")

    kural = api_istemcisi.post(
        "/tekrarlayan-islemler",
        json={
            "hesapId": hesap["id"],
            "kategoriId": kira.id,
            "tutarKurus": 200_000,
            "gun": 1,
            "baslangicAyi": bugun_ayi,
            "aciklama": "Aylık otomatik kira",
        },
        headers=baslik,
    )
    assert kural.status_code == 201

    islemler = api_istemcisi.get("/islemler", headers=baslik)
    assert islemler.status_code == 200
    ogeler = islemler.json()["ogeler"]
    assert len(ogeler) == 1
    assert ogeler[0]["aciklama"] == "Aylık otomatik kira"
    assert ogeler[0]["tutarKurus"] == 200_000

    # İkinci liste isteğinde mükerrer kayıt oluşmaz.
    islemler_2 = api_istemcisi.get("/islemler", headers=baslik)
    assert islemler_2.json()["toplam"] == 1


def test_tekrarlayan_yinelenen_kural_cakismasi_409(
    api_istemcisi: TestClient,
    api_oturumu: Session,
) -> None:
    """Aynı hesap/kategori/gün/tutar/açıklama ve kesişen dönemli ikinci kural 409 döner."""
    _, baslik = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "e5_cakisma")
    kira = Kategori(kullanici_id=None, ad="Kira", tur="gelir")
    api_oturumu.add(kira)
    api_oturumu.commit()

    hesap = _hesap_ac(api_istemcisi, baslik, "Maaş", "banka", 0)

    kural1 = api_istemcisi.post(
        "/tekrarlayan-islemler",
        json={
            "hesapId": hesap["id"],
            "kategoriId": kira.id,
            "tutarKurus": 3_000_000,
            "gun": 5,
            "baslangicAyi": "2026-01",
            "bitisAyi": "2026-12",
            "aciklama": "Ev Kirası",
        },
        headers=baslik,
    )
    assert kural1.status_code == 201

    # Büyük/küçük harf ve Türkçe karakter normalleştirmesiyle kesişen dönem -> 409
    cakisan = api_istemcisi.post(
        "/tekrarlayan-islemler",
        json={
            "hesapId": hesap["id"],
            "kategoriId": kira.id,
            "tutarKurus": 3_000_000,
            "gun": 5,
            "baslangicAyi": "2026-06",
            "aciklama": "  ev kirasi  ",
        },
        headers=baslik,
    )
    assert cakisan.status_code == 409

    # Kesişmeyen dönem (2025-01..2025-12) -> 201
    kural2 = api_istemcisi.post(
        "/tekrarlayan-islemler",
        json={
            "hesapId": hesap["id"],
            "kategoriId": kira.id,
            "tutarKurus": 3_000_000,
            "gun": 5,
            "baslangicAyi": "2025-01",
            "bitisAyi": "2025-12",
            "aciklama": "Ev Kirası",
        },
        headers=baslik,
    )
    assert kural2.status_code == 201

    # Kural 2'yi Kural 1 ile kesişecek şekilde güncellemek -> 409
    cakisan_guncelleme = api_istemcisi.put(
        f"/tekrarlayan-islemler/{kural2.json()['id']}",
        json={
            "hesapId": hesap["id"],
            "kategoriId": kira.id,
            "tutarKurus": 3_000_000,
            "gun": 5,
            "baslangicAyi": "2025-01",
            "bitisAyi": "2026-01",
            "aciklama": "Ev Kirası",
        },
        headers=baslik,
    )
    assert cakisan_guncelleme.status_code == 409

    # Kural 1'in kendisini güncellemesi -> 200
    kendi_guncelleme = api_istemcisi.put(
        f"/tekrarlayan-islemler/{kural1.json()['id']}",
        json={
            "hesapId": hesap["id"],
            "kategoriId": kira.id,
            "tutarKurus": 3_000_000,
            "gun": 5,
            "baslangicAyi": "2026-01",
            "bitisAyi": "2026-12",
            "aciklama": "Ev Kirası",
            "etkin": False,
        },
        headers=baslik,
    )
    assert kendi_guncelleme.status_code == 200


def test_tekrarlayan_eszamanli_uretim_savepoint_korumasi(
    api_istemcisi: TestClient,
    api_oturumu: Session,
) -> None:
    """Eski son_uretilen_ay durumunda DB tekilliği savepoint ile yakalanır; çift işlem üretilmez."""
    kullanici_id, baslik = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "e5_savepoint")
    kira = Kategori(kullanici_id=None, ad="Kira", tur="gider")
    api_oturumu.add(kira)
    api_oturumu.commit()

    hesap = _hesap_ac(api_istemcisi, baslik, "Banka", "banka", 0)
    kural = api_istemcisi.post(
        "/tekrarlayan-islemler",
        json={
            "hesapId": hesap["id"],
            "kategoriId": kira.id,
            "tutarKurus": 1_000_000,
            "gun": 1,
            "baslangicAyi": "2026-11",
            "aciklama": "Kira",
        },
        headers=baslik,
    ).json()

    # Paralel isteğin bu ayı zaten ürettiğini, fakat bu oturumun son_uretilen_ay'ı NULL gördüğünü simüle et.
    api_oturumu.add(
        Islem(
            kullanici_id=kullanici_id,
            hesap_id=hesap["id"],
            kategori_id=kira.id,
            tekrarlayan_islem_id=kural["id"],
            tekrarlayan_ay="2026-11",
            tutar_kurus=1_000_000,
            tarih=date(2026, 11, 1),
            aciklama="Kira",
        )
    )
    api_oturumu.commit()

    yanit = api_istemcisi.post("/tekrarlayan-islemler/uret?ay=2026-11", headers=baslik)
    assert yanit.status_code == 200
    assert yanit.json()["uretilenSayisi"] == 0

    guncel_kural = api_istemcisi.get(
        f"/tekrarlayan-islemler/{kural['id']}",
        headers=baslik,
    ).json()
    assert guncel_kural["sonUretilenAy"] == "2026-11"
    assert api_oturumu.scalar(select(func.count()).select_from(Islem)) == 1
