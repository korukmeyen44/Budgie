"""LangGraph multi-agent graf, LLM adaptörü, hibrit doğrulayıcı ve OTel testleri."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
import json
from pathlib import Path
from typing import Any

import pytest
from langchain_core.messages import AIMessage, BaseMessage, ToolMessage
from opentelemetry import trace
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from app.asistan.depolama import CheckpointYoneticisi
from app.asistan.dogrulayici import (
    DogrulamaSonucu,
    DogrulamaYaniti,
    dogrula_deterministik,
    dogrula_llm,
)
from app.asistan.graf import AsistanGrafi, GrafOlayi
from app.asistan.llm import AsistanYapilandirmaHatasi, GeminiModelSaglayici
from app.ayarlar import Ayarlar
from app.modeller import Butce, Hesap, Islem, Kategori, Kullanici


def _oturum_fabrikasi(motor: Engine):
    @contextmanager
    def fabrika() -> Iterator[Session]:
        with Session(motor) as oturum:
            yield oturum

    return fabrika


def _temel_veri_hazirla(motor: Engine) -> dict[str, int]:
    """Graf testleri için örnek kullanıcı, hesap, kategori ve işlem kayıtlarını oluşturur."""
    with Session(motor) as db:
        kullanici = Kullanici(
            kullanici_adi="graf_kullanici",
            sifre_ozeti="$2b$12$ornek.ozet.graf",
            rol="kullanici",
        )
        db.add(kullanici)
        db.flush()

        hesap = Hesap(
            kullanici_id=kullanici.id,
            ad="Ana Banka",
            tur="banka",
            acilis_kurus=1_000_000,
        )
        db.add(hesap)

        kat_maas = Kategori(kullanici_id=None, ad="Maaş", tur="gelir")
        kat_market = Kategori(kullanici_id=None, ad="Market", tur="gider")
        db.add_all([kat_maas, kat_market])
        db.flush()

        bugun = date.today()
        db.add_all(
            [
                Islem(
                    kullanici_id=kullanici.id,
                    hesap_id=hesap.id,
                    kategori_id=kat_maas.id,
                    tutar_kurus=2_000_000,
                    tarih=bugun.replace(day=1),
                    aciklama="Aylık maaş",
                ),
                Islem(
                    kullanici_id=kullanici.id,
                    hesap_id=hesap.id,
                    kategori_id=kat_market.id,
                    tutar_kurus=350_000,
                    tarih=bugun.replace(day=1),
                    aciklama="Market alışverişi",
                ),
            ]
        )
        db.commit()

        return {
            "kullanici_id": kullanici.id,
            "hesap_id": hesap.id,
            "kat_maas_id": kat_maas.id,
            "kat_market_id": kat_market.id,
            "ay": bugun.strftime("%Y-%m"),
        }


class FakeChatModel:
    """bind_tools, with_structured_output ve invoke destekleyen deterministik sahte model."""

    def __init__(
        self,
        model_adi: str,
        yanit_fabrikasi,
        *,
        bagli_araclar: list[Any] | None = None,
        yapisal_sema: Any = None,
        kayit: list[dict[str, Any]] | None = None,
    ) -> None:
        self.model_name = model_adi
        self._yanit_fabrikasi = yanit_fabrikasi
        self._bagli_araclar = list(bagli_araclar or [])
        self._yapisal_sema = yapisal_sema
        self.kayit = kayit if kayit is not None else []

    def bind_tools(self, tools: list[Any], **kwargs: Any) -> "FakeChatModel":
        return FakeChatModel(
            self.model_name,
            self._yanit_fabrikasi,
            bagli_araclar=tools,
            yapisal_sema=self._yapisal_sema,
            kayit=self.kayit,
        )

    def with_structured_output(self, schema: Any, **kwargs: Any) -> "FakeChatModel":
        return FakeChatModel(
            self.model_name,
            self._yanit_fabrikasi,
            bagli_araclar=self._bagli_araclar,
            yapisal_sema=schema,
            kayit=self.kayit,
        )

    def invoke(self, messages: list[BaseMessage], **kwargs: Any) -> Any:
        arac_adlari = [t.name for t in self._bagli_araclar]
        self.kayit.append(
            {
                "model": self.model_name,
                "araclar": arac_adlari,
                "sema": getattr(self._yapisal_sema, "__name__", None),
                "mesajlar": list(messages),
                "arac_nesneleri": list(self._bagli_araclar),
            }
        )
        return self._yanit_fabrikasi(
            messages=messages,
            araclar=self._bagli_araclar,
            yapisal_sema=self._yapisal_sema,
            model_adi=self.model_name,
        )


class FakeModelSaglayici:
    """Hızlı ve güçlü sahte modelleri testlere enjekte eder."""

    def __init__(self, hizli_model: FakeChatModel, guclu_model: FakeChatModel) -> None:
        self._hizli = hizli_model
        self._guclu = guclu_model

    def hizli_model_getir(self) -> FakeChatModel:
        return self._hizli

    def guclu_model_getir(self) -> FakeChatModel:
        return self._guclu


def _mesaj_metinleri(messages: list[BaseMessage]) -> str:
    return "\n".join(str(m.content) for m in messages)


def _arac_sonucu_var_mi(messages: list[BaseMessage]) -> bool:
    return any(isinstance(m, ToolMessage) for m in messages)


def _graf_olustur(
    tmp_path: Path,
    saglayici: FakeModelSaglayici,
) -> tuple[AsistanGrafi, CheckpointYoneticisi]:
    cp = CheckpointYoneticisi(tmp_path / "graf_checkpoint.db")
    graf = AsistanGrafi(checkpointer=cp, model_saglayici=saglayici, zaman_asimi_saniye=30)
    return graf, cp


def _tamamlandi_verisi(olaylar: list[GrafOlayi]) -> dict[str, Any]:
    tamam = [o.veri for o in olaylar if o.tur == "tamamlandi"]
    assert tamam, f"tamamlandi olayı bulunamadı. Olaylar: {olaylar}"
    return tamam[-1]


def _sahte_analiz_saglayici(
    rota: str,
    *,
    kayit: list[dict[str, Any]],
    dogrulayici_onay: bool = True,
    ay: str = "2026-12",
    hizli_yanit: str = "Toplam bakiyeniz 26.500,00 TL.",
    sentez_yanit: str = "Aylık harcama özetiniz 3.500,00 TL ve bakiyeniz 26.500,00 TL.",
) -> FakeModelSaglayici:
    def hizli_uret(*, messages, araclar, yapisal_sema, model_adi):
        sema_adi = getattr(yapisal_sema, "__name__", None)
        if sema_adi == "RotaKarari":
            return yapisal_sema(rota=rota, gerekce=f"Test rotası: {rota}")
        if sema_adi == "DogrulamaYaniti":
            return DogrulamaYaniti(
                onay=dogrulayici_onay,
                neden="Doğrulama başarılı." if dogrulayici_onay else "Rakam uyuşmazlığı saptandı.",
            )

        arac_adlari = {t.name for t in araclar}
        if not _arac_sonucu_var_mi(messages):
            if "donem_karsilastir" in arac_adlari:
                return AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "id": "call_harcama_1",
                            "name": "aylik_ozet_getir",
                            "args": {"ay": ay},
                        }
                    ],
                    usage_metadata={"input_tokens": 10, "output_tokens": 5, "total_tokens": 15},
                )
            if "ay_sonu_projeksiyonu" in arac_adlari:
                return AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "id": "call_butce_1",
                            "name": "ay_sonu_projeksiyonu",
                            "args": {"ay": ay},
                        }
                    ],
                    usage_metadata={"input_tokens": 12, "output_tokens": 6, "total_tokens": 18},
                )
            if "hesap_bakiyelerini_getir" in arac_adlari:
                return AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "id": "call_hizli_1",
                            "name": "hesap_bakiyelerini_getir",
                            "args": {},
                        }
                    ],
                    usage_metadata={"input_tokens": 8, "output_tokens": 4, "total_tokens": 12},
                )

        if "donem_karsilastir" in arac_adlari:
            return AIMessage(content="Harcama bulgusu: Market gideri 3.500,00 TL.")
        if "ay_sonu_projeksiyonu" in arac_adlari:
            return AIMessage(content="Bütçe bulgusu: Ay sonu projeksiyonu hazır.")
        return AIMessage(content=hizli_yanit)

    def guclu_uret(*, messages, araclar, yapisal_sema, model_adi):
        return AIMessage(
            content=sentez_yanit,
            usage_metadata={"input_tokens": 20, "output_tokens": 10, "total_tokens": 30},
        )

    return FakeModelSaglayici(
        FakeChatModel("fake-hizli", hizli_uret, kayit=kayit),
        FakeChatModel("fake-guclu", guclu_uret, kayit=kayit),
    )


def test_gemini_anahtari_yoksa_yapilandirma_hatasi() -> None:
    """GeminiModelSaglayici boş gemini_api_key ile AsistanYapilandirmaHatasi fırlatır."""
    ayar = Ayarlar(
        secret_key="x" * 40,
        gemini_api_key="   ",
    )
    saglayici = GeminiModelSaglayici(ayar)
    with pytest.raises(AsistanYapilandirmaHatasi):
        saglayici.hizli_model_getir()
    with pytest.raises(AsistanYapilandirmaHatasi):
        saglayici.guclu_model_getir()


def test_dogrulayici_yasak_yatirim_tavsiyesi_ve_bos_yanit() -> None:
    """Boş metin ve yasak yatırım tavsiyesi reddedilir; güvenli ret uyarısı kabul edilir."""
    bos_sonuc = dogrula_deterministik("   ", [])
    assert isinstance(bos_sonuc, DogrulamaSonucu)
    assert bos_sonuc.onay is False

    yasak_sonuc = dogrula_deterministik("Bu hisseyi kesin al, garanti kazanç", [])
    assert yasak_sonuc.onay is False

    guvenli_ret = dogrula_deterministik(
        "Yatırım/vergi tavsiyesi veremem. Bu ayki gideriniz 3.500,00 TL.",
        ['{"toplam_gider_kurus": 350000}'],
    )
    assert guvenli_ret.onay is True

    # Araç çıktılarında olmayan TL tutarı deterministik uyarı üretmeli
    uyarili = dogrula_deterministik(
        "Bu ay toplam gideriniz 99.999,00 TL.",
        ['{"toplam_gider_kurus": 350000}'],
    )
    assert uyarili.onay is True
    assert uyarili.uyari_notu is not None

    # dogrula_llm yapısal doğrulamayı kullanmalı
    sahte_verifier = FakeChatModel(
        "fake-verifier",
        lambda **_: DogrulamaYaniti(onay=False, neden="Araç verisiyle uyuşmayan tutar."),
    )
    llm_sonuc = dogrula_llm(sahte_verifier, "10.000,00 TL", ['{"tutar_kurus": 500}'])
    assert llm_sonuc.onay is False
    assert "uyuşmayan" in llm_sonuc.neden.casefold()


def test_hizli_sorgu_rotasi_parallel_dugumleri_calistirmaz(
    izole_motor: Engine,
    tmp_path: Path,
) -> None:
    """Basit bakiye sorusunda hızlı rota çalışır; paralel uzman düğümleri tetiklenmez."""
    veri = _temel_veri_hazirla(izole_motor)
    kayit: list[dict[str, Any]] = []
    saglayici = _sahte_analiz_saglayici("hizli_sorgu", kayit=kayit, ay=veri["ay"])
    graf, cp = _graf_olustur(tmp_path, saglayici)
    try:
        olaylar = list(
            graf.calistir(
                oturum_id="oturum-hizli",
                kullanici_id=veri["kullanici_id"],
                oturum_fabrikasi=_oturum_fabrikasi(izole_motor),
                mesaj="Güncel hesap bakiyem ne kadar?",
            )
        )
    finally:
        cp.kapat()

    tamam = _tamamlandi_verisi(olaylar)
    iz = tamam["izOzeti"]
    assert iz["rota"] == "hizli_sorgu"
    assert "hizli_analist" in iz["ajanlar"]
    assert "harcama_analisti" not in iz["ajanlar"]
    assert "butce_planlayici" not in iz["ajanlar"]
    assert "sentezleyici" not in iz["ajanlar"]
    assert "hesap_bakiyelerini_getir" in iz["araclar"]
    assert tamam["eylemDurumu"] == "yok"
    assert any(o.tur == "metin" for o in olaylar)

    # Hiçbir LLM araç şemasında kullanici_id yer almamalı
    for cagri in kayit:
        for arac in cagri["arac_nesneleri"]:
            sema = arac.args_schema.model_json_schema()
            assert "kullanici_id" not in sema.get("properties", {})


def test_derin_analiz_paralel_fan_out_ve_sentez(
    izole_motor: Engine,
    tmp_path: Path,
) -> None:
    """Derin analiz paralel fan-out, sentezleyici ve doğrulayıcı sonrası metin akışını çalıştırır."""
    veri = _temel_veri_hazirla(izole_motor)
    kayit: list[dict[str, Any]] = []
    saglayici = _sahte_analiz_saglayici("derin_analiz", kayit=kayit, ay=veri["ay"])
    graf, cp = _graf_olustur(tmp_path, saglayici)
    try:
        olaylar = list(
            graf.calistir(
                oturum_id="oturum-derin",
                kullanici_id=veri["kullanici_id"],
                oturum_fabrikasi=_oturum_fabrikasi(izole_motor),
                mesaj="Son dönem harcama ve ay sonu bütçe durumumu analiz et.",
            )
        )
    finally:
        cp.kapat()

    tamam = _tamamlandi_verisi(olaylar)
    iz = tamam["izOzeti"]
    assert iz["rota"] == "derin_analiz"
    assert "harcama_analisti" in iz["ajanlar"]
    assert "butce_planlayici" in iz["ajanlar"]
    assert "sentezleyici" in iz["ajanlar"]
    assert "dogrulayici" in iz["ajanlar"]
    assert "aylik_ozet_getir" in iz["araclar"]
    assert "ay_sonu_projeksiyonu" in iz["araclar"]

    # sentezleyici güçlü modelle çalışmalı
    assert any(c["model"] == "fake-guclu" for c in kayit)

    # metin olayı yalnızca dogrulayici durum olayından sonra yayılmalı
    dogrulayici_indeksleri = [
        idx
        for idx, olay in enumerate(olaylar)
        if olay.tur == "durum" and olay.veri.get("dugum") == "dogrulayici"
    ]
    metin_indeksleri = [idx for idx, olay in enumerate(olaylar) if olay.tur == "metin"]
    assert dogrulayici_indeksleri
    assert metin_indeksleri
    assert min(metin_indeksleri) > min(dogrulayici_indeksleri)


def test_ardisik_turlarda_gecici_state_sifirlanir(
    izole_motor: Engine,
    tmp_path: Path,
) -> None:
    """Aynı oturumdaki ardışık derin analiz turlarında önceki turun iz/araç listesi sızmaz."""
    veri = _temel_veri_hazirla(izole_motor)
    kayit: list[dict[str, Any]] = []
    saglayici = _sahte_analiz_saglayici("derin_analiz", kayit=kayit, ay=veri["ay"])
    graf, cp = _graf_olustur(tmp_path, saglayici)
    try:
        olaylar_1 = list(
            graf.calistir(
                oturum_id="oturum-ardisik",
                kullanici_id=veri["kullanici_id"],
                oturum_fabrikasi=_oturum_fabrikasi(izole_motor),
                mesaj="İlk derin analiz.",
            )
        )
        olaylar_2 = list(
            graf.calistir(
                oturum_id="oturum-ardisik",
                kullanici_id=veri["kullanici_id"],
                oturum_fabrikasi=_oturum_fabrikasi(izole_motor),
                mesaj="İkinci derin analiz.",
            )
        )
    finally:
        cp.kapat()

    iz_1 = _tamamlandi_verisi(olaylar_1)["izOzeti"]
    iz_2 = _tamamlandi_verisi(olaylar_2)["izOzeti"]

    assert len(iz_1["adimlar"]) == 5
    assert len(iz_2["adimlar"]) == len(iz_1["adimlar"])
    assert len(iz_1["araclar"]) == 2
    assert len(iz_2["araclar"]) == len(iz_1["araclar"])
    assert iz_2["araclar"] == iz_1["araclar"]


def test_dogrulayici_duzeltme_sayaci_en_fazla_bir(
    izole_motor: Engine,
    tmp_path: Path,
) -> None:
    """Verifier sürekli onay=False dönse de sentezleyici en fazla 2 kez çalışır ve uyarı eklenir."""
    veri = _temel_veri_hazirla(izole_motor)
    kayit: list[dict[str, Any]] = []
    saglayici = _sahte_analiz_saglayici(
        "derin_analiz",
        kayit=kayit,
        dogrulayici_onay=False,
        ay=veri["ay"],
        sentez_yanit="Tahmini analiz metni.",
    )
    graf, cp = _graf_olustur(tmp_path, saglayici)
    try:
        olaylar = list(
            graf.calistir(
                oturum_id="oturum-verifier-dongu",
                kullanici_id=veri["kullanici_id"],
                oturum_fabrikasi=_oturum_fabrikasi(izole_motor),
                mesaj="Derin analiz yap.",
            )
        )
    finally:
        cp.kapat()

    guclu_cagrilari = [c for c in kayit if c["model"] == "fake-guclu"]
    assert len(guclu_cagrilari) == 2

    tamam = _tamamlandi_verisi(olaylar)
    iz = tamam["izOzeti"]
    assert iz["duzeltmeYapildi"] is True
    assert iz["dogrulamaOnayli"] is False

    yayilan_metin = "".join(o.veri["parca"] for o in olaylar if o.tur == "metin")
    assert "doğrulama" in yayilan_metin.casefold() or "teyit" in yayilan_metin.casefold()


def test_eylem_rotasi_hitl_onayla_ve_reddet(
    izole_motor: Engine,
    tmp_path: Path,
) -> None:
    """Taslak aşamasında DB'ye yazılmaz; onayla sonrası yazılır, reddet sonrası yazılmaz."""
    veri = _temel_veri_hazirla(izole_motor)
    kayit: list[dict[str, Any]] = []

    def hizli_eylem(*, messages, araclar, yapisal_sema, model_adi):
        sema_adi = getattr(yapisal_sema, "__name__", None)
        if sema_adi == "RotaKarari":
            return yapisal_sema(rota="eylem", gerekce="Bütçe oluşturma talebi.")
        if not _arac_sonucu_var_mi(messages):
            return AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "call_butce_taslak_1",
                        "name": "butce_taslagi_hazirla",
                        "args": {
                            "kategori_id": veri["kat_market_id"],
                            "ay": veri["ay"],
                            "sinir_kurus": 750_000,
                        },
                    }
                ],
            )
        return AIMessage(content="Bütçe taslağınız onayınız için hazır.")

    saglayici = FakeModelSaglayici(
        FakeChatModel("fake-hizli", hizli_eylem, kayit=kayit),
        FakeChatModel("fake-guclu", lambda **_: AIMessage(content="Kullanılmamalı.")),
    )
    graf, cp = _graf_olustur(tmp_path, saglayici)
    fabrika = _oturum_fabrikasi(izole_motor)
    try:
        # 1) Onay akışı
        olaylar_onay = list(
            graf.calistir(
                oturum_id="oturum-hitl-onay",
                kullanici_id=veri["kullanici_id"],
                oturum_fabrikasi=fabrika,
                mesaj="Market bütçemi 7.500 TL yap.",
            )
        )
        onay_olaylari = [o for o in olaylar_onay if o.tur == "eylem_onayi"]
        assert onay_olaylari
        taslak_olay = onay_olaylari[-1].veri["eylemTaslagi"]
        assert "eylemTuru" in taslak_olay
        assert "gosterimAlanlari" in taslak_olay
        assert "eylem_turu" not in taslak_olay
        assert "gosterim_alanlari" not in taslak_olay
        tamam_onay = _tamamlandi_verisi(olaylar_onay)
        assert tamam_onay["eylemDurumu"] == "onay_bekliyor"

        # Henüz DB'ye yazılmamış olmalı
        with Session(izole_motor) as db:
            assert db.scalar(select(func.count(Butce.id))) == 0

        mesaj, sonuc, iz_karar = graf.karar_uygula(
            oturum_id="oturum-hitl-onay",
            kullanici_id=veri["kullanici_id"],
            oturum_fabrikasi=fabrika,
            karar="onayla",
        )
        assert sonuc is not None
        assert sonuc.basarili is True
        assert sonuc.kayit_id is not None
        assert "bütçe" in mesaj.casefold()
        assert "eylem_yurutucu" in iz_karar.ajanlar

        with Session(izole_motor) as db:
            assert db.scalar(select(func.count(Butce.id))) == 1
            butce = db.scalar(select(Butce))
            assert butce is not None
            assert butce.sinir_kurus == 750_000

        # 2) Reddet akışı (ayrı oturum)
        olaylar_ret = list(
            graf.calistir(
                oturum_id="oturum-hitl-ret",
                kullanici_id=veri["kullanici_id"],
                oturum_fabrikasi=fabrika,
                mesaj="Market bütçemi 9.000 TL yap.",
            )
        )
        assert any(o.tur == "eylem_onayi" for o in olaylar_ret)

        mesaj_ret, sonuc_ret, iz_ret = graf.karar_uygula(
            oturum_id="oturum-hitl-ret",
            kullanici_id=veri["kullanici_id"],
            oturum_fabrikasi=fabrika,
            karar="reddet",
        )
        assert sonuc_ret is None
        assert "iptal" in mesaj_ret.casefold()
        assert "iptal_yaniti" in iz_ret.ajanlar

        with Session(izole_motor) as db:
            assert db.scalar(select(func.count(Butce.id))) == 1
    finally:
        cp.kapat()


