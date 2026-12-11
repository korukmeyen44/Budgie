import io
from datetime import datetime

from fastapi.testclient import TestClient
from openpyxl import Workbook
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modeller import IceAktarma, Islem, Kategori

VAKIFBANK_BASLIKLAR = [
    "HESAP NO",
    "FİŞ NO",
    "HAREKET TARIH",
    "İŞLEM TARİHİ",
    "KART NO",
    "İŞLEM",
    "TUTAR",
    "BAKİYE",
    "KANAL",
    "İŞLEM NO",
    "REFERANS",
    "HAVALE",
    "REF NO",
    "TCKN",
    "VKN",
    "B/A",
    "AÇIKLAMA",
]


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


def _varsayilan_kategorileri_ekle(oturum: Session) -> dict[str, int]:
    tanimlar = [
        ("Maaş", "gelir"),
        ("Burs", "gelir"),
        ("Ek Gelir", "gelir"),
        ("Market", "gider"),
        ("Yeme İçme", "gider"),
        ("Ulaşım", "gider"),
        ("Kira", "gider"),
        ("Fatura", "gider"),
        ("Sağlık", "gider"),
    ]
    kategoriler: dict[str, int] = {}
    for ad, tur in tanimlar:
        kat = Kategori(kullanici_id=None, ad=ad, tur=tur)
        oturum.add(kat)
        oturum.flush()
        kategoriler[ad] = kat.id
    oturum.commit()
    return kategoriler


def _sentetik_vakifbank_xlsx_uret(
    hareketler: list[tuple[object, object, str, object, str, str, str]],
) -> bytes:
    """Üst bilgi, başlık, sentetik hareketler ve yasal alt bilgi içeren VakıfBank .xlsx üretir."""
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "Sheet1"

    ws.append(["HESAP SAHİBİ", "DENİZ TEST", None, None, None, None, "TARİH VE SAAT", "02.11.2026 18:26"])
    ws.append(["VB MÜŞTERİ NO", "000000000001", None, None, None, None, "BAKİYE", "1.000,00 TL"])
    ws.append(["IBAN", "TR00 0001 5000 0000 0000 0000 01", None, None, None, None, "EK HESAP LİMİTİ", "0,00 TL"])
    ws.append(["HESAP TÜRÜ", "VADESİZ TL", None, None, None, None, "TARİH ARALIĞI", "01.01.2026 - 02.11.2026"])
    ws.append(["ŞUBE", "S00000 TEST ŞUBESİ", None, None, None, None, "RUMUZ", ""])
    ws.append([])
    ws.append(VAKIFBANK_BASLIKLAR)

    for hareket_tarih, islem_tarihi, islem_tipi, tutar, islem_no, ba, aciklama in hareketler:
        ws.append(
            [
                "00158000000000001",
                "0",
                hareket_tarih,
                islem_tarihi,
                "",
                islem_tipi,
                tutar,
                "1,000.00",
                "Mobil Bankacılık",
                islem_no,
                "",
                "",
                "",
                "00000000000",
                "0000000000",
                ba,
                aciklama,
            ]
        )

    ws.append([])
    ws.append([])
    ws.append(["Sicil Numarası: 000000"])
    ws.append(["Ticaret Unvanı: Örnek Banka A.Ş."])
    ws.append(["Ticari Merkez Adresi: Test Mahallesi 1/1"])
    ws.append(["İnternet Sitesi Adresi: www.ornekbanka.example"])

    tampon = io.BytesIO()
    wb.save(tampon)
    return tampon.getvalue()


