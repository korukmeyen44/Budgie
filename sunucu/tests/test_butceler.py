from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, inspect, select
from sqlalchemy.orm import Session

from app.modeller import Butce, Kategori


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
    ad: str = "Banka",
) -> dict:
    yanit = istemci.post(
        "/hesaplar",
        json={"ad": ad, "tur": "banka", "acilisKurus": 500_000},
        headers=baslik,
    )
    assert yanit.status_code == 201
    return yanit.json()


def _islem_ekle(
    istemci: TestClient,
    baslik: dict[str, str],
    hesap_id: int,
    kategori_id: int,
    tutar_kurus: int,
    tarih: str,
    aciklama: str = "",
) -> dict:
    yanit = istemci.post(
        "/islemler",
        json={
            "hesapId": hesap_id,
            "kategoriId": kategori_id,
            "tutarKurus": tutar_kurus,
            "tarih": tarih,
            "aciklama": aciklama,
        },
        headers=baslik,
    )
    assert yanit.status_code == 201
    return yanit.json()


def test_butce_olusturma_listeleme_ve_sifir_doluluk_bt_01(
    api_istemcisi: TestClient,
    api_oturumu: Session,
) -> None:
    """BT-01: Yeni bütçe 201 ile oluşur, ay listesinde görünür ve harcama yokken %0 doludur."""
    _, baslik = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "butce_bt01")
    market = Kategori(kullanici_id=None, ad="Market", tur="gider")
    api_oturumu.add(market)
    api_oturumu.commit()

    olusan = api_istemcisi.post(
        "/butceler",
        json={"kategoriId": market.id, "ay": "2026-11", "sinirKurus": 100_000},
        headers=baslik,
    )
    assert olusan.status_code == 201
    veri = olusan.json()
    assert veri["kategoriId"] == market.id
    assert veri["kategoriAd"] == "Market"
    assert veri["ay"] == "2026-11"
    assert veri["sinirKurus"] == 100_000

    liste = api_istemcisi.get("/butceler?ay=2026-11", headers=baslik)
    assert liste.status_code == 200
    assert liste.json() == [veri]

    rapor = api_istemcisi.get("/raporlar/aylik?ay=2026-11", headers=baslik).json()
    assert rapor["butceDurumlari"] == [
        {
            "butceId": veri["id"],
            "kategoriId": market.id,
            "kategoriAd": "Market",
            "sinirKurus": 100_000,
            "harcananKurus": 0,
            "kalanKurus": 100_000,
            "dolulukYuzdesi": 0,
            "durum": "normal",
        }
    ]


def test_yinelenen_butce_409_farkli_ay_ve_kategori_201_bt_02(
    api_istemcisi: TestClient,
    api_oturumu: Session,
) -> None:
    """BT-02 & Z6: Aynı kategori ve ay için ikinci bütçe 409 döner; farklı ay/kategori 201 alır."""
    _, baslik = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "butce_bt02")
    market = Kategori(kullanici_id=None, ad="Market", tur="gider")
    ulasim = Kategori(kullanici_id=None, ad="Ulaşım", tur="gider")
    api_oturumu.add_all([market, ulasim])
    api_oturumu.commit()

    ilk = api_istemcisi.post(
        "/butceler",
        json={"kategoriId": market.id, "ay": "2026-11", "sinirKurus": 100_000},
        headers=baslik,
    )
    assert ilk.status_code == 201

    yinelenen = api_istemcisi.post(
        "/butceler",
        json={"kategoriId": market.id, "ay": "2026-11", "sinirKurus": 250_000},
        headers=baslik,
    )
    assert yinelenen.status_code == 409

    # İlk kayıt değişmemiş olmalı
    assert api_istemcisi.get(f"/butceler/{ilk.json()['id']}", headers=baslik).json()["sinirKurus"] == 100_000

    # Aynı kategori farklı ay ve aynı ay farklı kategori izin verilir
    assert (
        api_istemcisi.post(
            "/butceler",
            json={"kategoriId": market.id, "ay": "2026-12", "sinirKurus": 120_000},
            headers=baslik,
        ).status_code
        == 201
    )
    assert (
        api_istemcisi.post(
            "/butceler",
            json={"kategoriId": ulasim.id, "ay": "2026-11", "sinirKurus": 40_000},
            headers=baslik,
        ).status_code
        == 201
    )


