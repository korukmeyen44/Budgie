from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modeller import Islem, Kategori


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
    acilis_kurus: int = 100_000,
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


def test_islem_ekleme_ve_bakiye_guncelleme_is_01(
    api_istemcisi: TestClient,
    api_oturumu: Session,
) -> None:
    """İŞ-01 & Z1: Varsayılan gelir ve özel gider işlemi eklenir; bakiye sunucuda 298.750 krş olur."""
    _, baslik_a = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "islem_a")

    varsayilan_gelir = Kategori(kullanici_id=None, ad="Maaş", tur="gelir")
    api_oturumu.add(varsayilan_gelir)
    api_oturumu.commit()

    hesap = _hesap_ac(api_istemcisi, baslik_a, "Maaş Hesabı", "banka", 100_000)
    ozel_gider = api_istemcisi.post(
        "/kategoriler",
        json={"ad": "Kahve", "tur": "gider"},
        headers=baslik_a,
    ).json()

    gelir_yaniti = api_istemcisi.post(
        "/islemler",
        json={
            "hesapId": hesap["id"],
            "kategoriId": varsayilan_gelir.id,
            "tutarKurus": 200_000,
            "tarih": "2026-11-01",
            "aciklama": "  Kasım maaşı  ",
        },
        headers=baslik_a,
    )
    assert gelir_yaniti.status_code == 201
    gelir_veri = gelir_yaniti.json()
    assert gelir_veri["tutarKurus"] == 200_000
    assert gelir_veri["tur"] == "gelir"
    assert gelir_veri["aciklama"] == "Kasım maaşı"

    gider_yaniti = api_istemcisi.post(
        "/islemler",
        json={
            "hesapId": hesap["id"],
            "kategoriId": ozel_gider["id"],
            "tutarKurus": 1_250,
            "tarih": "2026-11-02",
            "aciklama": "Filtre kahve",
        },
        headers=baslik_a,
    )
    assert gider_yaniti.status_code == 201
    assert gider_yaniti.json()["tur"] == "gider"

    liste = api_istemcisi.get("/islemler", headers=baslik_a)
    assert liste.status_code == 200
    assert liste.json()["toplam"] == 2
    assert [o["id"] for o in liste.json()["ogeler"]] == [
        gider_yaniti.json()["id"],
        gelir_veri["id"],
    ]

    hesap_detay = api_istemcisi.get(f"/hesaplar/{hesap['id']}", headers=baslik_a)
    assert hesap_detay.status_code == 200
    assert hesap_detay.json()["guncelKurus"] == 298_750


def test_islem_gecersiz_tutar_ve_tarih_422_is_03(
    api_istemcisi: TestClient,
    api_oturumu: Session,
) -> None:
    """İŞ-03 & Z3: Sıfır, negatif, kesirli/metin/bool tutar veya geçersiz tarih 422 döner."""
    _, baslik = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "islem_gecersiz")
    kategori = Kategori(kullanici_id=None, ad="Market", tur="gider")
    api_oturumu.add(kategori)
    api_oturumu.commit()

    hesap = _hesap_ac(api_istemcisi, baslik, "Cüzdan", "nakit", 50_000)

    gecersiz_govdeler = [
        {"hesapId": hesap["id"], "kategoriId": kategori.id, "tutarKurus": 0, "tarih": "2026-11-10"},
        {"hesapId": hesap["id"], "kategoriId": kategori.id, "tutarKurus": -100, "tarih": "2026-11-10"},
        {"hesapId": hesap["id"], "kategoriId": kategori.id, "tutarKurus": 12.5, "tarih": "2026-11-10"},
        {"hesapId": hesap["id"], "kategoriId": kategori.id, "tutarKurus": 12.0, "tarih": "2026-11-10"},
        {"hesapId": hesap["id"], "kategoriId": kategori.id, "tutarKurus": "1250", "tarih": "2026-11-10"},
        {"hesapId": hesap["id"], "kategoriId": kategori.id, "tutarKurus": True, "tarih": "2026-11-10"},
        {"hesapId": hesap["id"], "kategoriId": kategori.id, "tutarKurus": 1_000, "tarih": "2026-02-30"},
        {"hesapId": hesap["id"], "kategoriId": kategori.id, "tutarKurus": 1_000, "tarih": "23-11-2026"},
        {"hesapId": hesap["id"], "kategoriId": kategori.id, "tutarKurus": 1_000, "tarih": 12345},
    ]
    for govde in gecersiz_govdeler:
        yanit = api_istemcisi.post("/islemler", json=govde, headers=baslik)
        assert yanit.status_code == 422

    assert api_oturumu.scalar(select(func.count()).select_from(Islem)) == 0
    assert api_istemcisi.get(f"/hesaplar/{hesap['id']}", headers=baslik).json()["guncelKurus"] == 50_000