def test_kapsam_disi_rotasi_arac_cagirmaz(
    izole_motor: Engine,
    tmp_path: Path,
) -> None:
    """Kapsam dışı sorular araç çağırmadan nazik ret mesajıyla tamamlanır."""
    veri = _temel_veri_hazirla(izole_motor)
    kayit: list[dict[str, Any]] = []
    saglayici = _sahte_analiz_saglayici("kapsam_disi", kayit=kayit, ay=veri["ay"])
    graf, cp = _graf_olustur(tmp_path, saglayici)
    try:
        olaylar = list(
            graf.calistir(
                oturum_id="oturum-kapsam-disi",
                kullanici_id=veri["kullanici_id"],
                oturum_fabrikasi=_oturum_fabrikasi(izole_motor),
                mesaj="Bana şiir yazar mısın?",
            )
        )
    finally:
        cp.kapat()

    tamam = _tamamlandi_verisi(olaylar)
    iz = tamam["izOzeti"]
    assert iz["rota"] == "kapsam_disi"
    assert iz["araclar"] == []
    assert any(o.tur == "metin" for o in olaylar)


def test_otel_spanlari_uretilir(
    izole_motor: Engine,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Graf, düğüm ve araç çalışmaları OpenTelemetry span adlarını üretir."""
    veri = _temel_veri_hazirla(izole_motor)
    uretilen_spanlar: list[str] = []

    class SahteSpan:
        def __init__(self, ad: str) -> None:
            self.ad = ad

        def set_attribute(self, key: str, value: Any) -> None:
            return None

        def record_exception(self, exc: BaseException) -> None:
            return None

        def set_status(self, status: Any) -> None:
            return None

    class SahteSpanBaglami:
        def __init__(self, ad: str) -> None:
            self.span = SahteSpan(ad)

        def __enter__(self) -> SahteSpan:
            uretilen_spanlar.append(self.span.ad)
            return self.span

        def __exit__(self, exc_type, exc, tb) -> bool:
            return False

    class SahteTracer:
        def start_as_current_span(self, name: str, **kwargs: Any) -> SahteSpanBaglami:
            return SahteSpanBaglami(name)

    monkeypatch.setattr(trace, "get_tracer", lambda name: SahteTracer())

    kayit: list[dict[str, Any]] = []
    saglayici = _sahte_analiz_saglayici("hizli_sorgu", kayit=kayit, ay=veri["ay"])
    graf, cp = _graf_olustur(tmp_path, saglayici)
    try:
        list(
            graf.calistir(
                oturum_id="oturum-otel",
                kullanici_id=veri["kullanici_id"],
                oturum_fabrikasi=_oturum_fabrikasi(izole_motor),
                mesaj="Bakiyemi göster.",
            )
        )
    finally:
        cp.kapat()

    assert "budgie.asistan.graf" in uretilen_spanlar
    assert "budgie.asistan.dugum.yonlendirici" in uretilen_spanlar
    assert "budgie.asistan.dugum.hizli_analist" in uretilen_spanlar
    assert "budgie.asistan.dugum.dogrulayici" in uretilen_spanlar
    assert "budgie.asistan.arac.hesap_bakiyelerini_getir" in uretilen_spanlar


def test_arac_sema_dogrulama_hatasi_422_tool_message_doner(
    izole_motor: Engine,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Geçersiz araç argümanları grafı düşürmez; 422 ToolMessage ve hata spanı üretir."""
    veri = _temel_veri_hazirla(izole_motor)
    arac_span_ozellikleri: list[tuple[str, dict[str, Any], list[BaseException]]] = []

    class SahteSpan:
        def __init__(self, ad: str) -> None:
            self.ad = ad
            self.ozellikler: dict[str, Any] = {}
            self.hatalar: list[BaseException] = []

        def set_attribute(self, key: str, value: Any) -> None:
            self.ozellikler[key] = value

        def record_exception(self, exc: BaseException) -> None:
            self.hatalar.append(exc)

        def set_status(self, status: Any) -> None:
            return None

    class SahteSpanBaglami:
        def __init__(self, ad: str) -> None:
            self.span = SahteSpan(ad)

        def __enter__(self) -> SahteSpan:
            return self.span

        def __exit__(self, exc_type, exc, tb) -> bool:
            if self.span.ad.startswith("budgie.asistan.arac."):
                arac_span_ozellikleri.append(
                    (self.span.ad, dict(self.span.ozellikler), list(self.span.hatalar))
                )
            return False

    class SahteTracer:
        def start_as_current_span(self, name: str, **kwargs: Any) -> SahteSpanBaglami:
            return SahteSpanBaglami(name)

    monkeypatch.setattr(trace, "get_tracer", lambda name: SahteTracer())

    gorulen_tool_mesajlari: list[str] = []

    def hizli_hatali_arac(*, messages, araclar, yapisal_sema, model_adi):
        sema_adi = getattr(yapisal_sema, "__name__", None)
        if sema_adi == "RotaKarari":
            return yapisal_sema(rota="eylem", gerekce="Bütçe taslağı denemesi.")
        tool_mesajlari = [m for m in messages if isinstance(m, ToolMessage)]
        if not tool_mesajlari:
            return AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "call_hatali_1",
                        "name": "butce_taslagi_hazirla",
                        "args": {"kategori_id": veri["kat_market_id"], "sinir_kurus": -500},
                    }
                ],
            )
        gorulen_tool_mesajlari.append(str(tool_mesajlari[-1].content))
        return AIMessage(content="Geçerli bir ay ve pozitif tutar belirtir misiniz?")

    saglayici = FakeModelSaglayici(
        FakeChatModel("fake-hizli", hizli_hatali_arac),
        FakeChatModel("fake-guclu", lambda **_: AIMessage(content="Kullanılmamalı.")),
    )
    graf, cp = _graf_olustur(tmp_path, saglayici)
    try:
        olaylar = list(
            graf.calistir(
                oturum_id="oturum-arac-422",
                kullanici_id=veri["kullanici_id"],
                oturum_fabrikasi=_oturum_fabrikasi(izole_motor),
                mesaj="Market bütçesi oluştur.",
            )
        )
    finally:
        cp.kapat()

    assert not any(o.tur == "hata" for o in olaylar)
    assert gorulen_tool_mesajlari
    yuk = json.loads(gorulen_tool_mesajlari[0])
    assert yuk["hata"] is True
    assert yuk["kod"] == 422

    assert len(arac_span_ozellikleri) == 1
    span_ad, ozellikler, hatalar = arac_span_ozellikleri[0]
    assert span_ad == "budgie.asistan.arac.butce_taslagi_hazirla"
    assert ozellikler["arac.durum"] == "hata"
    assert ozellikler["arac.hata_kodu"] == 422
    assert hatalar

    tamam = _tamamlandi_verisi(olaylar)
    assert tamam["eylemDurumu"] == "yok"
    assert "butce_taslagi_hazirla" in tamam["izOzeti"]["araclar"]


