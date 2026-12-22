from fastapi.testclient import TestClient
from sqlalchemy import Engine, event
from sqlalchemy.orm import Session

from app.modeller import Islem, Kategori
from app.raporlar import RaporServisi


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
    ad: str,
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


def test_aylik_ozet_toplamlar_ve_kategori_harcamalari_ao_01(
    api_istemcisi: TestClient,
    api_oturumu: Session,
) -> None:
    """AÖ-01 & Z7: Aylık gelir, gider, net tutar ve kategori harcamaları doğru toplanır."""
    _, baslik = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "rapor_ao01")

    kat_maas = Kategori(kullanici_id=None, ad="Maaş", tur="gelir")
    kat_market = Kategori(kullanici_id=None, ad="Market", tur="gider")
    kat_ulasim = Kategori(kullanici_id=None, ad="Ulaşım", tur="gider")
    api_oturumu.add_all([kat_maas, kat_market, kat_ulasim])
    api_oturumu.commit()

    hesap = _hesap_ac(api_istemcisi, baslik, "Maaş Hesabı", "banka", 100_000)
    _islem_ekle(api_istemcisi, baslik, hesap["id"], kat_maas.id, 200_000, "2026-11-01", "Maaş")
    _islem_ekle(api_istemcisi, baslik, hesap["id"], kat_market.id, 50_000, "2026-11-05", "Market 1")
    _islem_ekle(api_istemcisi, baslik, hesap["id"], kat_market.id, 35_000, "2026-11-12", "Market 2")
    _islem_ekle(api_istemcisi, baslik, hesap["id"], kat_ulasim.id, 1_250, "2026-11-18", "Bilet")

    yanit = api_istemcisi.get("/raporlar/aylik?ay=2026-11", headers=baslik)
    assert yanit.status_code == 200
    veri = yanit.json()
    assert veri == {
        "ay": "2026-11",
        "toplamGelirKurus": 200_000,
        "toplamGiderKurus": 86_250,
        "netKurus": 113_750,
        "islemSayisi": 4,
        "kategoriHarcamalari": [
            {
                "kategoriId": kat_market.id,
                "kategoriAd": "Market",
                "toplamKurus": 85_000,
                "islemSayisi": 2,
            },
            {
                "kategoriId": kat_ulasim.id,
                "kategoriAd": "Ulaşım",
                "toplamKurus": 1_250,
                "islemSayisi": 1,
            },
        ],
        "butceDurumlari": [],
    }


def test_aylik_ozet_tarih_sinirlari_ve_kullanici_izolasyonu_ao_02(
    api_istemcisi: TestClient,
    api_oturumu: Session,
) -> None:
    """AÖ-02 & Z5: Komşu aylar ve başka kullanıcının kayıtları aylık rapora karışmaz."""
    _, baslik_a = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "rapor_a")
    _, baslik_b = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "rapor_b")

    kat_market = Kategori(kullanici_id=None, ad="Market", tur="gider")
    kat_maas = Kategori(kullanici_id=None, ad="Maaş", tur="gelir")
    api_oturumu.add_all([kat_market, kat_maas])
    api_oturumu.commit()

    hesap_a = _hesap_ac(api_istemcisi, baslik_a, "A Hesabı")
    hesap_b = _hesap_ac(api_istemcisi, baslik_b, "B Hesabı")

    # Komşu aylar (hariç tutulmalı) ve Kasım sınırları (dahil edilmeli)
    _islem_ekle(api_istemcisi, baslik_a, hesap_a["id"], kat_market.id, 9_900, "2026-10-31", "Ekim")
    _islem_ekle(api_istemcisi, baslik_a, hesap_a["id"], kat_maas.id, 150_000, "2026-11-01", "Kasım başı")
    _islem_ekle(api_istemcisi, baslik_a, hesap_a["id"], kat_market.id, 25_000, "2026-11-30", "Kasım sonu")
    _islem_ekle(api_istemcisi, baslik_a, hesap_a["id"], kat_market.id, 40_000, "2026-12-01", "Aralık başı")
    _islem_ekle(api_istemcisi, baslik_a, hesap_a["id"], kat_market.id, 12_000, "2026-12-31", "Aralık sonu")
    _islem_ekle(api_istemcisi, baslik_a, hesap_a["id"], kat_market.id, 8_000, "2027-01-01", "Ocak başı")

    # B kullanıcısı ortak varsayılan kategoriyle aynı ayda yüksek harcama yapar
    _islem_ekle(api_istemcisi, baslik_b, hesap_b["id"], kat_market.id, 500_000, "2026-11-15", "B harcaması")

    kasim_a = api_istemcisi.get("/raporlar/aylik?ay=2026-11", headers=baslik_a).json()
    assert kasim_a["toplamGelirKurus"] == 150_000
    assert kasim_a["toplamGiderKurus"] == 25_000
    assert kasim_a["netKurus"] == 125_000
    assert kasim_a["islemSayisi"] == 2
    assert len(kasim_a["kategoriHarcamalari"]) == 1
    assert kasim_a["kategoriHarcamalari"][0]["toplamKurus"] == 25_000

    # Aralık -> Ocak yıl geçişi sınırı
    aralik_a = api_istemcisi.get("/raporlar/aylik?ay=2026-12", headers=baslik_a).json()
    assert aralik_a["toplamGiderKurus"] == 52_000
    assert aralik_a["islemSayisi"] == 2