def test_islem_baska_kullanicinin_hesabi_veya_kategorisi_404_is_04(
    api_istemcisi: TestClient,
    api_oturumu: Session,
) -> None:
    """İŞ-04, Z3 ve Z5: Başkasının hesabına veya özel kategorisine işlem eklemek 404 döndürür."""
    _, baslik_a = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "erisim_a")
    _, baslik_b = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "erisim_b")

    ortak_kat = Kategori(kullanici_id=None, ad="Market", tur="gider")
    api_oturumu.add(ortak_kat)
    api_oturumu.commit()

    hesap_a = _hesap_ac(api_istemcisi, baslik_a, "A Hesabı", "banka", 50_000)
    hesap_b = _hesap_ac(api_istemcisi, baslik_b, "B Hesabı", "banka", 80_000)
    kat_b = api_istemcisi.post(
        "/kategoriler",
        json={"ad": "B Gizli Kategori", "tur": "gider"},
        headers=baslik_b,
    ).json()

    # A kullanıcısı B'nin hesabına işlem ekleyemez -> 404
    yabanci_hesap = api_istemcisi.post(
        "/islemler",
        json={
            "hesapId": hesap_b["id"],
            "kategoriId": ortak_kat.id,
            "tutarKurus": 2_000,
            "tarih": "2026-11-12",
            "aciklama": "Deneme",
        },
        headers=baslik_a,
    )
    assert yabanci_hesap.status_code == 404
    assert yabanci_hesap.json()["detail"] == "Hesap bulunamadı."

    # A kullanıcısı kendi hesabında B'nin özel kategorisini kullanamaz -> 404
    yabanci_kategori = api_istemcisi.post(
        "/islemler",
        json={
            "hesapId": hesap_a["id"],
            "kategoriId": kat_b["id"],
            "tutarKurus": 2_000,
            "tarih": "2026-11-12",
            "aciklama": "Deneme",
        },
        headers=baslik_a,
    )
    assert yabanci_kategori.status_code == 404
    assert yabanci_kategori.json()["detail"] == "Kategori bulunamadı."

    assert api_oturumu.scalar(select(func.count()).select_from(Islem)) == 0
    assert api_istemcisi.get(f"/hesaplar/{hesap_b['id']}", headers=baslik_b).json()["guncelKurus"] == 80_000


