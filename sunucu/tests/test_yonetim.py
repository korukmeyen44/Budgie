from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.guvenlik import sifre_ozetle
from app.modeller import Kategori, Kullanici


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


def _yonetici_olustur_ve_belirtec_al(
    istemci: TestClient,
    oturum: Session,
    kullanici_adi: str = "yonetici_test",
    sifre: str = "Yonetici123!",
) -> dict[str, str]:
    yonetici = Kullanici(
        kullanici_adi=kullanici_adi,
        sifre_ozeti=sifre_ozetle(sifre),
        rol="yonetici",
    )
    oturum.add(yonetici)
    oturum.commit()

    giris = istemci.post(
        "/auth/token",
        data={"username": kullanici_adi, "password": sifre},
    )
    assert giris.status_code == 200
    return {"Authorization": f"Bearer {giris.json()['access_token']}"}


def test_yonetim_uc_noktalari_kimliksiz_401_ve_normal_kullanici_403(
    api_istemcisi: TestClient,
) -> None:
    """O2: Yönetici uç noktaları kimliksiz 401, normal kullanıcıyla 403 döndürür."""
    _, kullanici_baslik = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "normal_uye")

    istekler = [
        ("GET", "/yonetim/ozet", None),
        ("GET", "/yonetim/kategoriler", None),
        ("POST", "/yonetim/kategoriler", {"ad": "Yeni", "tur": "gider"}),
        ("PUT", "/yonetim/kategoriler/1", {"ad": "Güncel", "tur": "gider"}),
        ("DELETE", "/yonetim/kategoriler/1", None),
    ]

    for metot, yol, govde in istekler:
        kimliksiz = api_istemcisi.request(metot, yol, json=govde)
        assert kimliksiz.status_code == 401

        yetkisiz = api_istemcisi.request(metot, yol, json=govde, headers=kullanici_baslik)
        assert yetkisiz.status_code == 403


def test_yonetim_ozet_anonim_metrikler_ve_kisisel_veri_gizliligi(
    api_istemcisi: TestClient,
    api_oturumu: Session,
) -> None:
    """Yönetici özeti doğru anonim sayıları döndürür ve hiçbir kişisel kayıt/tutar içermez."""
    yonetici_baslik = _yonetici_olustur_ve_belirtec_al(api_istemcisi, api_oturumu)
    _, baslik_a = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "gizli_kullanici_ali")
    _, baslik_b = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "gizli_kullanici_ayse")

    kat_market = api_istemcisi.post(
        "/yonetim/kategoriler",
        json={"ad": "Market", "tur": "gider"},
        headers=yonetici_baslik,
    ).json()
    kat_maas = api_istemcisi.post(
        "/yonetim/kategoriler",
        json={"ad": "Maaş", "tur": "gelir"},
        headers=yonetici_baslik,
    ).json()

    api_istemcisi.post(
        "/kategoriler",
        json={"ad": "Özel Hobi", "tur": "gider"},
        headers=baslik_a,
    )

    banka_a = api_istemcisi.post(
        "/hesaplar",
        json={"ad": "Gizli Banka Hesabım", "tur": "banka", "acilisKurus": 123_456},
        headers=baslik_a,
    ).json()
    nakit_a = api_istemcisi.post(
        "/hesaplar",
        json={"ad": "Cüzdanım", "tur": "nakit", "acilisKurus": 0},
        headers=baslik_a,
    ).json()
    api_istemcisi.post(
        "/hesaplar",
        json={"ad": "B Kredi Kartı", "tur": "kredi", "acilisKurus": -45_000},
        headers=baslik_b,
    )

    api_istemcisi.post(
        "/islemler",
        json={
            "hesapId": nakit_a["id"],
            "kategoriId": kat_market["id"],
            "tutarKurus": 77_889,
            "tarih": "2026-11-10",
            "aciklama": "Çok gizli market açıklaması",
        },
        headers=baslik_a,
    )
    api_istemcisi.post(
        "/butceler",
        json={"kategoriId": kat_market["id"], "ay": "2026-11", "sinirKurus": 250_000},
        headers=baslik_a,
    )

    csv_bayt = b"Tarih;Tutar;Aciklama\n11.11.2026;500,00;Gizli maas yatisi\n"
    assert (
        api_istemcisi.post(
            f"/hesaplar/{banka_a['id']}/dokumler",
            files={"dosya": ("gizli.csv", csv_bayt, "text/csv")},
            data={
                "gelirKategoriId": str(kat_maas["id"]),
                "giderKategoriId": str(kat_market["id"]),
            },
            headers=baslik_a,
        ).status_code
        == 201
    )

    ozet = api_istemcisi.get("/yonetim/ozet", headers=yonetici_baslik)
    assert ozet.status_code == 200
    assert ozet.json() == {
        "toplamKullanici": 3,
        "normalKullaniciSayisi": 2,
        "yoneticiSayisi": 1,
        "varsayilanKategoriSayisi": 2,
        "ozelKategoriSayisi": 1,
        "toplamHesap": 3,
        "bankaHesapSayisi": 1,
        "nakitHesapSayisi": 1,
        "krediHesapSayisi": 1,
        "toplamIslem": 2,
        "toplamButce": 1,
        "toplamIceAktarma": 1,
    }

    ham_metin = ozet.text
    for hassas in (
        "gizli_kullanici_ali",
        "Gizli Banka Hesabım",
        "Çok gizli market açıklaması",
        "77889",
        "123456",
        "250000",
    ):
        assert hassas not in ham_metin


