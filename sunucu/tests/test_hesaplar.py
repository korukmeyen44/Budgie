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


def test_hesap_olusturma_listeleme_ve_turler(api_istemcisi: TestClient) -> None:
    """HS-01: Nakit, banka ve kredi hesapları açılır; işlem yokken güncel bakiye açılışa eşittir."""
    _, baslik = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "hesap_a")

    girdiler = [
        {"ad": "Cüzdan", "tur": "nakit", "acilisKurus": 0},
        {"ad": "Maaş Bankası", "tur": "banka", "acilisKurus": 100_000},
        {"ad": "Kredi Kartı", "tur": "kredi", "acilisKurus": -25_000},
    ]
    olusturulanlar = []
    for girdi in girdiler:
        yanit = api_istemcisi.post("/hesaplar", json=girdi, headers=baslik)
        assert yanit.status_code == 201
        veri = yanit.json()
        assert isinstance(veri["id"], int)
        assert veri["ad"] == girdi["ad"]
        assert veri["tur"] == girdi["tur"]
        assert veri["acilisKurus"] == girdi["acilisKurus"]
        assert veri["guncelKurus"] == girdi["acilisKurus"]
        olusturulanlar.append(veri)

    liste = api_istemcisi.get("/hesaplar", headers=baslik)
    assert liste.status_code == 200
    assert liste.json() == olusturulanlar

    tekil = api_istemcisi.get(f"/hesaplar/{olusturulanlar[1]['id']}", headers=baslik)
    assert tekil.status_code == 200
    assert tekil.json() == olusturulanlar[1]


def test_gecersiz_hesap_verileri_422(
    api_istemcisi: TestClient,
    api_oturumu: Session,
) -> None:
    """HS-02: Eksik ad, geçersiz tür veya kesirli/metin açılış bakiyesi 422 döndürür."""
    _, baslik = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "hesap_gecersiz")

    gecersizler = [
        {"tur": "banka", "acilisKurus": 0},
        {"ad": "   ", "tur": "banka", "acilisKurus": 0},
        {"ad": "Yatırım", "tur": "borsa", "acilisKurus": 0},
        {"ad": "Kesirli", "tur": "nakit", "acilisKurus": 100.5},
        {"ad": "OndalikSifir", "tur": "nakit", "acilisKurus": 100.0},
        {"ad": "Metin", "tur": "nakit", "acilisKurus": "100.5"},
        {"ad": "Mantiksalsayi", "tur": "nakit", "acilisKurus": True},
    ]
    for govde in gecersizler:
        yanit = api_istemcisi.post("/hesaplar", json=govde, headers=baslik)
        assert yanit.status_code == 422

    hesap_sayisi = api_oturumu.scalar(select(func.count()).select_from(Hesap))
    assert hesap_sayisi == 0


def test_hesap_listesi_sahiplik_izolasyonu(api_istemcisi: TestClient) -> None:
    """HS-03: Kullanıcı yalnızca kendi hesaplarını ve bakiyelerini görür."""
    _, baslik_a = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "sahip_a")
    _, baslik_b = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "sahip_b")

    api_istemcisi.post(
        "/hesaplar",
        json={"ad": "A Hesabı", "tur": "banka", "acilisKurus": 50_000},
        headers=baslik_a,
    )
    api_istemcisi.post(
        "/hesaplar",
        json={"ad": "B Hesabı", "tur": "nakit", "acilisKurus": 90_000},
        headers=baslik_b,
    )

    liste_a = api_istemcisi.get("/hesaplar", headers=baslik_a).json()
    liste_b = api_istemcisi.get("/hesaplar", headers=baslik_b).json()

    assert [h["ad"] for h in liste_a] == ["A Hesabı"]
    assert [h["ad"] for h in liste_b] == ["B Hesabı"]


def test_baska_kullanicinin_hesabina_erisim_404(
    api_istemcisi: TestClient,
    api_oturumu: Session,
) -> None:
    """HS-04 ve Z5: Başkasının hesabına GET, PUT ve DELETE istekleri 404 döndürür."""
    _, baslik_a = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "yabanci_a")
    _, baslik_b = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "yabanci_b")

    b_hesabi = api_istemcisi.post(
        "/hesaplar",
        json={"ad": "B Gizli", "tur": "banka", "acilisKurus": 120_000},
        headers=baslik_b,
    ).json()
    b_id = b_hesabi["id"]

    for yanit in (
        api_istemcisi.get(f"/hesaplar/{b_id}", headers=baslik_a),
        api_istemcisi.put(
            f"/hesaplar/{b_id}",
            json={"ad": "Ele Geçirildi", "tur": "nakit", "acilisKurus": 1},
            headers=baslik_a,
        ),
        api_istemcisi.delete(f"/hesaplar/{b_id}", headers=baslik_a),
        api_istemcisi.get("/hesaplar/99999", headers=baslik_a),
    ):
        assert yanit.status_code == 404
        assert yanit.json()["detail"] == "Hesap bulunamadı."

    api_oturumu.expire_all()
    b_kaydi = api_oturumu.get(Hesap, b_id)
    assert b_kaydi is not None
    assert b_kaydi.ad == "B Gizli"
    assert b_kaydi.acilis_kurus == 120_000