def test_butce_kullanici_izolasyonu_ve_yabanci_butce_404_bt_03(
    api_istemcisi: TestClient,
    api_oturumu: Session,
) -> None:
    """BT-03 & Z5: Kullanıcılar aynı varsayılan kategoriye ayrı bütçe açar; yabancı bütçe 404 döner."""
    _, baslik_a = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "butce_a")
    _, baslik_b = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "butce_b")
    market = Kategori(kullanici_id=None, ad="Market", tur="gider")
    api_oturumu.add(market)
    api_oturumu.commit()

    hesap_a = _hesap_ac(api_istemcisi, baslik_a)
    hesap_b = _hesap_ac(api_istemcisi, baslik_b)

    butce_a = api_istemcisi.post(
        "/butceler",
        json={"kategoriId": market.id, "ay": "2026-11", "sinirKurus": 100_000},
        headers=baslik_a,
    ).json()
    butce_b = api_istemcisi.post(
        "/butceler",
        json={"kategoriId": market.id, "ay": "2026-11", "sinirKurus": 200_000},
        headers=baslik_b,
    ).json()

    _islem_ekle(api_istemcisi, baslik_a, hesap_a["id"], market.id, 30_000, "2026-11-10")
    _islem_ekle(api_istemcisi, baslik_b, hesap_b["id"], market.id, 150_000, "2026-11-12")

    assert [b["id"] for b in api_istemcisi.get("/butceler?ay=2026-11", headers=baslik_a).json()] == [
        butce_a["id"]
    ]
    rapor_a = api_istemcisi.get("/raporlar/aylik?ay=2026-11", headers=baslik_a).json()
    assert rapor_a["butceDurumlari"][0]["harcananKurus"] == 30_000
    assert rapor_a["butceDurumlari"][0]["dolulukYuzdesi"] == 30

    for yanit in (
        api_istemcisi.get(f"/butceler/{butce_b['id']}", headers=baslik_a),
        api_istemcisi.put(
            f"/butceler/{butce_b['id']}",
            json={"sinirKurus": 10_000},
            headers=baslik_a,
        ),
        api_istemcisi.delete(f"/butceler/{butce_b['id']}", headers=baslik_a),
        api_istemcisi.get("/butceler/99999", headers=baslik_a),
    ):
        assert yanit.status_code == 404
        assert yanit.json()["detail"] == "Bütçe bulunamadı."

    api_oturumu.expire_all()
    b_kaydi = api_oturumu.get(Butce, butce_b["id"])
    assert b_kaydi is not None
    assert b_kaydi.sinir_kurus == 200_000


def test_gecersiz_butce_verileri_422_ve_yabanci_kategori_404_bt_04(
    api_istemcisi: TestClient,
    api_oturumu: Session,
) -> None:
    """BT-04: Geçersiz sınır, ay veya gelir kategorisi 422; başkasının özel kategorisi 404 döner."""
    _, baslik_a = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "bt04_a")
    _, baslik_b = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "bt04_b")

    market = Kategori(kullanici_id=None, ad="Market", tur="gider")
    maas = Kategori(kullanici_id=None, ad="Maaş", tur="gelir")
    api_oturumu.add_all([market, maas])
    api_oturumu.commit()

    ozel_b = api_istemcisi.post(
        "/kategoriler",
        json={"ad": "B Özel", "tur": "gider"},
        headers=baslik_b,
    ).json()

    gecersizler = [
        {"kategoriId": market.id, "ay": "2026-11", "sinirKurus": 0},
        {"kategoriId": market.id, "ay": "2026-11", "sinirKurus": -500},
        {"kategoriId": market.id, "ay": "2026-11", "sinirKurus": 100.5},
        {"kategoriId": market.id, "ay": "2026-11", "sinirKurus": "1000"},
        {"kategoriId": market.id, "ay": "2026-11", "sinirKurus": True},
        {"kategoriId": market.id, "ay": "2026-14", "sinirKurus": 50_000},
        {"kategoriId": market.id, "ay": "2026-1", "sinirKurus": 50_000},
        {"kategoriId": maas.id, "ay": "2026-11", "sinirKurus": 50_000},
    ]
    for govde in gecersizler:
        assert api_istemcisi.post("/butceler", json=govde, headers=baslik_a).status_code == 422

    assert api_istemcisi.get("/butceler?ay=2026-14", headers=baslik_a).status_code == 422

    yabanci_kat = api_istemcisi.post(
        "/butceler",
        json={"kategoriId": ozel_b["id"], "ay": "2026-11", "sinirKurus": 50_000},
        headers=baslik_a,
    )
    assert yabanci_kat.status_code == 404
    assert api_oturumu.scalar(select(func.count()).select_from(Butce)) == 0


