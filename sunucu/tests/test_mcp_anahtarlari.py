from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
import hashlib
import logging
import re

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import Engine, func, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.modeller import McpAnahtari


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


def test_mcp_anahtar_crud_ve_tek_seferlik_gosterim(
    api_istemcisi: TestClient,
    api_oturumu: Session,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Kimliksiz istekler 401 döner; PAT yalnız oluşturulurken gösterilir ve DB'de yalnız SHA-256 özeti tutulur."""
    assert api_istemcisi.get("/auth/mcp-anahtarlari").status_code == 401
    assert api_istemcisi.post("/auth/mcp-anahtarlari", json={"ad": "Claude"}).status_code == 401
    assert api_istemcisi.delete("/auth/mcp-anahtarlari/1").status_code == 401

    _, baslik = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "mcp_crud")

    caplog.clear()
    with caplog.at_level(logging.INFO, logger="app.mcp_sunucu"):
        ilk_yanit = api_istemcisi.post(
            "/auth/mcp-anahtarlari",
            json={"ad": "  Masaüstü İstemci  "},
            headers=baslik,
        )
        assert ilk_yanit.status_code == 201
        assert ilk_yanit.headers["cache-control"] == "no-store"
        ilk_veri = ilk_yanit.json()
        ham_anahtar = ilk_veri["anahtar"]
        assert ham_anahtar.startswith("bg_mcp_")
        assert len(ilk_veri["anahtarOneki"]) == 14
        assert ilk_veri["anahtarOneki"] == ham_anahtar[:14]
        assert ilk_veri["ad"] == "Masaüstü İstemci"
        assert ilk_veri["sonGecerlilikZamani"] is None

        ikinci_yanit = api_istemcisi.post(
            "/auth/mcp-anahtarlari",
            json={"ad": "İkinci İstemci", "gecerlilikGunu": 30},
            headers=baslik,
        )
        assert ikinci_yanit.status_code == 201
        ikinci_veri = ikinci_yanit.json()
        assert ikinci_veri["sonGecerlilikZamani"] is not None

        api_oturumu.expire_all()
        kayit = api_oturumu.get(McpAnahtari, ilk_veri["id"])
        assert kayit is not None
        beklenen_ozet = hashlib.sha256(ham_anahtar.encode("utf-8")).hexdigest()
        assert kayit.anahtar_ozeti == beklenen_ozet
        assert re.fullmatch(r"[0-9a-f]{64}", kayit.anahtar_ozeti) is not None
        assert kayit.anahtar_ozeti != ham_anahtar
        assert kayit.anahtar_oneki == ham_anahtar[:14]
        assert len(kayit.anahtar_oneki) == 14
        assert ham_anahtar not in (kayit.ad, kayit.anahtar_oneki, kayit.anahtar_ozeti)

        liste_yaniti = api_istemcisi.get("/auth/mcp-anahtarlari", headers=baslik)
        assert liste_yaniti.status_code == 200
        assert liste_yaniti.headers["cache-control"] == "no-store"
        liste = liste_yaniti.json()
        assert len(liste) == 2
        # En yeni kayıt ilk sırada döner.
        assert liste[0]["id"] == ikinci_veri["id"]
        assert liste[1]["id"] == ilk_veri["id"]
        for oge in liste:
            assert "anahtar" not in oge
            assert "anahtarOzeti" not in oge
        assert ham_anahtar not in liste_yaniti.text
        assert ikinci_veri["anahtar"] not in liste_yaniti.text

        silme = api_istemcisi.delete(f"/auth/mcp-anahtarlari/{ilk_veri['id']}", headers=baslik)
        assert silme.status_code == 204
        assert silme.headers["cache-control"] == "no-store"

    api_oturumu.expire_all()
    assert api_oturumu.get(McpAnahtari, ilk_veri["id"]) is None

    log_metni = caplog.text
    assert "mcp_anahtari_olusturuldu" in log_metni
    assert "mcp_anahtari_iptal_edildi" in log_metni
    assert ham_anahtar not in log_metni
    assert beklenen_ozet not in log_metni
    assert ikinci_veri["anahtar"] not in log_metni