def test_yonetim_varsayilan_kategori_ekleme_guncelleme_ve_yinelenen_409(
    api_istemcisi: TestClient,
    api_oturumu: Session,
) -> None:
    """Yönetici varsayılan kategori ekler, günceller; yinelenen 409 döner; özeller görünmez."""
    yonetici_baslik = _yonetici_olustur_ve_belirtec_al(api_istemcisi, api_oturumu)
    _, kullanici_baslik = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "uye_kat")

    api_istemcisi.post(
        "/kategoriler",
        json={"ad": "Kullanıcı Özeli", "tur": "gider"},
        headers=kullanici_baslik,
    )

    olusan = api_istemcisi.post(
        "/yonetim/kategoriler",
        json={"ad": "Eğitim", "tur": "gider"},
        headers=yonetici_baslik,
    )
    assert olusan.status_code == 201
    veri = olusan.json()
    assert veri["ad"] == "Eğitim"
    assert veri["tur"] == "gider"
    assert veri["silinebilir"] is True

    # Normal kullanıcı varsayılan kategoriyi görür
    kullanici_katlari = api_istemcisi.get("/kategoriler", headers=kullanici_baslik).json()
    assert any(k["ad"] == "Eğitim" and k["varsayilan"] is True for k in kullanici_katlari)

    # Yönetici listesinde kullanıcının özel kategorisi yer almaz
    yonetim_listesi = api_istemcisi.get("/yonetim/kategoriler", headers=yonetici_baslik).json()
    assert [k["ad"] for k in yonetim_listesi] == ["Eğitim"]

    # Aynı ad (büyük/küçük harf duyarsız) + aynı tür -> 409
    yinelenen = api_istemcisi.post(
        "/yonetim/kategoriler",
        json={"ad": "eğitim", "tur": "gider"},
        headers=yonetici_baslik,
    )
    assert yinelenen.status_code == 409

    # Kullanılmayan kategorinin adı ve türü güncellenebilir
    guncel = api_istemcisi.put(
        f"/yonetim/kategoriler/{veri['id']}",
        json={"ad": "Burs ve Eğitim", "tur": "gelir"},
        headers=yonetici_baslik,
    )
    assert guncel.status_code == 200
    assert guncel.json()["ad"] == "Burs ve Eğitim"
    assert guncel.json()["tur"] == "gelir"


def test_yonetim_kullanilan_kategori_turu_ve_silme_409(
    api_istemcisi: TestClient,
    api_oturumu: Session,
) -> None:
    """Kullanılan varsayılan kategoride ad değişir, tür değişimi ve silme 409 döner."""
    yonetici_baslik = _yonetici_olustur_ve_belirtec_al(api_istemcisi, api_oturumu)
    _, kullanici_baslik = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "uye_kullanim")

    kullanilan = api_istemcisi.post(
        "/yonetim/kategoriler",
        json={"ad": "Market", "tur": "gider"},
        headers=yonetici_baslik,
    ).json()
    bos = api_istemcisi.post(
        "/yonetim/kategoriler",
        json={"ad": "Geçici", "tur": "gider"},
        headers=yonetici_baslik,
    ).json()

    hesap = api_istemcisi.post(
        "/hesaplar",
        json={"ad": "Cüzdan", "tur": "nakit", "acilisKurus": 50_000},
        headers=kullanici_baslik,
    ).json()
    api_istemcisi.post(
        "/islemler",
        json={
            "hesapId": hesap["id"],
            "kategoriId": kullanilan["id"],
            "tutarKurus": 5_000,
            "tarih": "2026-11-05",
            "aciklama": "Alışveriş",
        },
        headers=kullanici_baslik,
    )

    # Ad güncellemesi başarılı
    ad_guncel = api_istemcisi.put(
        f"/yonetim/kategoriler/{kullanilan['id']}",
        json={"ad": "Süpermarket", "tur": "gider"},
        headers=yonetici_baslik,
    )
    assert ad_guncel.status_code == 200
    assert ad_guncel.json()["islemSayisi"] == 1
    assert ad_guncel.json()["silinebilir"] is False

    # Tür değiştirme -> 409
    tur_degisimi = api_istemcisi.put(
        f"/yonetim/kategoriler/{kullanilan['id']}",
        json={"ad": "Süpermarket", "tur": "gelir"},
        headers=yonetici_baslik,
    )
    assert tur_degisimi.status_code == 409

    # Kullanılan kategoriyi silme -> 409
    assert (
        api_istemcisi.delete(
            f"/yonetim/kategoriler/{kullanilan['id']}",
            headers=yonetici_baslik,
        ).status_code
        == 409
    )

    # Kullanılmayan varsayılan kategori silinebilir -> 204
    assert (
        api_istemcisi.delete(
            f"/yonetim/kategoriler/{bos['id']}",
            headers=yonetici_baslik,
        ).status_code
        == 204
    )