def test_butce_doluluk_esikleri_bt_05_bt_07_bt_08(
    api_istemcisi: TestClient,
    api_oturumu: Session,
) -> None:
    """BT-05, BT-07 ve BT-08: %79 normal, %80 uyari, %85 uyari, %100 asim ve %105 asim."""
    _, baslik = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "esik_kullanici")
    market = Kategori(kullanici_id=None, ad="Market", tur="gider")
    api_oturumu.add(market)
    api_oturumu.commit()

    hesap = _hesap_ac(api_istemcisi, baslik)
    api_istemcisi.post(
        "/butceler",
        json={"kategoriId": market.id, "ay": "2026-11", "sinirKurus": 100_000},
        headers=baslik,
    )

    adimlar = [
        (79_999, 79_999, 20_001, 79, "normal"),
        (1, 80_000, 20_000, 80, "uyari"),
        (5_000, 85_000, 15_000, 85, "uyari"),
        (15_000, 100_000, 0, 100, "asim"),
        (5_000, 105_000, -5_000, 105, "asim"),
    ]
    for eklenecek, beklenen_harcanan, beklenen_kalan, beklenen_yuzde, beklenen_durum in adimlar:
        _islem_ekle(api_istemcisi, baslik, hesap["id"], market.id, eklenecek, "2026-11-15")
        durum = api_istemcisi.get("/raporlar/aylik?ay=2026-11", headers=baslik).json()[
            "butceDurumlari"
        ][0]
        assert durum["harcananKurus"] == beklenen_harcanan
        assert durum["kalanKurus"] == beklenen_kalan
        assert durum["dolulukYuzdesi"] == beklenen_yuzde
        assert durum["durum"] == beklenen_durum


def test_baska_kategori_veya_ay_harcamasi_butceyi_etkilemez_bt_06(
    api_istemcisi: TestClient,
    api_oturumu: Session,
) -> None:
    """BT-06: Market bütçesi açıkken başka kategori veya başka aya yapılan giderler oranı değiştirmez."""
    _, baslik = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "bt06_kullanici")
    market = Kategori(kullanici_id=None, ad="Market", tur="gider")
    ulasim = Kategori(kullanici_id=None, ad="Ulaşım", tur="gider")
    api_oturumu.add_all([market, ulasim])
    api_oturumu.commit()

    hesap = _hesap_ac(api_istemcisi, baslik)
    api_istemcisi.post(
        "/butceler",
        json={"kategoriId": market.id, "ay": "2026-11", "sinirKurus": 100_000},
        headers=baslik,
    )

    _islem_ekle(api_istemcisi, baslik, hesap["id"], market.id, 25_000, "2026-11-05")
    _islem_ekle(api_istemcisi, baslik, hesap["id"], ulasim.id, 60_000, "2026-11-10")
    _islem_ekle(api_istemcisi, baslik, hesap["id"], market.id, 90_000, "2026-12-01")

    durum = api_istemcisi.get("/raporlar/aylik?ay=2026-11", headers=baslik).json()[
        "butceDurumlari"
    ][0]
    assert durum["harcananKurus"] == 25_000
    assert durum["dolulukYuzdesi"] == 25
    assert durum["durum"] == "normal"