@pytest.mark.parametrize(
    "gecersiz_yuk",
    [
        {"ad": ""},
        {"ad": "   "},
        {"ad": "a" * 81},
        {"ad": "Geçerli", "gecerlilikGunu": 0},
        {"ad": "Geçerli", "gecerlilikGunu": 366},
        {"ad": "Geçerli", "gecerlilikGunu": True},
    ],
)
def test_mcp_anahtar_dogrulama_ve_10_limit(
    api_istemcisi: TestClient,
    gecersiz_yuk: dict,
) -> None:
    """Geçersiz ad veya süre değerleri 422 döner; kullanıcı en fazla 10 anahtar oluşturabilir."""
    _, baslik = _kullanici_kaydet_ve_belirtec_al(
        api_istemcisi,
        f"mcp_val_{abs(hash(str(gecersiz_yuk))) % 100000}",
    )
    yanit = api_istemcisi.post("/auth/mcp-anahtarlari", json=gecersiz_yuk, headers=baslik)
    assert yanit.status_code == 422


def test_mcp_anahtar_10_limit_ve_silince_yeniden_olusturma(api_istemcisi: TestClient) -> None:
    """10 anahtardan sonra 11.'si 409 döner; biri silinince yeni anahtar açılabilir."""
    _, baslik = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "mcp_limit")
    olusturulan_idler: list[int] = []
    for i in range(10):
        yanit = api_istemcisi.post(
            "/auth/mcp-anahtarlari",
            json={"ad": f"Anahtar {i + 1}", "gecerlilikGunu": 365 if i == 0 else None},
            headers=baslik,
        )
        assert yanit.status_code == 201
        olusturulan_idler.append(yanit.json()["id"])

    fazla = api_istemcisi.post(
        "/auth/mcp-anahtarlari",
        json={"ad": "On Birinci"},
        headers=baslik,
    )
    assert fazla.status_code == 409

    silme = api_istemcisi.delete(f"/auth/mcp-anahtarlari/{olusturulan_idler[0]}", headers=baslik)
    assert silme.status_code == 204

    yeni = api_istemcisi.post(
        "/auth/mcp-anahtarlari",
        json={"ad": "Yeniden Açılan"},
        headers=baslik,
    )
    assert yeni.status_code == 201


def test_mcp_anahtar_idor_ve_belirtec_ayrimi(
    api_istemcisi: TestClient,
    api_oturumu: Session,
) -> None:
    """Kullanıcı başka kullanıcının anahtarını silemez (404); PAT REST uç noktalarında 401 döner."""
    _, baslik_a = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "mcp_user_a")
    _, baslik_b = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "mcp_user_b")

    anahtar_b = api_istemcisi.post(
        "/auth/mcp-anahtarlari",
        json={"ad": "B Anahtarı"},
        headers=baslik_b,
    ).json()

    assert (
        api_istemcisi.delete(f"/auth/mcp-anahtarlari/{anahtar_b['id']}", headers=baslik_a).status_code
        == 404
    )
    assert api_istemcisi.get("/auth/mcp-anahtarlari", headers=baslik_a).json() == []
    assert api_oturumu.get(McpAnahtari, anahtar_b["id"]) is not None

    pat_baslik = {"Authorization": f"Bearer {anahtar_b['anahtar']}"}
    for yol in ("/hesaplar", "/auth/ben", "/auth/mcp-anahtarlari"):
        assert api_istemcisi.get(yol, headers=pat_baslik).status_code == 401