def test_islem_suzme_siralama_ve_sayfalama_is_05(
    api_istemcisi: TestClient,
    api_oturumu: Session,
) -> None:
    """İŞ-05 & Z4: Tarih aralığı, hesap, kategori, tür süzgeçleri ve sayfalama doğru çalışır."""
    _, baslik_a = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "suzgec_a")
    _, baslik_b = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "suzgec_b")

    kat_maas = Kategori(kullanici_id=None, ad="Maaş", tur="gelir")
    kat_market = Kategori(kullanici_id=None, ad="Market", tur="gider")
    kat_ulasim = Kategori(kullanici_id=None, ad="Ulaşım", tur="gider")
    api_oturumu.add_all([kat_maas, kat_market, kat_ulasim])
    api_oturumu.commit()

    hesap_1 = _hesap_ac(api_istemcisi, baslik_a, "Banka 1", "banka", 0)
    hesap_2 = _hesap_ac(api_istemcisi, baslik_a, "Nakit", "nakit", 0)
    hesap_b = _hesap_ac(api_istemcisi, baslik_b, "B Hesap", "banka", 0)

    kayitlar = [
        (hesap_1["id"], kat_maas.id, 300_000, "2026-11-01", "Maaş"),
        (hesap_1["id"], kat_market.id, 15_000, "2026-11-05", "Market 1"),
        (hesap_2["id"], kat_ulasim.id, 4_000, "2026-11-10", "Otobüs"),
        (hesap_1["id"], kat_market.id, 22_000, "2026-11-15", "Market 2"),
        (hesap_2["id"], kat_market.id, 8_000, "2026-11-20", "Market 3"),
    ]
    for h_id, k_id, tutar, tarih, aciklama in kayitlar:
        yanit = api_istemcisi.post(
            "/islemler",
            json={
                "hesapId": h_id,
                "kategoriId": k_id,
                "tutarKurus": tutar,
                "tarih": tarih,
                "aciklama": aciklama,
            },
            headers=baslik_a,
        )
        assert yanit.status_code == 201

    # B kullanıcısının verisi A'nın listesine veya sayımına karışmamalı
    assert (
        api_istemcisi.post(
            "/islemler",
            json={
                "hesapId": hesap_b["id"],
                "kategoriId": kat_market.id,
                "tutarKurus": 99_900,
                "tarih": "2026-11-15",
                "aciklama": "B işlemi",
            },
            headers=baslik_b,
        ).status_code
        == 201
    )

    # Sayfalama (boyut=2) ve tarih azalan sıralama
    sayfa_1 = api_istemcisi.get("/islemler?sayfa=1&boyut=2", headers=baslik_a)
    assert sayfa_1.status_code == 200
    veri_1 = sayfa_1.json()
    assert veri_1["toplam"] == 5
    assert veri_1["toplamSayfa"] == 3
    assert [o["aciklama"] for o in veri_1["ogeler"]] == ["Market 3", "Market 2"]

    sayfa_3 = api_istemcisi.get("/islemler?sayfa=3&boyut=2", headers=baslik_a)
    assert sayfa_3.status_code == 200
    assert [o["aciklama"] for o in sayfa_3.json()["ogeler"]] == ["Maaş"]

    # Tarih aralığı + hesap süzgeci
    suzulen = api_istemcisi.get(
        f"/islemler?baslangic=2026-11-05&bitis=2026-11-15&hesapId={hesap_1['id']}",
        headers=baslik_a,
    )
    assert suzulen.status_code == 200
    assert [o["aciklama"] for o in suzulen.json()["ogeler"]] == ["Market 2", "Market 1"]

    # Kategori + tür süzgeci
    ulasim_only = api_istemcisi.get(
        f"/islemler?kategoriId={kat_ulasim.id}&tur=gider",
        headers=baslik_a,
    )
    assert ulasim_only.status_code == 200
    assert [o["aciklama"] for o in ulasim_only.json()["ogeler"]] == ["Otobüs"]

    gelir_only = api_istemcisi.get("/islemler?tur=gelir", headers=baslik_a)
    assert gelir_only.status_code == 200
    assert [o["aciklama"] for o in gelir_only.json()["ogeler"]] == ["Maaş"]

    # Geçersiz tarih aralığı -> 422
    hatali_aralik = api_istemcisi.get(
        "/islemler?baslangic=2026-11-20&bitis=2026-11-01",
        headers=baslik_a,
    )
    assert hatali_aralik.status_code == 422


