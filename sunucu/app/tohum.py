from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .guvenlik import sifre_ozetle
from .modeller import Hesap, Islem, Kategori, Kullanici
from .veritabani import motor, veritabanini_olustur

VARSAYILAN_KATEGORILER: tuple[tuple[str, str], ...] = (
    ("Maaş", "gelir"),
    ("Burs", "gelir"),
    ("Ek Gelir", "gelir"),
    ("Market", "gider"),
    ("Ulaşım", "gider"),
    ("Kira", "gider"),
    ("Fatura", "gider"),
    ("Yeme İçme", "gider"),
    ("Sağlık", "gider"),
)


def _kullanici_sagla(
    oturum: Session,
    kullanici_adi: str,
    sifre: str,
    rol: str,
) -> tuple[Kullanici, bool]:
    mevcut = oturum.scalar(
        select(Kullanici).where(Kullanici.kullanici_adi == kullanici_adi)
    )
    if mevcut is not None:
        return mevcut, False

    yeni = Kullanici(
        kullanici_adi=kullanici_adi,
        sifre_ozeti=sifre_ozetle(sifre),
        rol=rol,
    )
    oturum.add(yeni)
    oturum.flush()
    return yeni, True


def tohum_verisi_yukle(oturum: Session) -> dict[str, int]:
    """Varsayılan rolleri, kategorileri ve demo kullanıcısı örnek verilerini yükler."""
    ozet = {
        "kullanici": 0,
        "varsayilan_kategori": 0,
        "hesap": 0,
        "ozel_kategori": 0,
        "islem": 0,
    }

    _, yonetici_eklendi = _kullanici_sagla(oturum, "yonetici", "Yonetici123!", "yonetici")
    demo, demo_eklendi = _kullanici_sagla(oturum, "demo", "Demo1234!", "kullanici")
    ozet["kullanici"] = int(yonetici_eklendi) + int(demo_eklendi)

    varsayilan_harita: dict[tuple[str, str], Kategori] = {}
    for ad, tur in VARSAYILAN_KATEGORILER:
        mevcut_kat = oturum.scalar(
            select(Kategori).where(
                Kategori.kullanici_id.is_(None),
                Kategori.ad == ad,
                Kategori.tur == tur,
            )
        )
        if mevcut_kat is None:
            mevcut_kat = Kategori(kullanici_id=None, ad=ad, tur=tur)
            oturum.add(mevcut_kat)
            oturum.flush()
            ozet["varsayilan_kategori"] += 1
        varsayilan_harita[(ad, tur)] = mevcut_kat

    demo_hesap_sayisi = (
        oturum.scalar(
            select(func.count(Hesap.id)).where(Hesap.kullanici_id == demo.id)
        )
        or 0
    )
    if demo_hesap_sayisi == 0:
        maas_banka = Hesap(
            kullanici_id=demo.id,
            ad="Maaş Bankası",
            tur="banka",
            acilis_kurus=100_000,
        )
        gunluk_banka = Hesap(
            kullanici_id=demo.id,
            ad="Günlük Banka",
            tur="banka",
            acilis_kurus=25_000,
        )
        cuzdan = Hesap(
            kullanici_id=demo.id,
            ad="Cüzdan",
            tur="nakit",
            acilis_kurus=15_000,
        )
        oturum.add_all([maas_banka, gunluk_banka, cuzdan])
        oturum.flush()
        ozet["hesap"] = 3

        ozel_freelance = oturum.scalar(
            select(Kategori).where(
                Kategori.kullanici_id == demo.id,
                Kategori.ad == "Freelance",
                Kategori.tur == "gelir",
            )
        )
        if ozel_freelance is None:
            ozel_freelance = Kategori(
                kullanici_id=demo.id,
                ad="Freelance",
                tur="gelir",
            )
            oturum.add(ozel_freelance)
            oturum.flush()
            ozet["ozel_kategori"] += 1

        ornek_islemler = [
            Islem(
                kullanici_id=demo.id,
                hesap_id=maas_banka.id,
                kategori_id=varsayilan_harita[("Maaş", "gelir")].id,
                tutar_kurus=3_200_000,
                tarih=date(2026, 11, 1),
                aciklama="Kasım ayı maaş ödemesi",
            ),
            Islem(
                kullanici_id=demo.id,
                hesap_id=maas_banka.id,
                kategori_id=varsayilan_harita[("Kira", "gider")].id,
                tutar_kurus=1_100_000,
                tarih=date(2026, 11, 3),
                aciklama="Ev kirası",
            ),
            Islem(
                kullanici_id=demo.id,
                hesap_id=gunluk_banka.id,
                kategori_id=varsayilan_harita[("Market", "gider")].id,
                tutar_kurus=145_000,
                tarih=date(2026, 11, 7),
                aciklama="Haftalık market alışverişi",
            ),
            Islem(
                kullanici_id=demo.id,
                hesap_id=cuzdan.id,
                kategori_id=varsayilan_harita[("Ulaşım", "gider")].id,
                tutar_kurus=32_500,
                tarih=date(2026, 11, 10),
                aciklama="Toplu taşıma kart dolumu",
            ),
            Islem(
                kullanici_id=demo.id,
                hesap_id=gunluk_banka.id,
                kategori_id=ozel_freelance.id,
                tutar_kurus=450_000,
                tarih=date(2026, 11, 15),
                aciklama="Tasarım danışmanlığı",
            ),
        ]
        oturum.add_all(ornek_islemler)
        ozet["islem"] = len(ornek_islemler)

    oturum.commit()
    return ozet


def main() -> None:
    veritabanini_olustur()
    with Session(motor) as oturum:
        ozet = tohum_verisi_yukle(oturum)

    print(
        "Tohum verisi tamamlandı: "
        f"{ozet['kullanici']} kullanıcı, "
        f"{ozet['varsayilan_kategori']} varsayılan kategori, "
        f"{ozet['hesap']} hesap, "
        f"{ozet['ozel_kategori']} özel kategori, "
        f"{ozet['islem']} işlem eklendi."
    )


if __name__ == "__main__":
    main()
