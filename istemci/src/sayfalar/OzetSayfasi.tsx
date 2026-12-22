import { useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { hesaplariGetir } from '../api/hesaplar'
import { ApiHatasi } from '../api/istemci'
import { aylikRaporGetir, grafikRaporuGetir } from '../api/raporlar'
import { ButceCubugu } from '../bilesenler/ButceCubugu'
import { AylikTrendGrafigi } from '../bilesenler/grafikler/AylikTrendGrafigi'
import { ButceKarsilastirmaGrafigi } from '../bilesenler/grafikler/ButceKarsilastirmaGrafigi'
import { GunlukHarcamaGrafigi } from '../bilesenler/grafikler/GunlukHarcamaGrafigi'
import { KategoriDagilimGrafigi } from '../bilesenler/grafikler/KategoriDagilimGrafigi'
import { useOturum } from '../kancalar/useOturum'
import type { Hesap } from '../tipler/hesap'
import type { AylikRapor, GrafikRaporu } from '../tipler/rapor'
import { kurustanTlBicimle } from '../yardimcilar/para'
import {
  ayEtiketiBicimle,
  ayGecerliMi,
  ayKaydir,
  aySinirTarihleri,
  buAyIso,
} from '../yardimcilar/tarih'

interface HesapDurumu {
  anahtar: string
  hesaplar: Hesap[]
  hata: string | null
}

interface RaporDurumu {
  anahtar: string
  rapor: AylikRapor | null
  hata: string | null
}

interface GrafikDurumu {
  anahtar: string
  grafikler: GrafikRaporu | null
  hata: string | null
}

export function OzetSayfasi() {
  const { kullanici, belirtec } = useOturum()
  const [searchParams, setSearchParams] = useSearchParams()
  const [yenileSayaci, setYenileSayaci] = useState(0)

  const urlAy = searchParams.get('ay')
  const aktifAy = urlAy && urlAy.trim() ? urlAy.trim() : buAyIso()
  const ayGecerli = ayGecerliMi(aktifAy)
  const aySinirlari = useMemo(() => aySinirTarihleri(aktifAy), [aktifAy])

  const hesapAnahtari = belirtec ? `${belirtec}:${yenileSayaci}` : ''
  const raporAnahtari = belirtec ? `${belirtec}:${aktifAy}:${yenileSayaci}` : ''

  const [hesapDurumu, setHesapDurumu] = useState<HesapDurumu>({
    anahtar: '',
    hesaplar: [],
    hata: null,
  })
  const [raporDurumu, setRaporDurumu] = useState<RaporDurumu>({
    anahtar: '',
    rapor: null,
    hata: null,
  })
  const [grafikDurumu, setGrafikDurumu] = useState<GrafikDurumu>({
    anahtar: '',
    grafikler: null,
    hata: null,
  })

  useEffect(() => {
    if (!belirtec) {
      return
    }

    let iptal = false
    hesaplariGetir(belirtec)
      .then((liste) => {
        if (!iptal) {
          setHesapDurumu({
            anahtar: hesapAnahtari,
            hesaplar: liste,
            hata: null,
          })
        }
      })
      .catch((yakalanan) => {
        if (iptal) {
          return
        }
        const mesaj =
          yakalanan instanceof ApiHatasi
            ? yakalanan.ayrinti
            : 'Hesap özeti yüklenirken hata oluştu.'
        setHesapDurumu({
          anahtar: hesapAnahtari,
          hesaplar: [],
          hata: mesaj,
        })
      })

    return () => {
      iptal = true
    }
  }, [belirtec, hesapAnahtari])

  useEffect(() => {
    if (!belirtec) {
      return
    }

    let iptal = false
    aylikRaporGetir(belirtec, aktifAy)
      .then((yanit) => {
        if (!iptal) {
          setRaporDurumu({
            anahtar: raporAnahtari,
            rapor: yanit,
            hata: null,
          })
        }
      })
      .catch((yakalanan) => {
        if (iptal) {
          return
        }
        const mesaj =
          yakalanan instanceof ApiHatasi
            ? yakalanan.ayrinti
            : 'Aylık özet yüklenirken hata oluştu.'
        setRaporDurumu({
          anahtar: raporAnahtari,
          rapor: null,
          hata: mesaj,
        })
      })

    return () => {
      iptal = true
    }
  }, [belirtec, aktifAy, raporAnahtari])

  useEffect(() => {
    if (!belirtec || !ayGecerli) {
      return
    }

    let iptal = false
    grafikRaporuGetir(belirtec, aktifAy, 6)
      .then((yanit) => {
        if (!iptal) {
          setGrafikDurumu({
            anahtar: raporAnahtari,
            grafikler: yanit,
            hata: null,
          })
        }
      })
      .catch((yakalanan) => {
        if (iptal) {
          return
        }
        const mesaj =
          yakalanan instanceof ApiHatasi
            ? yakalanan.ayrinti
            : 'Grafik verileri yüklenirken hata oluştu.'
        setGrafikDurumu({
          anahtar: raporAnahtari,
          grafikler: null,
          hata: mesaj,
        })
      })

    return () => {
      iptal = true
    }
  }, [belirtec, aktifAy, ayGecerli, raporAnahtari])

  const hesapYukleniyor = Boolean(belirtec) && hesapDurumu.anahtar !== hesapAnahtari
  const raporYukleniyor = Boolean(belirtec) && raporDurumu.anahtar !== raporAnahtari
  const grafikYukleniyor =
    Boolean(belirtec) && ayGecerli && grafikDurumu.anahtar !== raporAnahtari

  const toplamBakiyeKurus = useMemo(
    () =>
      hesapDurumu.hesaplar.reduce((toplam, hesap) => toplam + hesap.guncelKurus, 0),
    [hesapDurumu.hesaplar],
  )

  const bankaProfiliSayisi = useMemo(
    () => hesapDurumu.hesaplar.filter((hesap) => hesap.tur === 'banka').length,
    [hesapDurumu.hesaplar],
  )

  function aySec(yeniAy: string) {
    if (!yeniAy) {
      return
    }
    const sonraki = new URLSearchParams(searchParams)
    sonraki.set('ay', yeniAy)
    setSearchParams(sonraki)
  }

  const rapor = raporDurumu.rapor
  const grafikler = grafikDurumu.grafikler
  const aktifAyEtiketi = ayGecerli ? ayEtiketiBicimle(aktifAy) : aktifAy
  const toplamButceSiniriKurus = useMemo(
    () =>
      rapor
        ? rapor.butceDurumlari.reduce((toplam, b) => toplam + b.sinirKurus, 0)
        : 0,
    [rapor],
  )
  const netSinifi =
    rapor && rapor.netKurus < 0
      ? 'tutar-gider'
      : rapor && rapor.netKurus > 0
        ? 'tutar-gelir'
        : ''

  return (
    <section className="ozet-alani" aria-labelledby="ozet-basligi">
      <header className="sayfa-basligi ay-secici-cubuk">
        <div>
          <p className="kucuk-etiket">Aylık Özet</p>
          <h1 id="ozet-basligi">Hoş geldin, {kullanici?.kullaniciAdi}</h1>
          <p className="aciklama">
            {ayGecerli
              ? `${ayEtiketiBicimle(aktifAy)} dönemine ait gelir, gider ve kategori dağılımı.`
              : 'Seçili ay dönemi için özet görünümü.'}
          </p>
        </div>

        <div className="ay-secici-kontroller" role="group" aria-label="Ay seçici">
          <button
            type="button"
            className="dugme ikincil kucuk"
            onClick={() => aySec(ayKaydir(aktifAy, -1))}
          >
            Önceki ay
          </button>

          <label className="gizli-etiket" htmlFor="ozet-ay-secici">
            Ay seçin
          </label>
          <input
            id="ozet-ay-secici"
            type="month"
            value={ayGecerli ? aktifAy : ''}
            onChange={(olay) => aySec(olay.target.value)}
            aria-label="Ay seçin"
          />

          <button
            type="button"
            className="dugme ikincil kucuk"
            onClick={() => aySec(ayKaydir(aktifAy, 1))}
          >
            Sonraki ay
          </button>
        </div>
      </header>

      {raporYukleniyor ? (
        <article className="kart" role="status" aria-live="polite">
          <p>Aylık özet yükleniyor...</p>
        </article>
      ) : raporDurumu.hata ? (
        <article className="kart hata-kutu" role="alert">
          <h2>Aylık özet yüklenemedi</h2>
          <p>{raporDurumu.hata}</p>
          <div className="form-dugmeler">
            <button
              type="button"
              className="dugme ikincil"
              onClick={() => setYenileSayaci((s) => s + 1)}
            >
              Tekrar dene
            </button>
            {!ayGecerli && (
              <button
                type="button"
                className="dugme birincil"
                onClick={() => aySec(buAyIso())}
              >
                Bu aya dön
              </button>
            )}
          </div>
        </article>
      ) : rapor ? (
        <>
          <div className="metrik-seridi">
            <article className="kart metrik-karti">
              <span className="metrik-etiket">Toplam gelir</span>
              <strong className="metrik-deger tutar-gelir">
                +{kurustanTlBicimle(rapor.toplamGelirKurus)}
              </strong>
            </article>
            <article className="kart metrik-karti">
              <span className="metrik-etiket">Toplam gider</span>
              <strong className="metrik-deger tutar-gider">
                -{kurustanTlBicimle(rapor.toplamGiderKurus)}
              </strong>
            </article>
            <article className="kart metrik-karti">
              <span className="metrik-etiket">Net tutar</span>
              <strong className={`metrik-deger ${netSinifi}`}>
                {rapor.netKurus > 0 ? '+' : ''}
                {kurustanTlBicimle(rapor.netKurus)}
              </strong>
            </article>
          </div>

          <div className="grafik-izgara">
            <KategoriDagilimGrafigi
              kategoriHarcamalari={rapor.kategoriHarcamalari}
              toplamGiderKurus={rapor.toplamGiderKurus}
              aySinirlari={aySinirlari}
              ayEtiketi={aktifAyEtiketi}
            />
            <ButceKarsilastirmaGrafigi
              butceDurumlari={rapor.butceDurumlari}
              aktifAy={rapor.ay}
              ayEtiketi={aktifAyEtiketi}
            />
          </div>

          {grafikYukleniyor ? (
            <article className="kart" role="status" aria-live="polite">
              <p>Trend ve günlük harcama grafikleri yükleniyor...</p>
            </article>
          ) : grafikDurumu.hata ? (
            <article className="kart hata-kutu" role="alert">
              <h2>Grafik verileri yüklenemedi</h2>
              <p>{grafikDurumu.hata}</p>
              <div className="form-dugmeler">
                <button
                  type="button"
                  className="dugme ikincil"
                  onClick={() => setYenileSayaci((s) => s + 1)}
                >
                  Tekrar dene
                </button>
              </div>
            </article>
          ) : grafikler ? (
            <>
              <AylikTrendGrafigi aylikTrend={grafikler.aylikTrend} />
              <GunlukHarcamaGrafigi
                gunlukHarcamalar={grafikler.gunlukHarcamalar}
                toplamButceSiniriKurus={toplamButceSiniriKurus}
                ayEtiketi={aktifAyEtiketi}
              />
            </>
          ) : null}

          <article className="kart" aria-labelledby="kategori-harcama-basligi">
            <div className="alan-baslik-satir">
              <h2 id="kategori-harcama-basligi">Kategori bazında harcamalar</h2>
              {rapor.islemSayisi > 0 && (
                <Link
                  to={`/islemler?baslangic=${aySinirlari.baslangic}&bitis=${aySinirlari.bitis}`}
                  className="baglanti-dugme"
                >
                  Dönem işlemlerini gör ({rapor.islemSayisi})
                </Link>
              )}
            </div>

            {rapor.kategoriHarcamalari.length === 0 ? (
              <div className="bos-kategori-alani">
                <p>
                  {rapor.islemSayisi === 0
                    ? `${ayEtiketiBicimle(rapor.ay)} için kayıtlı işlem bulunmuyor.`
                    : `${ayEtiketiBicimle(rapor.ay)} için gider kaydı bulunmuyor.`}
                </p>
                <div className="kart-alt-eylem">
                  <Link to="/islemler/yeni" className="dugme birincil kucuk">
                    İşlem ekle
                  </Link>
                </div>
              </div>
            ) : (
              <ul className="kategori-harcama-listesi">
                {rapor.kategoriHarcamalari.map((kalem) => {
                  const payYuzde =
                    rapor.toplamGiderKurus > 0
                      ? Math.round((kalem.toplamKurus / rapor.toplamGiderKurus) * 100)
                      : 0

                  return (
                    <li key={kalem.kategoriId} className="kategori-harcama-satir">
                      <div className="kategori-harcama-ust">
                        <div>
                          <Link
                            to={`/islemler?baslangic=${aySinirlari.baslangic}&bitis=${aySinirlari.bitis}&kategoriId=${kalem.kategoriId}&tur=gider`}
                            className="kategori-harcama-ad"
                          >
                            {kalem.kategoriAd}
                          </Link>
                          <span className="kategori-harcama-adet">
                            {kalem.islemSayisi} işlem · %{payYuzde}
                          </span>
                        </div>
                        <strong className="tutar-gider">
                          {kurustanTlBicimle(kalem.toplamKurus)}
                        </strong>
                      </div>
                      <div
                        className="harcama-cubuk-dis"
                        aria-hidden="true"
                      >
                        <div
                          className="harcama-cubuk-ic"
                          style={{ width: `${Math.min(100, Math.max(2, payYuzde))}%` }}
                        />
                      </div>
                    </li>
                  )
                })}
              </ul>
            )}
          </article>
        </>
      ) : null}

      <div className="ozet-izgara">
        <article className="kart">
          <h2>Hesap özeti</h2>
          {hesapYukleniyor ? (
            <p role="status">Hesaplarınız yükleniyor...</p>
          ) : hesapDurumu.hata ? (
            <p className="hata-mesaji" role="alert">
              {hesapDurumu.hata}
            </p>
          ) : hesapDurumu.hesaplar.length === 0 ? (
            <p>
              Henüz kayıtlı hesabınız bulunmuyor. İlk hesabınızı veya banka profilinizi
              ekleyerek başlayın.
            </p>
          ) : (
            <dl className="bilgi-listesi">
              <div>
                <dt>Toplam güncel bakiye</dt>
                <dd>{kurustanTlBicimle(toplamBakiyeKurus)}</dd>
              </div>
              <div>
                <dt>Hesap sayısı</dt>
                <dd>{hesapDurumu.hesaplar.length}</dd>
              </div>
              <div>
                <dt>Banka hesabı profili</dt>
                <dd>{bankaProfiliSayisi}</dd>
              </div>
            </dl>
          )}
          <div className="kart-alt-eylem">
            <Link to="/hesaplar" className="dugme ikincil">
              Hesapları yönet
            </Link>
            <Link to="/islemler" className="dugme ikincil">
              İşlemleri gör
            </Link>
            <Link to="/islemler/yeni" className="dugme birincil">
              Elle işlem ekle
            </Link>
          </div>
        </article>

        <article className="kart">
          <div className="alan-baslik-satir">
            <h2>Bütçe doluluğu</h2>
            <Link
              to={`/butceler?ay=${rapor ? rapor.ay : aktifAy}`}
              className="baglanti-dugme"
            >
              Bütçeleri yönet
            </Link>
          </div>

          {rapor && rapor.butceDurumlari.length > 0 ? (
            <div className="butce-ozet-listesi">
              {rapor.butceDurumlari.map((kalem) => (
                <ButceCubugu
                  key={kalem.butceId}
                  kategoriAd={kalem.kategoriAd}
                  harcananKurus={kalem.harcananKurus}
                  sinirKurus={kalem.sinirKurus}
                  islemBaglantisi={`/islemler?baslangic=${aySinirlari.baslangic}&bitis=${aySinirlari.bitis}&kategoriId=${kalem.kategoriId}&tur=gider`}
                />
              ))}
            </div>
          ) : (
            <div className="bos-kategori-alani">
              <p>
                {ayGecerli
                  ? `${ayEtiketiBicimle(aktifAy)} için henüz bütçe sınırı tanımlanmadı.`
                  : 'Seçili ay için henüz bütçe sınırı tanımlanmadı.'}
              </p>
              <div className="kart-alt-eylem">
                <Link
                  to={`/butceler?ay=${ayGecerli ? aktifAy : buAyIso()}`}
                  className="dugme ikincil kucuk"
                >
                  Bütçe tanımla
                </Link>
              </div>
            </div>
          )}
        </article>
      </div>
    </section>
  )
}