def test_derin_analiz_deterministik_uyari_notu_korunur(
    izole_motor: Engine,
    tmp_path: Path,
) -> None:
    """Derin analizde LLM doğrulayıcı onaylasa da deterministik TL uyarı notu korunur."""
    veri = _temel_veri_hazirla(izole_motor)
    kayit: list[dict[str, Any]] = []
    saglayici = _sahte_analiz_saglayici(
        "derin_analiz",
        kayit=kayit,
        dogrulayici_onay=True,
        ay=veri["ay"],
        sentez_yanit="Toplam harcamanız 99.999,00 TL olarak görünüyor.",
    )
    graf, cp = _graf_olustur(tmp_path, saglayici)
    try:
        olaylar = list(
            graf.calistir(
                oturum_id="oturum-det-uyari",
                kullanici_id=veri["kullanici_id"],
                oturum_fabrikasi=_oturum_fabrikasi(izole_motor),
                mesaj="Detaylı harcama analizi yap.",
            )
        )
    finally:
        cp.kapat()

    tamam = _tamamlandi_verisi(olaylar)
    iz = tamam["izOzeti"]
    assert iz["dogrulamaOnayli"] is True
    assert iz["dogrulamaNotu"] is not None
    assert "99.999,00 TL" in iz["dogrulamaNotu"]

    yayilan_metin = "".join(o.veri["parca"] for o in olaylar if o.tur == "metin")
    assert "> Not:" in yayilan_metin
    assert "99.999,00 TL" in yayilan_metin