def test_aylik_ozet_bos_ay_ao_03(api_istemcisi: TestClient) -> None:
    """AÖ-03: İşlem bulunmayan ay sıfır toplamlar ve boş kategori listesi döndürür."""
    _, baslik = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "rapor_bos")

    yanit = api_istemcisi.get("/raporlar/aylik?ay=2025-04", headers=baslik)
    assert yanit.status_code == 200
    assert yanit.json() == {
        "ay": "2025-04",
        "toplamGelirKurus": 0,
        "toplamGiderKurus": 0,
        "netKurus": 0,
        "islemSayisi": 0,
        "kategoriHarcamalari": [],
        "butceDurumlari": [],
    }


def test_aylik_ozet_gecersiz_ay_bicimi_422_ao_04(api_istemcisi: TestClient) -> None:
    """AÖ-04: Geçersiz ay biçimleri 422 ve beklenen Türkçe hata ayrıntısını döndürür."""
    _, baslik = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "rapor_gecersiz")

    for gecersiz_ay in ("2026-14", "2026-1", "2026-00", "2026/11", "abcd-05", "2026-11-01"):
        yanit = api_istemcisi.get(f"/raporlar/aylik?ay={gecersiz_ay}", headers=baslik)
        assert yanit.status_code == 422
        assert yanit.json()["detail"] == "Ay biçimi YYYY-AA olmalı"