def test_butce_guncelleme_ve_silme_basarili(
    api_istemcisi: TestClient,
    api_oturumu: Session,
) -> None:
    """Sahibi bütçe sınırını güncelleyebilir ve silebilir."""
    _, baslik = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "butce_duzenle")
    market = Kategori(kullanici_id=None, ad="Market", tur="gider")
    api_oturumu.add(market)
    api_oturumu.commit()

    hesap = _hesap_ac(api_istemcisi, baslik)
    _islem_ekle(api_istemcisi, baslik, hesap["id"], market.id, 80_000, "2026-11-08")

    olusan = api_istemcisi.post(
        "/butceler",
        json={"kategoriId": market.id, "ay": "2026-11", "sinirKurus": 100_000},
        headers=baslik,
    ).json()

    guncel = api_istemcisi.put(
        f"/butceler/{olusan['id']}",
        json={"sinirKurus": 160_000},
        headers=baslik,
    )
    assert guncel.status_code == 200
    assert guncel.json()["sinirKurus"] == 160_000

    rapor = api_istemcisi.get("/raporlar/aylik?ay=2026-11", headers=baslik).json()
    assert rapor["butceDurumlari"][0]["dolulukYuzdesi"] == 50
    assert rapor["butceDurumlari"][0]["durum"] == "normal"

    silme = api_istemcisi.delete(f"/butceler/{olusan['id']}", headers=baslik)
    assert silme.status_code == 204
    assert api_istemcisi.get(f"/butceler/{olusan['id']}", headers=baslik).status_code == 404
    assert api_istemcisi.get("/raporlar/aylik?ay=2026-11", headers=baslik).json()[
        "butceDurumlari"
    ] == []


def test_butce_uc_noktalari_kimliksiz_401(api_istemcisi: TestClient) -> None:
    """O2: Kimliksiz tüm bütçe uç noktaları 401 döndürür."""
    assert api_istemcisi.get("/butceler").status_code == 401
    assert (
        api_istemcisi.post(
            "/butceler",
            json={"kategoriId": 1, "ay": "2026-11", "sinirKurus": 10_000},
        ).status_code
        == 401
    )
    assert api_istemcisi.get("/butceler/1").status_code == 401
    assert api_istemcisi.put("/butceler/1", json={"sinirKurus": 20_000}).status_code == 401
    assert api_istemcisi.delete("/butceler/1").status_code == 401


def test_butce_bilesik_unique_constraint_ve_integrity_error_409_e3(
    api_istemcisi: TestClient,
    api_oturumu: Session,
    izole_motor: Engine,
    monkeypatch,
) -> None:
    """E3: Bileşik UniqueConstraint veritabanında vardır ve yarış durumunda IntegrityError 409 döner."""
    kisitlar = {
        k["name"]: k["column_names"]
        for k in inspect(izole_motor).get_unique_constraints("butceler")
    }
    assert kisitlar.get("uq_butceler_kullanici_kategori_ay") == [
        "kullanici_id",
        "kategori_id",
        "ay",
    ]

    _, baslik = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "e3_butce_yarisi")
    market = Kategori(kullanici_id=None, ad="Market", tur="gider")
    api_oturumu.add(market)
    api_oturumu.commit()

    ilk = api_istemcisi.post(
        "/butceler",
        json={"kategoriId": market.id, "ay": "2026-11", "sinirKurus": 50_000},
        headers=baslik,
    )
    assert ilk.status_code == 201

    # Uygulama içi ön kontrol atlandığında bile SQLite UniqueConstraint 409 üretmelidir.
    orijinal_scalar = Session.scalar

    def on_kontrolu_atla(self: Session, statement, *args, **kwargs):
        sql_metin = str(statement)
        if "FROM butceler" in sql_metin and "butceler.kategori_id" in sql_metin:
            return None
        return orijinal_scalar(self, statement, *args, **kwargs)

    monkeypatch.setattr(Session, "scalar", on_kontrolu_atla)

    ikinci = api_istemcisi.post(
        "/butceler",
        json={"kategoriId": market.id, "ay": "2026-11", "sinirKurus": 75_000},
        headers=baslik,
    )
    assert ikinci.status_code == 409
    assert ikinci.json()["detail"] == "Bu kategori ve ay için zaten bir bütçe tanımlı."