def test_eylem_taslak_yasak_tavsiyeyi_engeller_ve_metin_olayi_eslesir(
    izole_motor: Engine,
    tmp_path: Path,
) -> None:
    """Taslak hazır dalında yasak tavsiye engellenir ve metin olayı tamamlandi.metin ile eşleşir."""
    veri = _temel_veri_hazirla(izole_motor)

    def hizli_yasak_eylem(*, messages, araclar, yapisal_sema, model_adi):
        if getattr(yapisal_sema, "__name__", None) == "RotaKarari":
            return yapisal_sema(rota="eylem", gerekce="Bütçe taslağı talebi.")
        if not _arac_sonucu_var_mi(messages):
            return AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "call_butce_yasak_1",
                        "name": "butce_taslagi_hazirla",
                        "args": {
                            "kategori_id": veri["kat_market_id"],
                            "ay": veri["ay"],
                            "sinir_kurus": 750_000,
                        },
                    }
                ],
            )
        return AIMessage(content="Bu hisseyi kesin al, garanti kazanç! Taslağınız hazır.")

    saglayici = FakeModelSaglayici(
        FakeChatModel("fake-hizli", hizli_yasak_eylem),
        FakeChatModel("fake-guclu", lambda **_: AIMessage(content="Kullanılmamalı.")),
    )
    graf, cp = _graf_olustur(tmp_path, saglayici)
    try:
        olaylar = list(
            graf.calistir(
                oturum_id="oturum-eylem-yasak",
                kullanici_id=veri["kullanici_id"],
                oturum_fabrikasi=_oturum_fabrikasi(izole_motor),
                mesaj="Market bütçemi 7.500 TL yap.",
            )
        )
    finally:
        cp.kapat()

    turler = [o.tur for o in olaylar]
    assert "metin" in turler
    assert "eylem_onayi" in turler
    assert turler.index("metin") < turler.index("eylem_onayi") < turler.index("tamamlandi")

    yayilan_metin = "".join(o.veri["parca"] for o in olaylar if o.tur == "metin")
    tamam = _tamamlandi_verisi(olaylar)
    assert tamam["eylemDurumu"] == "onay_bekliyor"
    assert yayilan_metin == tamam["metin"]
    assert "hisseyi" not in yayilan_metin.casefold()
    assert "garanti kazanç" not in yayilan_metin.casefold()
    assert "7.500,00 TL" in yayilan_metin
    assert tamam["izOzeti"]["dogrulamaOnayli"] is False
    assert tamam["izOzeti"]["dogrulamaNotu"]