def test_aylik_ozet_elle_ve_dokumden_gelen_tum_hesaplari_dahil_eder_ao_05(
    api_istemcisi: TestClient,
    api_oturumu: Session,
) -> None:
    """AÖ-05: İki farklı banka profiline aktarılan dökümler ve elle işlemler birlikte toplanır."""
    _, baslik = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "rapor_ao05")

    kat_ek_gelir = Kategori(kullanici_id=None, ad="Ek Gelir", tur="gelir")
    kat_market = Kategori(kullanici_id=None, ad="Market", tur="gider")
    kat_fatura = Kategori(kullanici_id=None, ad="Fatura", tur="gider")
    api_oturumu.add_all([kat_ek_gelir, kat_market, kat_fatura])
    api_oturumu.commit()

    banka_1 = _hesap_ac(api_istemcisi, baslik, "Maaş Bankası", "banka", 0)
    banka_2 = _hesap_ac(api_istemcisi, baslik, "Günlük Banka", "banka", 0)
    nakit = _hesap_ac(api_istemcisi, baslik, "Cüzdan", "nakit", 0)

    csv_1 = (
        "Tarih;Tutar;Açıklama\n"
        "02.11.2026;4000,00;Maaş aktarımı\n"
        "05.11.2026;-500,00;A101 MARKET\n"
    ).encode("utf-8")
    csv_2 = (
        "Tarih;Tutar;Açıklama\n"
        "10.11.2026;-120,50;İnternet faturası\n"
    ).encode("utf-8")

    assert (
        api_istemcisi.post(
            f"/hesaplar/{banka_1['id']}/dokumler",
            files={"dosya": ("b1.csv", csv_1, "text/csv")},
            data={
                "gelirKategoriId": str(kat_ek_gelir.id),
                "giderKategoriId": str(kat_market.id),
            },
            headers=baslik,
        ).status_code
        == 201
    )
    assert (
        api_istemcisi.post(
            f"/hesaplar/{banka_2['id']}/dokumler",
            files={"dosya": ("b2.csv", csv_2, "text/csv")},
            data={"giderKategoriId": str(kat_fatura.id)},
            headers=baslik,
        ).status_code
        == 201
    )

    # Aynı aya elle nakit harcaması ve komşu aya başka bir kayıt eklenir
    _islem_ekle(api_istemcisi, baslik, nakit["id"], kat_market.id, 7_500, "2026-11-20", "Manav")
    _islem_ekle(api_istemcisi, baslik, nakit["id"], kat_market.id, 9_000, "2026-12-01", "Aralık")

    rapor = api_istemcisi.get("/raporlar/aylik?ay=2026-11", headers=baslik)
    assert rapor.status_code == 200
    veri = rapor.json()
    assert veri["toplamGelirKurus"] == 400_000
    assert veri["toplamGiderKurus"] == 69_550
    assert veri["netKurus"] == 330_450
    assert veri["islemSayisi"] == 4
    assert [
        (k["kategoriAd"], k["toplamKurus"], k["islemSayisi"])
        for k in veri["kategoriHarcamalari"]
    ] == [
        ("Market", 57_500, 2),
        ("Fatura", 12_050, 1),
    ]


def test_aylik_ozet_kimliksiz_401(api_istemcisi: TestClient) -> None:
    """O2: Kimliksiz aylık rapor isteği 401 döndürür."""
    assert api_istemcisi.get("/raporlar/aylik?ay=2026-11").status_code == 401


def test_aylik_ozet_tek_sql_sorgusu_ile_toplar_e3(
    api_istemcisi: TestClient,
    api_oturumu: Session,
    izole_motor: Engine,
) -> None:
    """E3: Aylık özet func.sum ve group_by ile tek SQL sorgusunda hesaplanır."""
    kullanici_a_id, baslik_a = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "e3_a")
    _, baslik_b = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "e3_b")

    kat_maas = Kategori(kullanici_id=None, ad="Maaş", tur="gelir")
    kat_market = Kategori(kullanici_id=None, ad="Market", tur="gider")
    kat_kira = Kategori(kullanici_id=None, ad="Kira", tur="gider")
    kat_bos = Kategori(kullanici_id=None, ad="Sağlık", tur="gider")
    api_oturumu.add_all([kat_maas, kat_market, kat_kira, kat_bos])
    api_oturumu.commit()

    hesap_a = _hesap_ac(api_istemcisi, baslik_a, "Hesap A")
    hesap_b = _hesap_ac(api_istemcisi, baslik_b, "Hesap B")

    _islem_ekle(api_istemcisi, baslik_a, hesap_a["id"], kat_maas.id, 150_000, "2026-11-01")
    _islem_ekle(api_istemcisi, baslik_a, hesap_a["id"], kat_market.id, 25_000, "2026-11-05")
    _islem_ekle(api_istemcisi, baslik_a, hesap_a["id"], kat_market.id, 15_000, "2026-11-12")
    _islem_ekle(api_istemcisi, baslik_b, hesap_b["id"], kat_market.id, 99_900, "2026-11-10")

    assert (
        api_istemcisi.post(
            "/butceler",
            json={"kategoriId": kat_market.id, "ay": "2026-11", "sinirKurus": 50_000},
            headers=baslik_a,
        ).status_code
        == 201
    )
    assert (
        api_istemcisi.post(
            "/butceler",
            json={"kategoriId": kat_kira.id, "ay": "2026-11", "sinirKurus": 100_000},
            headers=baslik_a,
        ).status_code
        == 201
    )

    calisan_sorgular: list[str] = []

    def sorgu_kaydet(_conn, _cursor, statement, _parameters, _context, _executemany) -> None:
        calisan_sorgular.append(statement)

    api_oturumu.expire_all()
    event.listen(izole_motor, "before_cursor_execute", sorgu_kaydet)
    try:
        ozet = RaporServisi(api_oturumu, kullanici_a_id).aylik_ozet("2026-11")
    finally:
        event.remove(izole_motor, "before_cursor_execute", sorgu_kaydet)

    assert len(calisan_sorgular) == 1
    sql_ust = calisan_sorgular[0].upper()
    assert "SUM(" in sql_ust
    assert "GROUP BY" in sql_ust

    assert ozet.toplam_gelir_kurus == 150_000
    assert ozet.toplam_gider_kurus == 40_000
    assert ozet.net_kurus == 110_000
    assert ozet.islem_sayisi == 3
    assert [(k.kategori_ad, k.toplam_kurus, k.islem_sayisi) for k in ozet.kategori_harcamalari] == [
        ("Market", 40_000, 2)
    ]
    assert [
        (b.kategori_ad, b.harcanan_kurus, b.sinir_kurus, b.doluluk_yuzdesi, b.durum)
        for b in ozet.butce_durumlari
    ] == [
        ("Market", 40_000, 50_000, 80, "uyari"),
        ("Kira", 0, 100_000, 0, "normal"),
    ]