def test_baska_kullanicinin_islemine_erisim_404_is_06(
    api_istemcisi: TestClient,
    api_oturumu: Session,
) -> None:
    """İŞ-06 & Z5: Başkasının işlemine GET, PUT, DELETE ve yabancı hedefe PUT 404 döner."""
    _, baslik_a = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "koruma_a")
    _, baslik_b = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "koruma_b")

    kat = Kategori(kullanici_id=None, ad="Market", tur="gider")
    api_oturumu.add(kat)
    api_oturumu.commit()

    hesap_a = _hesap_ac(api_istemcisi, baslik_a, "A Banka", "banka", 50_000)
    hesap_b = _hesap_ac(api_istemcisi, baslik_b, "B Banka", "banka", 50_000)
    kat_b = api_istemcisi.post(
        "/kategoriler",
        json={"ad": "B Özel", "tur": "gider"},
        headers=baslik_b,
    ).json()

    islem_a = api_istemcisi.post(
        "/islemler",
        json={
            "hesapId": hesap_a["id"],
            "kategoriId": kat.id,
            "tutarKurus": 5_000,
            "tarih": "2026-11-10",
            "aciklama": "A işlemi",
        },
        headers=baslik_a,
    ).json()
    islem_b = api_istemcisi.post(
        "/islemler",
        json={
            "hesapId": hesap_b["id"],
            "kategoriId": kat.id,
            "tutarKurus": 10_000,
            "tarih": "2026-11-10",
            "aciklama": "B gizli işlem",
        },
        headers=baslik_b,
    ).json()

    for yanit in (
        api_istemcisi.get(f"/islemler/{islem_b['id']}", headers=baslik_a),
        api_istemcisi.put(
            f"/islemler/{islem_b['id']}",
            json={
                "hesapId": hesap_a["id"],
                "kategoriId": kat.id,
                "tutarKurus": 100,
                "tarih": "2026-11-11",
                "aciklama": "Değişti",
            },
            headers=baslik_a,
        ),
        api_istemcisi.delete(f"/islemler/{islem_b['id']}", headers=baslik_a),
        api_istemcisi.get("/islemler/99999", headers=baslik_a),
    ):
        assert yanit.status_code == 404
        assert yanit.json()["detail"] == "İşlem bulunamadı."

    # A kendi işlemini PUT ile B'nin hesabına veya B'nin kategorisine taşıyamaz
    assert (
        api_istemcisi.put(
            f"/islemler/{islem_a['id']}",
            json={
                "hesapId": hesap_b["id"],
                "kategoriId": kat.id,
                "tutarKurus": 5_000,
                "tarih": "2026-11-10",
                "aciklama": "Yabancı hesap",
            },
            headers=baslik_a,
        ).status_code
        == 404
    )
    assert (
        api_istemcisi.put(
            f"/islemler/{islem_a['id']}",
            json={
                "hesapId": hesap_a["id"],
                "kategoriId": kat_b["id"],
                "tutarKurus": 5_000,
                "tarih": "2026-11-10",
                "aciklama": "Yabancı kategori",
            },
            headers=baslik_a,
        ).status_code
        == 404
    )

    api_oturumu.expire_all()
    b_kaydi = api_oturumu.get(Islem, islem_b["id"])
    assert b_kaydi is not None
    assert b_kaydi.tutar_kurus == 10_000
    assert b_kaydi.aciklama == "B gizli işlem"


def test_islem_guncelleme_ve_silme_bakiye_tutarliligi(
    api_istemcisi: TestClient,
    api_oturumu: Session,
) -> None:
    """Sahibi işlemini güncellediğinde ve sildiğinde hesap güncel bakiyesi doğru değişir."""
    _, baslik = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "islem_duzenle")
    kat_gider = Kategori(kullanici_id=None, ad="Market", tur="gider")
    kat_gelir = Kategori(kullanici_id=None, ad="Ek Gelir", tur="gelir")
    api_oturumu.add_all([kat_gider, kat_gelir])
    api_oturumu.commit()

    hesap = _hesap_ac(api_istemcisi, baslik, "Cüzdan", "nakit", 100_000)
    olusan = api_istemcisi.post(
        "/islemler",
        json={
            "hesapId": hesap["id"],
            "kategoriId": kat_gider.id,
            "tutarKurus": 20_000,
            "tarih": "2026-11-05",
            "aciklama": "İlk harcama",
        },
        headers=baslik,
    ).json()
    assert api_istemcisi.get(f"/hesaplar/{hesap['id']}", headers=baslik).json()["guncelKurus"] == 80_000

    guncel = api_istemcisi.put(
        f"/islemler/{olusan['id']}",
        json={
            "hesapId": hesap["id"],
            "kategoriId": kat_gelir.id,
            "tutarKurus": 35_000,
            "tarih": "2026-11-06",
            "aciklama": "İade / ek gelir",
        },
        headers=baslik,
    )
    assert guncel.status_code == 200
    assert guncel.json()["tur"] == "gelir"
    assert api_istemcisi.get(f"/hesaplar/{hesap['id']}", headers=baslik).json()["guncelKurus"] == 135_000

    silme = api_istemcisi.delete(f"/islemler/{olusan['id']}", headers=baslik)
    assert silme.status_code == 204
    assert api_istemcisi.get(f"/islemler/{olusan['id']}", headers=baslik).status_code == 404
    assert api_istemcisi.get(f"/hesaplar/{hesap['id']}", headers=baslik).json()["guncelKurus"] == 100_000