def test_da_01_vakifbank_xlsx_ve_csv_ayri_profillere_aktarilir(
    api_istemcisi: TestClient,
    api_oturumu: Session,
) -> None:
    """DA-01: Maaş profiline .xlsx, Günlük profiline .csv yüklenir; işlemler izole kalır."""
    _, baslik = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "aktarim_da01")
    kategoriler = _varsayilan_kategorileri_ekle(api_oturumu)

    maas = _hesap_ac(api_istemcisi, baslik, "Maaş", "banka", 0)
    gunluk = _hesap_ac(api_istemcisi, baslik, "Günlük", "banka", 0)

    xlsx_bayt = _sentetik_vakifbank_xlsx_uret(
        [
            ("03.03.2026 09:45", "03.03.2026", "Gelen FAST Anlık Ödeme", "3,000.00", "2026010000000041", "A", "KYK burs ödemesi"),
            ("06.03.2026 11:59", "06.03.2026", "Banka Kartı Alışveriş", -223.98, "2026010000000043", "B", "A101 MARKET"),
        ]
    )
    csv_metin = (
        "Tarih;Tutar;Tür;Açıklama\n"
        "10.03.2026;450,00;gelir;Freelance ödeme\n"
        "12.03.2026;-75,50;gider;Kahve molası\n"
    ).encode("utf-8")

    maas_yanit = api_istemcisi.post(
        f"/hesaplar/{maas['id']}/dokumler",
        files={
            "dosya": (
                "vakifbank_maas.xlsx",
                xlsx_bayt,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        data={
            "gelirKategoriId": str(kategoriler["Ek Gelir"]),
            "giderKategoriId": str(kategoriler["Market"]),
            "otomatikEsle": "false",
        },
        headers=baslik,
    )
    assert maas_yanit.status_code == 201
    maas_veri = maas_yanit.json()
    assert maas_veri["bicim"] == "xlsx"
    assert maas_veri["sablon"] == "vakifbank"
    assert maas_veri["eklenenSayisi"] == 2
    assert maas_veri["atlananMukerrerSayisi"] == 0
    assert maas_veri["toplamGelirKurus"] == 300_000
    assert maas_veri["toplamGiderKurus"] == 22_398

    gunluk_yanit = api_istemcisi.post(
        f"/hesaplar/{gunluk['id']}/dokumler",
        files={"dosya": ("gunluk.csv", csv_metin, "text/csv")},
        data={
            "gelirKategoriId": str(kategoriler["Ek Gelir"]),
            "giderKategoriId": str(kategoriler["Yeme İçme"]),
            "otomatikEsle": "false",
        },
        headers=baslik,
    )
    assert gunluk_yanit.status_code == 201
    gunluk_veri = gunluk_yanit.json()
    assert gunluk_veri["bicim"] == "csv"
    assert gunluk_veri["sablon"] == "genel"
    assert gunluk_veri["eklenenSayisi"] == 2

    maas_islemler = api_istemcisi.get(
        f"/islemler?hesapId={maas['id']}",
        headers=baslik,
    ).json()["ogeler"]
    gunluk_islemler = api_istemcisi.get(
        f"/islemler?hesapId={gunluk['id']}",
        headers=baslik,
    ).json()["ogeler"]

    assert len(maas_islemler) == 2
    assert all(i["iceAktarmaId"] == maas_veri["aktarmaId"] for i in maas_islemler)
    assert {i["tutarKurus"] for i in maas_islemler} == {300_000, 22_398}

    assert len(gunluk_islemler) == 2
    assert all(i["iceAktarmaId"] == gunluk_veri["aktarmaId"] for i in gunluk_islemler)
    assert {i["tutarKurus"] for i in gunluk_islemler} == {45_000, 7_550}

    gecmis = api_istemcisi.get(f"/hesaplar/{maas['id']}/dokumler", headers=baslik)
    assert gecmis.status_code == 200
    assert len(gecmis.json()) == 1
    assert gecmis.json()[0]["dosyaAdi"] == "vakifbank_maas.xlsx"
    assert gecmis.json()[0]["islemSayisi"] == 2


def test_vakifbank_ozel_durumlari_ve_otomatik_kategori_esleme(
    api_istemcisi: TestClient,
    api_oturumu: Session,
) -> None:
    """Aynı İŞLEM NO paylaşan ana işlem + masraf korunur, Excel date ve kategori eşleme çalışır."""
    _, baslik = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "vakif_detay")
    kategoriler = _varsayilan_kategorileri_ekle(api_oturumu)
    banka = _hesap_ac(api_istemcisi, baslik, "Vadesiz TL", "banka", 0)

    xlsx_bayt = _sentetik_vakifbank_xlsx_uret(
        [
            # Aynı İŞLEM NO (2026010000000999) paylaşan ana FAST + Masraf Tahsilatı satırları
            (datetime(2026, 5, 10, 16, 52), datetime(2026, 5, 10), "FAST Anlık Ödeme", -200.00, "2026010000000999", "B", "Yurt kira paylaşımı"),
            (datetime(2026, 5, 10, 16, 52), datetime(2026, 5, 10), "Masraf Tahsilatı", "-8.37", "2026010000000999", "B", "FAST EFT ÜCRETİ TAHSİLİ"),
            # Otomatik eşleme örnekleri ve TR binlik/ondalık biçimi
            ("15.05.2026 10:00", "15.05.2026", "Gelen FAST Anlık Ödeme", "3.000,00", "2026010000001000", "A", "KYK burs ödemesi"),
            ("16.05.2026 12:15", "16.05.2026", "Banka Kartı Alışveriş", "-245,12", "2026010000001001", "B", "A101 MARKET"),
            ("17.05.2026 19:30", "17.05.2026", "Banka Kartı Alışveriş", "-180.11", "2026010000001002", "B", "YEMEKSEPETI"),
        ]
    )

    aktarma = api_istemcisi.post(
        f"/hesaplar/{banka['id']}/dokumler",
        files={"dosya": ("vakif_test.xlsx", xlsx_bayt, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        data={
            "gelirKategoriId": str(kategoriler["Ek Gelir"]),
            "giderKategoriId": str(kategoriler["Market"]),
            "otomatikEsle": "true",
        },
        headers=baslik,
    )
    assert aktarma.status_code == 201
    assert aktarma.json()["eklenenSayisi"] == 5

    islemler = api_istemcisi.get(
        f"/islemler?hesapId={banka['id']}",
        headers=baslik,
    ).json()["ogeler"]
    assert len(islemler) == 5

    kategori_haritasi = {i["tutarKurus"]: i["kategoriAd"] for i in islemler}
    assert kategori_haritasi[300_000] == "Burs"
    assert kategori_haritasi[24_512] == "Market"
    assert kategori_haritasi[18_011] == "Yeme İçme"
    assert kategori_haritasi[837] == "Fatura"


def test_da_02_bakiye_guncellemesi_yalnizca_hedef_hesabi_etkiler(
    api_istemcisi: TestClient,
    api_oturumu: Session,
) -> None:
    """DA-02: 25.000 krş giriş + 12.500 krş çıkış yalnızca Maaş bakiyesini 112.500 krş yapar."""
    _, baslik = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "bakiye_da02")
    kategoriler = _varsayilan_kategorileri_ekle(api_oturumu)

    maas = _hesap_ac(api_istemcisi, baslik, "Maaş", "banka", 100_000)
    gunluk = _hesap_ac(api_istemcisi, baslik, "Günlük", "banka", 100_000)

    csv_bayt = (
        "Tarih,Tutar,Açıklama\n"
        "2026-11-01,250.00,Prim ödemesi\n"
        "2026-11-02,-125.00,Market harcaması\n"
    ).encode("utf-8")

    yanit = api_istemcisi.post(
        f"/hesaplar/{maas['id']}/dokumler",
        files={"dosya": ("ekstre.csv", csv_bayt, "text/csv")},
        data={
            "gelirKategoriId": str(kategoriler["Ek Gelir"]),
            "giderKategoriId": str(kategoriler["Market"]),
        },
        headers=baslik,
    )
    assert yanit.status_code == 201
    assert yanit.json()["guncelHesapKurus"] == 112_500

    assert api_istemcisi.get(f"/hesaplar/{maas['id']}", headers=baslik).json()["guncelKurus"] == 112_500
    assert api_istemcisi.get(f"/hesaplar/{gunluk['id']}", headers=baslik).json()["guncelKurus"] == 100_000


def test_da_03_gecersiz_dosya_ve_atomik_satir_hatalari_422(
    api_istemcisi: TestClient,
    api_oturumu: Session,
) -> None:
    """DA-03: Desteklenmeyen tür, boş/bozuk dosya ve atomik satır hatası 422 döner."""
    _, baslik = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "hatali_da03")
    kategoriler = _varsayilan_kategorileri_ekle(api_oturumu)
    banka = _hesap_ac(api_istemcisi, baslik, "Banka", "banka", 50_000)

    karisik_csv = (
        "Tarih;Tutar;Açıklama\n"
        "10.11.2026;100,00;Geçerli satır\n"
        "31.02.2026;-50,00;Bozuk tarihli satır\n"
    ).encode("utf-8")

    celiskili_vakifbank = _sentetik_vakifbank_xlsx_uret(
        [("03.03.2026 09:45", "03.03.2026", "Hatalı Yön", 100.00, "202601", "B", "Pozitif tutar B olamaz")]
    )

    denemeler = [
        ("ekstre.pdf", b"%PDF-1.4 sahte", "application/pdf"),
        ("bos.csv", b"", "text/csv"),
        ("bozuk.xlsx", b"gecersiz-zip-icerigi", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
        ("karisik.csv", karisik_csv, "text/csv"),
        ("celiskili.xlsx", celiskili_vakifbank, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
    ]

    for dosya_adi, icerik, tur in denemeler:
        yanit = api_istemcisi.post(
            f"/hesaplar/{banka['id']}/dokumler",
            files={"dosya": (dosya_adi, icerik, tur)},
            data={
                "gelirKategoriId": str(kategoriler["Ek Gelir"]),
                "giderKategoriId": str(kategoriler["Market"]),
            },
            headers=baslik,
        )
        assert yanit.status_code == 422

    assert api_oturumu.scalar(select(func.count()).select_from(Islem)) == 0
    assert api_oturumu.scalar(select(func.count()).select_from(IceAktarma)) == 0
    assert api_istemcisi.get(f"/hesaplar/{banka['id']}", headers=baslik).json()["guncelKurus"] == 50_000


def test_da_04_baska_kullanicinin_profiline_erisim_404_ve_kimliksiz_401(
    api_istemcisi: TestClient,
    api_oturumu: Session,
) -> None:
    """DA-04 & Z5: Başkasının profiline yükleme/önizleme/listeleme 404, kimliksiz 401 döner."""
    _, baslik_a = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "da04_a")
    _, baslik_b = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "da04_b")
    kategoriler = _varsayilan_kategorileri_ekle(api_oturumu)
    hesap_b = _hesap_ac(api_istemcisi, baslik_b, "B Bankası", "banka", 10_000)

    csv_bayt = b"Tarih,Tutar,Aciklama\n2026-11-01,100.00,Test\n"

    assert api_istemcisi.get(f"/hesaplar/{hesap_b['id']}/dokumler").status_code == 401
    assert (
        api_istemcisi.post(
            f"/hesaplar/{hesap_b['id']}/dokumler",
            files={"dosya": ("t.csv", csv_bayt, "text/csv")},
        ).status_code
        == 401
    )

    assert api_istemcisi.get(f"/hesaplar/{hesap_b['id']}/dokumler", headers=baslik_a).status_code == 404
    for yol in (f"/hesaplar/{hesap_b['id']}/dokumler/onizle", f"/hesaplar/{hesap_b['id']}/dokumler"):
        yanit = api_istemcisi.post(
            yol,
            files={"dosya": ("t.csv", csv_bayt, "text/csv")},
            data={
                "gelirKategoriId": str(kategoriler["Ek Gelir"]),
                "giderKategoriId": str(kategoriler["Market"]),
            },
            headers=baslik_a,
        )
        assert yanit.status_code == 404

    assert api_oturumu.scalar(select(func.count()).select_from(Islem)) == 0


def test_da_05_nakit_ve_kredi_hesabina_yukleme_422(
    api_istemcisi: TestClient,
    api_oturumu: Session,
) -> None:
    """DA-05: Nakit veya kredi hesabına döküm önizleme/aktarma 422 döndürür."""
    _, baslik = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "da05_hedef")
    kategoriler = _varsayilan_kategorileri_ekle(api_oturumu)

    nakit = _hesap_ac(api_istemcisi, baslik, "Cüzdan", "nakit", 10_000)
    kredi = _hesap_ac(api_istemcisi, baslik, "Kredi Kartı", "kredi", 0)
    csv_bayt = b"Tarih,Tutar,Aciklama\n2026-11-01,-50.00,Deneme\n"

    for hesap in (nakit, kredi):
        for yol in (f"/hesaplar/{hesap['id']}/dokumler/onizle", f"/hesaplar/{hesap['id']}/dokumler"):
            yanit = api_istemcisi.post(
                yol,
                files={"dosya": ("t.csv", csv_bayt, "text/csv")},
                data={"giderKategoriId": str(kategoriler["Market"])},
                headers=baslik,
            )
            assert yanit.status_code == 422

    assert api_oturumu.scalar(select(func.count()).select_from(Islem)) == 0


