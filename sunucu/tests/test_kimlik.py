from typing import Annotated

import jwt
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ayarlar import ayarlar
from app.guvenlik import erisim_belirteci_olustur, rol_gerektir, sifre_dogrula, sifre_ozetle
from app.modeller import Kullanici
from app.veritabani import veritabani_oturumu


def test_kayit_basarili_bcrypt_ve_sifre_gizli(
    api_istemcisi: TestClient,
    api_oturumu: Session,
) -> None:
    """KG-01: Kayıt 201 döner, rol 'kullanici' olur, şifre bcrypt özetlenir ve yanıtta gizlenir."""
    yanit = api_istemcisi.post(
        "/auth/kayit",
        json={"kullaniciAdi": "zeynep", "sifre": "GizliSifre123!"},
    )
    assert yanit.status_code == 201
    veri = yanit.json()

    assert isinstance(veri["id"], int)
    assert veri["kullaniciAdi"] == "zeynep"
    assert veri["rol"] == "kullanici"
    assert "sifre" not in veri
    assert "sifreOzeti" not in veri
    assert "sifre_ozeti" not in veri

    kayit = api_oturumu.scalar(select(Kullanici).where(Kullanici.kullanici_adi == "zeynep"))
    assert kayit is not None
    assert kayit.sifre_ozeti.startswith("$2")
    assert kayit.sifre_ozeti != "GizliSifre123!"
    assert sifre_dogrula("GizliSifre123!", kayit.sifre_ozeti) is True


def test_giris_ve_korumali_uc_nokta(api_istemcisi: TestClient) -> None:
    """KG-02: Form-encoded OAuth2 girişi 200 ve belirteç döner; belirteç /auth/ben'i açar."""
    kayit = api_istemcisi.post(
        "/auth/kayit",
        json={"kullaniciAdi": "ahmet", "sifre": "Parola123!"},
    )
    assert kayit.status_code == 201

    giris = api_istemcisi.post(
        "/auth/token",
        data={"username": "ahmet", "password": "Parola123!"},
    )
    assert giris.status_code == 200
    token_verisi = giris.json()
    assert token_verisi["token_type"] == "bearer"
    assert isinstance(token_verisi["access_token"], str)
    assert len(token_verisi["access_token"]) > 20

    ben = api_istemcisi.get(
        "/auth/ben",
        headers={"Authorization": f"Bearer {token_verisi['access_token']}"},
    )
    assert ben.status_code == 200
    assert ben.json() == {
        "id": kayit.json()["id"],
        "kullaniciAdi": "ahmet",
        "rol": "kullanici",
    }


def test_hatali_giris_401(api_istemcisi: TestClient) -> None:
    """KG-04: Yanlış şifre, olmayan kullanıcı ve 72 baytı aşan şifre girişi 401 döndürür."""
    api_istemcisi.post(
        "/auth/kayit",
        json={"kullaniciAdi": "mehmet", "sifre": "DogruSifre1"},
    )

    denemeler = [
        {"username": "mehmet", "password": "YanlisSifre1"},
        {"username": "olmayan_kisi", "password": "DogruSifre1"},
        {"username": "mehmet", "password": "a" * 80},
    ]
    for form in denemeler:
        yanit = api_istemcisi.post("/auth/token", data=form)
        assert yanit.status_code == 401
        assert "access_token" not in yanit.json()


def test_yinelenen_kullanici_409_ve_gecersiz_kayit_422(
    api_istemcisi: TestClient,
    api_oturumu: Session,
) -> None:
    """KG-05: Yinelenen kullanıcı adı 409, eksik veya geçersiz kayıt verisi 422 döndürür."""
    ilk = api_istemcisi.post(
        "/auth/kayit",
        json={"kullaniciAdi": "elif", "sifre": "Sifre1234"},
    )
    assert ilk.status_code == 201

    yinelenen = api_istemcisi.post(
        "/auth/kayit",
        json={"kullaniciAdi": "elif", "sifre": "BaskaSifre1"},
    )
    assert yinelenen.status_code == 409

    sayi = api_oturumu.scalar(
        select(func.count()).select_from(Kullanici).where(Kullanici.kullanici_adi == "elif")
    )
    assert sayi == 1

    gecersiz_girdiler = [
        {},
        {"kullaniciAdi": "elif"},
        {"kullaniciAdi": "ab", "sifre": "Sifre1234"},
        {"kullaniciAdi": "bosluk lu", "sifre": "Sifre1234"},
        {"kullaniciAdi": "yeni_kisi", "sifre": "12345"},
        {"kullaniciAdi": "yeni_kisi", "sifre": "ü" * 40},
    ]
    for govde in gecersiz_girdiler:
        yanit = api_istemcisi.post("/auth/kayit", json=govde)
        assert yanit.status_code == 422