def test_islem_uc_noktalari_kimliksiz_401(api_istemcisi: TestClient) -> None:
    """O2: Kimliksiz tüm işlem uç noktaları 401 döndürür."""
    assert api_istemcisi.get("/islemler").status_code == 401
    assert (
        api_istemcisi.post(
            "/islemler",
            json={
                "hesapId": 1,
                "kategoriId": 1,
                "tutarKurus": 100,
                "tarih": "2026-11-01",
                "aciklama": "",
            },
        ).status_code
        == 401
    )
    assert api_istemcisi.get("/islemler/1").status_code == 401
    assert (
        api_istemcisi.put(
            "/islemler/1",
            json={
                "hesapId": 1,
                "kategoriId": 1,
                "tutarKurus": 100,
                "tarih": "2026-11-01",
                "aciklama": "",
            },
        ).status_code
        == 401
    )
    assert api_istemcisi.delete("/islemler/1").status_code == 401
    assert api_istemcisi.get("/islemler/disa-aktar").status_code == 401
    assert (
        api_istemcisi.patch(
            "/islemler/1/eslesme",
            json={"eslendi": True, "tekrarlayanIslemId": None},
        ).status_code
        == 401
    )


def test_islemler_csv_disa_aktarma_e4(
    api_istemcisi: TestClient,
    api_oturumu: Session,
) -> None:
    """E4: CSV dışa aktarma sahiplik, süzgeç, Türkçe tutar biçimi ve formül korumasıyla text/csv döner."""
    import csv
    import io

    _, baslik_a = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "e4_a")
    _, baslik_b = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "e4_b")

    kat_market = Kategori(kullanici_id=None, ad="Market", tur="gider")
    kat_maas = Kategori(kullanici_id=None, ad="Maaş", tur="gelir")
    api_oturumu.add_all([kat_market, kat_maas])
    api_oturumu.commit()

    hesap_a1 = _hesap_ac(api_istemcisi, baslik_a, "Cüzdan", "nakit", 0)
    hesap_a2 = _hesap_ac(api_istemcisi, baslik_a, "Banka", "banka", 0)
    hesap_b = _hesap_ac(api_istemcisi, baslik_b, "B Hesap", "banka", 0)

    _islem_ekle(
        api_istemcisi,
        baslik_a,
        hesap_a1["id"],
        kat_market.id,
        12_550,
        "2026-11-10",
        "=SUM(A1:A2)",
    )
    _islem_ekle(
        api_istemcisi,
        baslik_a,
        hesap_a2["id"],
        kat_maas.id,
        300_000,
        "2026-11-01",
        "Kasım maaşı",
    )
    _islem_ekle(
        api_istemcisi,
        baslik_b,
        hesap_b["id"],
        kat_market.id,
        99_900,
        "2026-11-12",
        "B gizli harcama",
    )

    yanit = api_istemcisi.get("/islemler/disa-aktar", headers=baslik_a)
    assert yanit.status_code == 200
    assert yanit.headers["content-type"].startswith("text/csv")
    assert 'filename="budgie-islemler.csv"' in yanit.headers["content-disposition"]
    assert yanit.text.startswith("\ufeff")

    satirlar = list(csv.reader(io.StringIO(yanit.text.lstrip("\ufeff"))))
    assert satirlar == [
        ["tarih", "tur", "durum", "tutar", "kategori", "hesap", "aciklama"],
        ["2026-11-10", "gider", "normal", "125,50", "Market", "Cüzdan", "'=SUM(A1:A2)"],
        ["2026-11-01", "gelir", "normal", "3000,00", "Maaş", "Banka", "Kasım maaşı"],
    ]

    suzulu = api_istemcisi.get(
        f"/islemler/disa-aktar?baslangic=2026-11-05&bitis=2026-11-15&hesapId={hesap_a1['id']}&kategoriId={kat_market.id}&tur=gider",
        headers=baslik_a,
    )
    assert suzulu.status_code == 200
    suzulu_satirlar = list(csv.reader(io.StringIO(suzulu.text.lstrip("\ufeff"))))
    assert len(suzulu_satirlar) == 2
    assert suzulu_satirlar[1][3] == "125,50"

    bos = api_istemcisi.get("/islemler/disa-aktar?baslangic=2025-01-01&bitis=2025-01-31", headers=baslik_a)
    assert bos.status_code == 200
    bos_satirlar = list(csv.reader(io.StringIO(bos.text.lstrip("\ufeff"))))
    assert bos_satirlar == [["tarih", "tur", "durum", "tutar", "kategori", "hesap", "aciklama"]]

    gecersiz_aralik = api_istemcisi.get(
        "/islemler/disa-aktar?baslangic=2026-11-20&bitis=2026-11-10",
        headers=baslik_a,
    )
    assert gecersiz_aralik.status_code == 422