def test_yonetim_ozel_kategoriye_erisim_404(
    api_istemcisi: TestClient,
    api_oturumu: Session,
) -> None:
    """Yönetici kullanıcının özel kategorisini yönetim uç noktalarından değiştiremez veya silemez."""
    yonetici_baslik = _yonetici_olustur_ve_belirtec_al(api_istemcisi, api_oturumu)
    _, kullanici_baslik = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "ozel_sahip")

    ozel = api_istemcisi.post(
        "/kategoriler",
        json={"ad": "Kişisel Kategori", "tur": "gider"},
        headers=kullanici_baslik,
    ).json()

    assert (
        api_istemcisi.put(
            f"/yonetim/kategoriler/{ozel['id']}",
            json={"ad": "Değişti", "tur": "gider"},
            headers=yonetici_baslik,
        ).status_code
        == 404
    )
    assert (
        api_istemcisi.delete(
            f"/yonetim/kategoriler/{ozel['id']}",
            headers=yonetici_baslik,
        ).status_code
        == 404
    )

    api_oturumu.expire_all()
    kayit = api_oturumu.get(Kategori, ozel["id"])
    assert kayit is not None
    assert kayit.ad == "Kişisel Kategori"


def test_yonetim_tekrarlayan_kuralda_kullanilan_kategori_korumasi(
    api_istemcisi: TestClient,
    api_oturumu: Session,
) -> None:
    """Sadece tekrarlayan kuralda kullanılan varsayılan kategori silinemez ve türü değiştirilemez."""
    yonetici_baslik = _yonetici_olustur_ve_belirtec_al(api_istemcisi, api_oturumu)
    _, kullanici_baslik = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "tekrar_kul_kat")

    kat = api_istemcisi.post(
        "/yonetim/kategoriler",
        json={"ad": "Abonelik", "tur": "gider"},
        headers=yonetici_baslik,
    ).json()

    hesap = api_istemcisi.post(
        "/hesaplar",
        json={"ad": "Banka", "tur": "banka", "acilisKurus": 0},
        headers=kullanici_baslik,
    ).json()
    kural = api_istemcisi.post(
        "/tekrarlayan-islemler",
        json={
            "hesapId": hesap["id"],
            "kategoriId": kat["id"],
            "tutarKurus": 19_900,
            "gun": 15,
            "baslangicAyi": "2099-01",
            "aciklama": "Müzik",
        },
        headers=kullanici_baslik,
    )
    assert kural.status_code == 201

    liste = api_istemcisi.get("/yonetim/kategoriler", headers=yonetici_baslik)
    assert liste.status_code == 200
    satir = next(k for k in liste.json() if k["id"] == kat["id"])
    assert satir["islemSayisi"] == 0
    assert satir["butceSayisi"] == 0
    assert satir["tekrarlayanSayisi"] == 1
    assert satir["silinebilir"] is False

    # Tür değişimi -> 409
    assert (
        api_istemcisi.put(
            f"/yonetim/kategoriler/{kat['id']}",
            json={"ad": "Abonelik", "tur": "gelir"},
            headers=yonetici_baslik,
        ).status_code
        == 409
    )

    # Silme -> 409
    assert (
        api_istemcisi.delete(
            f"/yonetim/kategoriler/{kat['id']}",
            headers=yonetici_baslik,
        ).status_code
        == 409
    )