def test_ayni_dosya_409_ortusen_dokum_ve_hesap_silme_204(
    api_istemcisi: TestClient,
    api_oturumu: Session,
) -> None:
    """Aynı dosya 409 döner; örtüşen dosyada mükerrerler atlanır; hesap silme 204 ile temizler."""
    _, baslik = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "mukerrer_kullanici")
    kategoriler = _varsayilan_kategorileri_ekle(api_oturumu)
    banka = _hesap_ac(api_istemcisi, baslik, "Banka", "banka", 10_000)

    ilk_csv = (
        "Tarih;Tutar;Açıklama\n"
        "01.11.2026;100,00;İlk giriş\n"
        "02.11.2026;-20,00;İlk çıkış\n"
    ).encode("utf-8")

    ilk = api_istemcisi.post(
        f"/hesaplar/{banka['id']}/dokumler",
        files={"dosya": ("kasim_1.csv", ilk_csv, "text/csv")},
        data={
            "gelirKategoriId": str(kategoriler["Ek Gelir"]),
            "giderKategoriId": str(kategoriler["Market"]),
        },
        headers=baslik,
    )
    assert ilk.status_code == 201
    assert ilk.json()["eklenenSayisi"] == 2

    # Birebir aynı dosya -> 409
    tekrar = api_istemcisi.post(
        f"/hesaplar/{banka['id']}/dokumler",
        files={"dosya": ("kasim_1_kopya.csv", ilk_csv, "text/csv")},
        data={
            "gelirKategoriId": str(kategoriler["Ek Gelir"]),
            "giderKategoriId": str(kategoriler["Market"]),
        },
        headers=baslik,
    )
    assert tekrar.status_code == 409

    # Örtüşen tarih aralıklı ikinci dosya: ilk 2 satır mükerrer atlanır, 3. satır eklenir
    ikinci_csv = (
        "Tarih;Tutar;Açıklama\n"
        "01.11.2026;100,00;İlk giriş\n"
        "02.11.2026;-20,00;İlk çıkış\n"
        "05.11.2026;-30,00;Yeni harcama\n"
    ).encode("utf-8")
    ortusen = api_istemcisi.post(
        f"/hesaplar/{banka['id']}/dokumler",
        files={"dosya": ("kasim_2.csv", ikinci_csv, "text/csv")},
        data={
            "gelirKategoriId": str(kategoriler["Ek Gelir"]),
            "giderKategoriId": str(kategoriler["Market"]),
        },
        headers=baslik,
    )
    assert ortusen.status_code == 201
    ortusen_veri = ortusen.json()
    assert ortusen_veri["eklenenSayisi"] == 1
    assert ortusen_veri["atlananMukerrerSayisi"] == 2
    assert ortusen_veri["guncelHesapKurus"] == 15_000

    # Aktarımlı banka hesabı silindiğinde bağlı işlemler ve aktarım kayıtları temizlenir
    silme = api_istemcisi.delete(f"/hesaplar/{banka['id']}", headers=baslik)
    assert silme.status_code == 204
    assert api_oturumu.scalar(select(func.count()).select_from(Islem)) == 0
    assert api_oturumu.scalar(select(func.count()).select_from(IceAktarma)) == 0