def test_islem_eslesme_durumu_degistirme_ve_hesaplamadan_haric_tutma(
    api_istemcisi: TestClient,
    api_oturumu: Session,
) -> None:
    """PATCH /islemler/{id}/eslesme bakiye, rapor, bütçe ve süzgeçleri anında günceller."""
    _, baslik_a = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "eslesme_a")
    _, baslik_b = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "eslesme_b")

    kat_gelir = Kategori(kullanici_id=None, ad="Kira", tur="gelir")
    kat_gider = Kategori(kullanici_id=None, ad="Market", tur="gider")
    api_oturumu.add_all([kat_gelir, kat_gider])
    api_oturumu.commit()

    hesap_a = _hesap_ac(api_istemcisi, baslik_a, "Banka A", "banka", 100_000)
    hesap_b = _hesap_ac(api_istemcisi, baslik_b, "Banka B", "banka", 0)

    kural_a = api_istemcisi.post(
        "/tekrarlayan-islemler",
        json={
            "hesapId": hesap_a["id"],
            "kategoriId": kat_gelir.id,
            "tutarKurus": 3_000_000,
            "gun": 1,
            "baslangicAyi": "2099-01",
            "aciklama": "Kira getirisi",
        },
        headers=baslik_a,
    ).json()
    kural_gider_a = api_istemcisi.post(
        "/tekrarlayan-islemler",
        json={
            "hesapId": hesap_a["id"],
            "kategoriId": kat_gider.id,
            "tutarKurus": 500_000,
            "gun": 5,
            "baslangicAyi": "2099-01",
            "aciklama": "Market paketi",
        },
        headers=baslik_a,
    ).json()
    kural_b = api_istemcisi.post(
        "/tekrarlayan-islemler",
        json={
            "hesapId": hesap_b["id"],
            "kategoriId": kat_gelir.id,
            "tutarKurus": 3_000_000,
            "gun": 1,
            "baslangicAyi": "2099-01",
            "aciklama": "B kira",
        },
        headers=baslik_b,
    ).json()

    islem = api_istemcisi.post(
        "/islemler",
        json={
            "hesapId": hesap_a["id"],
            "kategoriId": kat_gelir.id,
            "tutarKurus": 3_000_000,
            "tarih": "2026-11-10",
            "aciklama": "Banka kira transferi",
        },
        headers=baslik_a,
    ).json()

    # Başka kullanıcının işlemi veya kuralı -> 404
    assert (
        api_istemcisi.patch(
            f"/islemler/{islem['id']}/eslesme",
            json={"eslendi": True, "tekrarlayanIslemId": kural_a["id"]},
            headers=baslik_b,
        ).status_code
        == 404
    )
    assert (
        api_istemcisi.patch(
            f"/islemler/{islem['id']}/eslesme",
            json={"eslendi": True, "tekrarlayanIslemId": kural_b["id"]},
            headers=baslik_a,
        ).status_code
        == 404
    )

    # Farklı türde kural (gelir işlem <-> gider kural) -> 422
    assert (
        api_istemcisi.patch(
            f"/islemler/{islem['id']}/eslesme",
            json={"eslendi": True, "tekrarlayanIslemId": kural_gider_a["id"]},
            headers=baslik_a,
        ).status_code
        == 422
    )

    # Eşlendi olarak işaretle -> bakiye ve aylık rapordan düşer, listede görünür.
    esle = api_istemcisi.patch(
        f"/islemler/{islem['id']}/eslesme",
        json={"eslendi": True, "tekrarlayanIslemId": kural_a["id"]},
        headers=baslik_a,
    )
    assert esle.status_code == 200
    assert esle.json()["eslendi"] is True
    assert esle.json()["eslesenTekrarlayanId"] == kural_a["id"]
    assert esle.json()["eslesenTekrarlayanAd"] == "Kira getirisi"

    hesap_sonra = api_istemcisi.get(f"/hesaplar/{hesap_a['id']}", headers=baslik_a).json()
    assert hesap_sonra["guncelKurus"] == 100_000

    rapor_sonra = api_istemcisi.get("/raporlar/aylik?ay=2026-11", headers=baslik_a).json()
    assert rapor_sonra["toplamGelirKurus"] == 0
    assert rapor_sonra["islemSayisi"] == 0

    assert (
        api_istemcisi.get("/islemler?eslendi=true", headers=baslik_a).json()["toplam"] == 1
    )
    assert (
        api_istemcisi.get("/islemler?eslendi=false", headers=baslik_a).json()["toplam"] == 0
    )

    import csv
    import io

    csv_yanit = api_istemcisi.get("/islemler/disa-aktar?eslendi=true", headers=baslik_a)
    csv_satirlar = list(csv.reader(io.StringIO(csv_yanit.text.lstrip("\ufeff"))))
    assert csv_satirlar[1][2] == "eslendi"

    # Eşleşmeyi kaldır -> bakiye ve rapora geri döner.
    kaldir = api_istemcisi.patch(
        f"/islemler/{islem['id']}/eslesme",
        json={"eslendi": False, "tekrarlayanIslemId": None},
        headers=baslik_a,
    )
    assert kaldir.status_code == 200
    assert kaldir.json()["eslendi"] is False
    assert kaldir.json()["eslesenTekrarlayanId"] is None
    assert kaldir.json()["eslesenTekrarlayanAd"] is None

    assert (
        api_istemcisi.get(f"/hesaplar/{hesap_a['id']}", headers=baslik_a).json()["guncelKurus"]
        == 3_100_000
    )
    assert (
        api_istemcisi.get("/raporlar/aylik?ay=2026-11", headers=baslik_a).json()["toplamGelirKurus"]
        == 3_000_000
    )

    # Otomatik üretilen tekrarlayan işlem eşlendi olarak işaretlenemez -> 422
    uretim = api_istemcisi.post("/tekrarlayan-islemler/uret?ay=2099-01", headers=baslik_a).json()
    oto_islem_id = uretim["islemler"][0]["id"]
    assert (
        api_istemcisi.patch(
            f"/islemler/{oto_islem_id}/eslesme",
            json={"eslendi": True, "tekrarlayanIslemId": None},
            headers=baslik_a,
        ).status_code
        == 422
    )