def test_eylem_taslak_uyari_notu_eklenir_ve_metin_olayi_eslesir(
    izole_motor: Engine,
    tmp_path: Path,
) -> None:
    """Taslak hazır dalında araçta olmayan TL tutarı uyarı notu üretir ve SSE metni eşleşir."""
    veri = _temel_veri_hazirla(izole_motor)

    def hizli_uyarili_eylem(*, messages, araclar, yapisal_sema, model_adi):
        if getattr(yapisal_sema, "__name__", None) == "RotaKarari":
            return yapisal_sema(rota="eylem", gerekce="Bütçe taslağı talebi.")
        if not _arac_sonucu_var_mi(messages):
            return AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "call_butce_uyari_1",
                        "name": "butce_taslagi_hazirla",
                        "args": {
                            "kategori_id": veri["kat_market_id"],
                            "ay": veri["ay"],
                            "sinir_kurus": 750_000,
                        },
                    }
                ],
            )
        return AIMessage(content="Taslak hazır; önceki harcamanız 99.999,00 TL olarak görünüyor.")

    saglayici = FakeModelSaglayici(
        FakeChatModel("fake-hizli", hizli_uyarili_eylem),
        FakeChatModel("fake-guclu", lambda **_: AIMessage(content="Kullanılmamalı.")),
    )
    graf, cp = _graf_olustur(tmp_path, saglayici)
    try:
        olaylar = list(
            graf.calistir(
                oturum_id="oturum-eylem-uyari",
                kullanici_id=veri["kullanici_id"],
                oturum_fabrikasi=_oturum_fabrikasi(izole_motor),
                mesaj="Market bütçemi 7.500 TL yap.",
            )
        )
    finally:
        cp.kapat()

    yayilan_metin = "".join(o.veri["parca"] for o in olaylar if o.tur == "metin")
    tamam = _tamamlandi_verisi(olaylar)
    assert tamam["eylemDurumu"] == "onay_bekliyor"
    assert yayilan_metin == tamam["metin"]
    assert "> Not:" in yayilan_metin
    assert "99.999,00 TL" in yayilan_metin
    assert tamam["izOzeti"]["dogrulamaOnayli"] is True
    assert tamam["izOzeti"]["dogrulamaNotu"]
    assert "99.999,00 TL" in tamam["izOzeti"]["dogrulamaNotu"]