def test_korumali_uc_nokta_belirtecsiz_gecersiz_ve_suresi_dolmus_401(
    api_istemcisi: TestClient,
    api_oturumu: Session,
) -> None:
    """KG-06: Belirteçsiz, bozuk, yanlış imzalı, süresi dolmuş ve silinmiş kullanıcı belirteci 401 döner."""
    kayit = api_istemcisi.post(
        "/auth/kayit",
        json={"kullaniciAdi": "deniz", "sifre": "Sifre1234"},
    )
    assert kayit.status_code == 201
    kullanici_id = kayit.json()["id"]

    # Belirteçsiz istek
    assert api_istemcisi.get("/auth/ben").status_code == 401

    # Bozuk belirteç
    assert (
        api_istemcisi.get(
            "/auth/ben",
            headers={"Authorization": "Bearer bozuk.belirtec.degeri"},
        ).status_code
        == 401
    )

    # Farklı anahtarla imzalanmış belirteç
    yanlis_imza = jwt.encode(
        {"sub": str(kullanici_id), "rol": "kullanici"},
        "farkli-gizli-anahtar-en-az-32-karakter-9999",
        algorithm=ayarlar.jwt_algoritma,
    )
    assert (
        api_istemcisi.get(
            "/auth/ben",
            headers={"Authorization": f"Bearer {yanlis_imza}"},
        ).status_code
        == 401
    )

    # Süresi dolmuş belirteç
    suresi_dolmus = erisim_belirteci_olustur(kullanici_id, "kullanici", sure_dakika=-1)
    assert (
        api_istemcisi.get(
            "/auth/ben",
            headers={"Authorization": f"Bearer {suresi_dolmus}"},
        ).status_code
        == 401
    )

    # Silinmiş kullanıcıya ait geçerli imzalı belirteç
    gecerli_belirtec = erisim_belirteci_olustur(kullanici_id, "kullanici")
    kullanici_kaydi = api_oturumu.get(Kullanici, kullanici_id)
    assert kullanici_kaydi is not None
    api_oturumu.delete(kullanici_kaydi)
    api_oturumu.commit()

    assert (
        api_istemcisi.get(
            "/auth/ben",
            headers={"Authorization": f"Bearer {gecerli_belirtec}"},
        ).status_code
        == 401
    )


def test_acik_kayitta_yonetici_rolu_engellenir(
    api_istemcisi: TestClient,
    api_oturumu: Session,
) -> None:
    """KG-07: Açık kayıt isteğinde 'yonetici' rolü gönderilse dahi rol 'kullanici' atanır."""
    yanit = api_istemcisi.post(
        "/auth/kayit",
        json={"kullaniciAdi": "yetki_deneme", "sifre": "Sifre1234", "rol": "yonetici"},
    )
    assert yanit.status_code == 201
    assert yanit.json()["rol"] == "kullanici"

    kayit = api_oturumu.scalar(
        select(Kullanici).where(Kullanici.kullanici_adi == "yetki_deneme")
    )
    assert kayit is not None
    assert kayit.rol == "kullanici"


def test_rol_gerektir_yetkisiz_403_ve_yetkili_200(izole_motor, api_oturumu: Session) -> None:
    """O2: rol_gerektir bağımlılığı normal kullanıcıya 403, yöneticiye 200 döndürür."""
    normal = Kullanici(
        kullanici_adi="normal_uye",
        sifre_ozeti=sifre_ozetle("Sifre1234"),
        rol="kullanici",
    )
    yonetici = Kullanici(
        kullanici_adi="yonetici_uye",
        sifre_ozeti=sifre_ozetle("Sifre1234"),
        rol="yonetici",
    )
    api_oturumu.add_all([normal, yonetici])
    api_oturumu.commit()
    api_oturumu.refresh(normal)
    api_oturumu.refresh(yonetici)

    test_uygulamasi = FastAPI()

    def izole_oturum():
        with Session(izole_motor) as db:
            yield db

    test_uygulamasi.dependency_overrides[veritabani_oturumu] = izole_oturum

    @test_uygulamasi.get("/test-yonetim")
    def yonetim_deneme(
        kullanici: Annotated[Kullanici, Depends(rol_gerektir("yonetici"))],
    ) -> dict[str, str]:
        return {"kullaniciAdi": kullanici.kullanici_adi}

    normal_belirtec = erisim_belirteci_olustur(normal.id, normal.rol)
    yonetici_belirtec = erisim_belirteci_olustur(yonetici.id, yonetici.rol)

    with TestClient(test_uygulamasi) as istemci:
        assert istemci.get("/test-yonetim").status_code == 401
        assert (
            istemci.get(
                "/test-yonetim",
                headers={"Authorization": f"Bearer {normal_belirtec}"},
            ).status_code
            == 403
        )
        yonetici_yaniti = istemci.get(
            "/test-yonetim",
            headers={"Authorization": f"Bearer {yonetici_belirtec}"},
        )
        assert yonetici_yaniti.status_code == 200
        assert yonetici_yaniti.json() == {"kullaniciAdi": "yonetici_uye"}