def test_ayni_kullanici_birden_fazla_banka_profili(api_istemcisi: TestClient) -> None:
    """HS-05: Aynı bankadaki birden fazla hesap ayrı banka profilleri olarak tutulur."""
    _, baslik = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "banka_profilleri")

    maas = api_istemcisi.post(
        "/hesaplar",
        json={"ad": "Maaş", "tur": "banka", "acilisKurus": 100_000},
        headers=baslik,
    )
    gunluk = api_istemcisi.post(
        "/hesaplar",
        json={"ad": "Günlük", "tur": "banka", "acilisKurus": 25_000},
        headers=baslik,
    )
    assert maas.status_code == 201
    assert gunluk.status_code == 201

    maas_veri = maas.json()
    gunluk_veri = gunluk.json()
    assert maas_veri["id"] != gunluk_veri["id"]
    assert maas_veri["tur"] == "banka"
    assert gunluk_veri["tur"] == "banka"

    assert api_istemcisi.get(f"/hesaplar/{maas_veri['id']}", headers=baslik).json()["ad"] == "Maaş"
    assert (
        api_istemcisi.get(f"/hesaplar/{gunluk_veri['id']}", headers=baslik).json()["ad"]
        == "Günlük"
    )


def test_hesap_guncelleme_ve_silme_basarili(api_istemcisi: TestClient) -> None:
    """Sahibi kendi hesabını güncelleyebilir ve silebilir; silinen hesap artık 404 döner."""
    _, baslik = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "guncelle_sil")

    olusan = api_istemcisi.post(
        "/hesaplar",
        json={"ad": "Eski Ad", "tur": "nakit", "acilisKurus": 10_000},
        headers=baslik,
    ).json()

    guncellenen = api_istemcisi.put(
        f"/hesaplar/{olusan['id']}",
        json={"ad": "Yeni Banka", "tur": "banka", "acilisKurus": 45_000},
        headers=baslik,
    )
    assert guncellenen.status_code == 200
    assert guncellenen.json() == {
        "id": olusan["id"],
        "ad": "Yeni Banka",
        "tur": "banka",
        "acilisKurus": 45_000,
        "guncelKurus": 45_000,
    }

    silme = api_istemcisi.delete(f"/hesaplar/{olusan['id']}", headers=baslik)
    assert silme.status_code == 204
    assert api_istemcisi.get(f"/hesaplar/{olusan['id']}", headers=baslik).status_code == 404


def test_guncel_bakiye_islemlerden_sunucuda_hesaplanir(
    api_istemcisi: TestClient,
    api_oturumu: Session,
) -> None:
    """Z1: Güncel bakiye açılış bakiyesi + kendi gelir/gider işlemlerinden sunucuda hesaplanır."""
    kullanici_a_id, baslik_a = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "bakiye_a")
    kullanici_b_id, _ = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "bakiye_b")

    hesap_a = api_istemcisi.post(
        "/hesaplar",
        json={"ad": "Ana Banka", "tur": "banka", "acilisKurus": 100_000},
        headers=baslik_a,
    ).json()

    gelir_kat = Kategori(kullanici_id=None, ad="Maaş", tur="gelir")
    gider_kat = Kategori(kullanici_id=None, ad="Market", tur="gider")
    hesap_b = Hesap(kullanici_id=kullanici_b_id, ad="B Banka", tur="banka", acilis_kurus=0)
    api_oturumu.add_all([gelir_kat, gider_kat, hesap_b])
    api_oturumu.flush()

    api_oturumu.add_all(
        [
            Islem(
                kullanici_id=kullanici_a_id,
                hesap_id=hesap_a["id"],
                kategori_id=gelir_kat.id,
                tutar_kurus=200_000,
                tarih=date(2026, 11, 1),
                aciklama="Maaş",
            ),
            Islem(
                kullanici_id=kullanici_a_id,
                hesap_id=hesap_a["id"],
                kategori_id=gider_kat.id,
                tutar_kurus=1_250,
                tarih=date(2026, 11, 2),
                aciklama="Alışveriş",
            ),
            Islem(
                kullanici_id=kullanici_b_id,
                hesap_id=hesap_b.id,
                kategori_id=gelir_kat.id,
                tutar_kurus=500_000,
                tarih=date(2026, 11, 2),
                aciklama="B geliri",
            ),
        ]
    )
    api_oturumu.commit()

    liste = api_istemcisi.get("/hesaplar", headers=baslik_a)
    assert liste.status_code == 200
    assert liste.json()[0]["guncelKurus"] == 298_750

    tekil = api_istemcisi.get(f"/hesaplar/{hesap_a['id']}", headers=baslik_a)
    assert tekil.status_code == 200
    assert tekil.json()["guncelKurus"] == 298_750


def test_hesap_uc_noktalari_kimliksiz_401(api_istemcisi: TestClient) -> None:
    """O2: Kimliksiz her hesap isteği 401 döndürür."""
    assert api_istemcisi.get("/hesaplar").status_code == 401
    assert (
        api_istemcisi.post(
            "/hesaplar",
            json={"ad": "Test", "tur": "nakit", "acilisKurus": 0},
        ).status_code
        == 401
    )
    assert api_istemcisi.get("/hesaplar/1").status_code == 401
    assert (
        api_istemcisi.put(
            "/hesaplar/1",
            json={"ad": "Test", "tur": "nakit", "acilisKurus": 0},
        ).status_code
        == 401
    )
    assert api_istemcisi.delete("/hesaplar/1").status_code == 401