def test_suresi_dolmus_anahtar_ve_naive_utc_karsilastirmasi(
    api_istemcisi: TestClient,
    api_oturumu: Session,
    izole_motor: Engine,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """SQLite'dan dönen naive UTC DateTime değerleri TypeError olmadan karşılaştırılır."""
    from app.mcp_sunucu.anahtarlar import (
        mcp_anahtari_uret,
        pat_dogrula_ve_kayit_getir,
        son_kullanilma_guncelle_en_iyi_caba,
    )

    kullanici_id, _ = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "mcp_naive")
    naive_simdi = datetime.now(UTC).replace(tzinfo=None)

    gecmis_ham, gecmis_onek, gecmis_ozet = mcp_anahtari_uret()
    gelecek_ham, gelecek_onek, gelecek_ozet = mcp_anahtari_uret()

    gecmis_kayit = McpAnahtari(
        kullanici_id=kullanici_id,
        ad="Süresi Dolmuş",
        anahtar_oneki=gecmis_onek,
        anahtar_ozeti=gecmis_ozet,
        olusturulma_zamani=naive_simdi - timedelta(days=2),
        son_kullanilma_zamani=naive_simdi - timedelta(minutes=10),
        son_gecerlilik_zamani=naive_simdi - timedelta(seconds=1),
    )
    gelecek_kayit = McpAnahtari(
        kullanici_id=kullanici_id,
        ad="Hâlâ Geçerli",
        anahtar_oneki=gelecek_onek,
        anahtar_ozeti=gelecek_ozet,
        olusturulma_zamani=naive_simdi - timedelta(days=1),
        son_kullanilma_zamani=naive_simdi - timedelta(seconds=10),
        son_gecerlilik_zamani=naive_simdi + timedelta(hours=2),
    )
    api_oturumu.add_all([gecmis_kayit, gelecek_kayit])
    api_oturumu.commit()
    api_oturumu.expire_all()

    assert pat_dogrula_ve_kayit_getir(api_oturumu, gecmis_ham) is None
    assert pat_dogrula_ve_kayit_getir(api_oturumu, "gecersiz_jwt_gibi") is None
    assert pat_dogrula_ve_kayit_getir(api_oturumu, "bg_mcp_olmayan") is None

    sonuc = pat_dogrula_ve_kayit_getir(api_oturumu, gelecek_ham)
    assert sonuc is not None
    anahtar_id, donen_kullanici_id, onceki_kullanim = sonuc
    assert anahtar_id == gelecek_kayit.id
    assert donen_kullanici_id == kullanici_id
    assert onceki_kullanim is not None

    @contextmanager
    def oturum_fabrikasi() -> Iterator[Session]:
        with Session(izole_motor) as db:
            yield db

    # 60 sn içinde naive onceki_zaman ile güncelleme atlanır ve TypeError çıkmaz.
    yakin_naive = datetime.now(UTC).replace(tzinfo=None) - timedelta(seconds=15)
    gecmis_kayit_id = gelecek_kayit.id
    api_oturumu.get(McpAnahtari, gecmis_kayit_id).son_kullanilma_zamani = yakin_naive
    api_oturumu.commit()
    son_kullanilma_guncelle_en_iyi_caba(oturum_fabrikasi, gecmis_kayit_id, yakin_naive)
    api_oturumu.expire_all()
    assert api_oturumu.get(McpAnahtari, gecmis_kayit_id).son_kullanilma_zamani == yakin_naive

    # 60 sn aşıldığında güncellenir.
    eski_naive = datetime.now(UTC).replace(tzinfo=None) - timedelta(seconds=120)
    son_kullanilma_guncelle_en_iyi_caba(oturum_fabrikasi, gecmis_kayit_id, eski_naive)
    api_oturumu.expire_all()
    guncel = api_oturumu.get(McpAnahtari, gecmis_kayit_id).son_kullanilma_zamani
    assert guncel is not None
    assert guncel > eski_naive + timedelta(seconds=60)

    # DB hatası yutulur ve uyarı loglanır.
    @contextmanager
    def bozuk_fabrika() -> Iterator[Session]:
        raise OperationalError("UPDATE", {}, Exception("kilitli"))
        yield  # pragma: no cover

    with caplog.at_level(logging.WARNING, logger="app.mcp_sunucu"):
        son_kullanilma_guncelle_en_iyi_caba(bozuk_fabrika, gecmis_kayit_id, None)
    assert "mcp_son_kullanilma_guncellenemedi" in caplog.text


def test_hesap_silinince_mcp_anahtarlari_silinir(
    api_istemcisi: TestClient,
    api_oturumu: Session,
) -> None:
    """DELETE /auth/ben kullanıcının MCP anahtarlarını siler; diğer kullanıcınınkileri korur."""
    kullanici_a_id, baslik_a = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "mcp_sil_a")
    kullanici_b_id, baslik_b = _kullanici_kaydet_ve_belirtec_al(api_istemcisi, "mcp_sil_b")

    assert (
        api_istemcisi.post(
            "/auth/mcp-anahtarlari",
            json={"ad": "A Anahtar 1"},
            headers=baslik_a,
        ).status_code
        == 201
    )
    assert (
        api_istemcisi.post(
            "/auth/mcp-anahtarlari",
            json={"ad": "B Anahtar 1"},
            headers=baslik_b,
        ).status_code
        == 201
    )

    silme = api_istemcisi.delete("/auth/ben", headers=baslik_a)
    assert silme.status_code == 204

    api_oturumu.expire_all()
    assert (
        api_oturumu.scalar(
            select(func.count())
            .select_from(McpAnahtari)
            .where(McpAnahtari.kullanici_id == kullanici_a_id)
        )
        == 0
    )
    assert (
        api_oturumu.scalar(
            select(func.count())
            .select_from(McpAnahtari)
            .where(McpAnahtari.kullanici_id == kullanici_b_id)
        )
        == 1
    )
