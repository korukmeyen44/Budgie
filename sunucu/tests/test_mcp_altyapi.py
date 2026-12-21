import logging

from app.asistan.gunluk import asistan_gunluklemesini_yapilandir, hassas_metin_maskele
from app.ayarlar import Ayarlar
from app.guvenlik import HizSinirlayici, mcp_hiz_sinirlayici, mcp_kimlik_hiz_sinirlayici


def test_mcp_ayar_varsayilanlari_ve_host_listesi():
    yeni = Ayarlar(
        secret_key="test-gizli-anahtar-en-az-32-karakter-0123",
        mcp_izinli_hostlar="localhost, api.ornek.com , ",
    )
    assert yeni.mcp_etkin is True
    assert yeni.mcp_hiz_siniri == 60
    assert yeni.mcp_hiz_pencere_saniye == 60
    assert yeni.mcp_kimlik_hiz_siniri == 20
    assert yeni.mcp_izinli_host_listesi == ["localhost", "api.ornek.com"]


def test_hiz_sinirlayici_salt_kontrol_ve_kayit_ayrimi():
    sinirlayici = HizSinirlayici()
    assert sinirlayici.engelli_mi("ip:1.2.3.4", 2, 60) == (False, 0)
    assert sinirlayici.engelli_mi("ip:1.2.3.4", 2, 60) == (False, 0)
    sinirlayici.kaydet("ip:1.2.3.4", 60)
    assert sinirlayici.engelli_mi("ip:1.2.3.4", 2, 60) == (False, 0)
    sinirlayici.kaydet("ip:1.2.3.4", 60)
    engelli, bekle = sinirlayici.engelli_mi("ip:1.2.3.4", 2, 60)
    assert engelli is True
    assert bekle >= 1
    assert isinstance(mcp_hiz_sinirlayici, HizSinirlayici)
    assert isinstance(mcp_kimlik_hiz_sinirlayici, HizSinirlayici)


def test_bg_mcp_anahtari_maskeleme_ve_logger_yapilandirmasi():
    ham = "hatali anahtar bg_mcp_AbCdEf123456_-xyz algilandi"
    maskeli = hassas_metin_maskele(ham)
    assert "bg_mcp_AbCdEf123456_-xyz" not in maskeli
    assert "[GIZLI_MCP_ANAHTARI]" in maskeli

    asistan_gunluklemesini_yapilandir("DEBUG")
    mcp_logger = logging.getLogger("app.mcp_sunucu")
    assert mcp_logger.level == logging.DEBUG
    assert len(mcp_logger.handlers) >= 1