def test_grafik_raporu_aylik_trend_yil_gecisi_ve_gunluk_kumulatif(
    api_istemcisi: TestClient,
    api_oturumu: Session,
) -> None:
    """Son 6 ay trendi yıl geçişini doğru hesaplar ve seçili ayın günlük kümülatif giderini üretir."""
    _, baslik = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "grafik_trend")

    kat_maas = Kategori(kullanici_id=None, ad="Maaş", tur="gelir")
    kat_market = Kategori(kullanici_id=None, ad="Market", tur="gider")
    api_oturumu.add_all([kat_maas, kat_market])
    api_oturumu.commit()

    hesap = _hesap_ac(api_istemcisi, baslik, "Banka", "banka", 0)
    # 2025-09 .. 2026-02 (6 ay) aralığında örnek işlemler
    _islem_ekle(api_istemcisi, baslik, hesap["id"], kat_maas.id, 100_000, "2025-08-20")  # aralık dışı
    _islem_ekle(api_istemcisi, baslik, hesap["id"], kat_maas.id, 200_000, "2025-09-01")
    _islem_ekle(api_istemcisi, baslik, hesap["id"], kat_market.id, 50_000, "2025-09-10")
    _islem_ekle(api_istemcisi, baslik, hesap["id"], kat_market.id, 30_000, "2025-12-15")
    _islem_ekle(api_istemcisi, baslik, hesap["id"], kat_maas.id, 250_000, "2026-02-01")
    _islem_ekle(api_istemcisi, baslik, hesap["id"], kat_market.id, 20_000, "2026-02-02")
    _islem_ekle(api_istemcisi, baslik, hesap["id"], kat_market.id, 15_000, "2026-02-02")
    _islem_ekle(api_istemcisi, baslik, hesap["id"], kat_market.id, 10_000, "2026-02-05")
    _islem_ekle(api_istemcisi, baslik, hesap["id"], kat_market.id, 40_000, "2026-03-01")  # aralık dışı

    yanit = api_istemcisi.get("/raporlar/grafikler?ay=2026-02&aySayisi=6", headers=baslik)
    assert yanit.status_code == 200
    veri = yanit.json()

    assert veri["ay"] == "2026-02"
    assert veri["aySayisi"] == 6
    assert veri["aylikTrend"] == [
        {"ay": "2025-09", "toplamGelirKurus": 200_000, "toplamGiderKurus": 50_000, "netKurus": 150_000},
        {"ay": "2025-10", "toplamGelirKurus": 0, "toplamGiderKurus": 0, "netKurus": 0},
        {"ay": "2025-11", "toplamGelirKurus": 0, "toplamGiderKurus": 0, "netKurus": 0},
        {"ay": "2025-12", "toplamGelirKurus": 0, "toplamGiderKurus": 30_000, "netKurus": -30_000},
        {"ay": "2026-01", "toplamGelirKurus": 0, "toplamGiderKurus": 0, "netKurus": 0},
        {"ay": "2026-02", "toplamGelirKurus": 250_000, "toplamGiderKurus": 45_000, "netKurus": 205_000},
    ]

    # 2026 Şubat 28 gün
    gunluk = veri["gunlukHarcamalar"]
    assert len(gunluk) == 28
    assert gunluk[0] == {"tarih": "2026-02-01", "gun": 1, "giderKurus": 0, "kumulatifGiderKurus": 0}
    assert gunluk[1] == {"tarih": "2026-02-02", "gun": 2, "giderKurus": 35_000, "kumulatifGiderKurus": 35_000}
    assert gunluk[4] == {"tarih": "2026-02-05", "gun": 5, "giderKurus": 10_000, "kumulatifGiderKurus": 45_000}
    assert gunluk[-1] == {"tarih": "2026-02-28", "gun": 28, "giderKurus": 0, "kumulatifGiderKurus": 45_000}