def test_onizleme_veritabanini_degistirmez(
    api_istemcisi: TestClient,
    api_oturumu: Session,
) -> None:
    """Önizleme uç noktası kalıcı işlem veya aktarım kaydı oluşturmadan özet döner."""
    _, baslik = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "onizle_kullanici")
    kategoriler = _varsayilan_kategorileri_ekle(api_oturumu)
    banka = _hesap_ac(api_istemcisi, baslik, "Banka", "banka", 25_000)

    csv_bayt = (
        "Tarih,Tutar,Açıklama\n"
        "2026-11-10,500.00,KYK burs ödemesi\n"
        "2026-11-11,-45.25,A101 MARKET\n"
    ).encode("utf-8")

    onizleme = api_istemcisi.post(
        f"/hesaplar/{banka['id']}/dokumler/onizle",
        files={"dosya": ("onizle.csv", csv_bayt, "text/csv")},
        data={
            "gelirKategoriId": str(kategoriler["Ek Gelir"]),
            "giderKategoriId": str(kategoriler["Market"]),
            "otomatikEsle": "true",
        },
        headers=baslik,
    )
    assert onizleme.status_code == 200
    veri = onizleme.json()
    assert veri["toplamSatir"] == 2
    assert veri["yeniSatirSayisi"] == 2
    assert veri["atlananMukerrerSayisi"] == 0
    assert veri["toplamGelirKurus"] == 50_000
    assert veri["toplamGiderKurus"] == 4_525
    assert [s["kategoriAd"] for s in veri["satirlar"]] == ["Burs", "Market"]

    assert api_oturumu.scalar(select(func.count()).select_from(Islem)) == 0
    assert api_oturumu.scalar(select(func.count()).select_from(IceAktarma)) == 0