def test_grafik_raporu_eslendi_haric_ve_kullanici_izolasyonu(
    api_istemcisi: TestClient,
    api_oturumu: Session,
) -> None:
    """Eşlenen işlemler ve başka kullanıcının kayıtları grafik raporuna dahil edilmez."""
    kullanici_a_id, baslik_a = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "grafik_a")
    _, baslik_b = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "grafik_b")

    kat_market = Kategori(kullanici_id=None, ad="Market", tur="gider")
    api_oturumu.add(kat_market)
    api_oturumu.commit()

    hesap_a = _hesap_ac(api_istemcisi, baslik_a, "Hesap A")
    hesap_b = _hesap_ac(api_istemcisi, baslik_b, "Hesap B")

    normal = _islem_ekle(api_istemcisi, baslik_a, hesap_a["id"], kat_market.id, 12_000, "2026-11-03")
    eslenmis = _islem_ekle(api_istemcisi, baslik_a, hesap_a["id"], kat_market.id, 88_000, "2026-11-03")
    _islem_ekle(api_istemcisi, baslik_b, hesap_b["id"], kat_market.id, 99_000, "2026-11-03")

    # İkinci işlemi veritabanında eslendi=True olarak işaretle
    kayit = api_oturumu.get(Islem, eslenmis["id"])
    assert kayit is not None and kayit.kullanici_id == kullanici_a_id
    kayit.eslendi = True
    api_oturumu.commit()
    assert normal["id"] != eslenmis["id"]

    yanit = api_istemcisi.get("/raporlar/grafikler?ay=2026-11&aySayisi=2", headers=baslik_a)
    assert yanit.status_code == 200
    veri = yanit.json()

    assert veri["aylikTrend"][-1]["toplamGiderKurus"] == 12_000
    assert veri["gunlukHarcamalar"][2]["giderKurus"] == 12_000
    assert veri["gunlukHarcamalar"][-1]["kumulatifGiderKurus"] == 12_000


def test_grafik_raporu_dogrulama_ve_kimliksiz(api_istemcisi: TestClient) -> None:
    """Kimliksiz istek 401, geçersiz ay veya aySayisi 422 döndürür."""
    assert api_istemcisi.get("/raporlar/grafikler?ay=2026-11").status_code == 401

    _, baslik = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "grafik_val")
    assert api_istemcisi.get("/raporlar/grafikler?ay=2026-13", headers=baslik).status_code == 422
    assert api_istemcisi.get("/raporlar/grafikler?ay=2026-11&aySayisi=1", headers=baslik).status_code == 422
    assert api_istemcisi.get("/raporlar/grafikler?ay=2026-11&aySayisi=13", headers=baslik).status_code == 422
