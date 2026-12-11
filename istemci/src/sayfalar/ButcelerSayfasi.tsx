import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router'
import {
  butceGuncelle,
  butceleriGetir,
  butceOlustur,
  butceSil,
} from '../api/butceler'
import { ApiHatasi } from '../api/istemci'
import { kategorileriGetir } from '../api/kategoriler'
import { aylikRaporGetir } from '../api/raporlar'
import { ButceCubugu } from '../bilesenler/ButceCubugu'
import { useOturum } from '../kancalar/useOturum'
import type { Butce } from '../tipler/butce'
import type { Kategori } from '../tipler/kategori'
import type { AylikRapor } from '../tipler/rapor'
import {
  kurustanGirdiMetnine,
  kurustanTlBicimle,
  turkcePozitifTutarKurusaCevir,
} from '../yardimcilar/para'
import {
  ayEtiketiBicimle,
  ayGecerliMi,
  ayKaydir,
  aySinirTarihleri,
  buAyIso,
} from '../yardimcilar/tarih'

interface SayfaVerisi {
  anahtar: string
  butceler: Butce[]
  kategoriler: Kategori[]
  rapor: AylikRapor | null
  hata: string | null
}

export function ButcelerSayfasi() {
  const { belirtec } = useOturum()
  const [searchParams, setSearchParams] = useSearchParams()
  const [yenileSayaci, setYenileSayaci] = useState(0)

  const urlAy = searchParams.get('ay')
  const aktifAy = urlAy && urlAy.trim() ? urlAy.trim() : buAyIso()
  const ayGecerli = ayGecerliMi(aktifAy)
  const aySinirlari = useMemo(() => aySinirTarihleri(aktifAy), [aktifAy])

  const yuklemeAnahtari = belirtec ? `${belirtec}:${aktifAy}:${yenileSayaci}` : ''

  const [sayfaVerisi, setSayfaVerisi] = useState<SayfaVerisi>({
    anahtar: '',
    butceler: [],
    kategoriler: [],
    rapor: null,
    hata: null,
  })

  const [duzenlenenButce, setDuzenlenenButce] = useState<Butce | null>(null)
  const [seciliKategoriId, setSeciliKategoriId] = useState('')
  const [formAy, setFormAy] = useState(aktifAy)
  const [sinirMetni, setSinirMetni] = useState('')
  const [sinirHatasi, setSinirHatasi] = useState<string | null>(null)
  const [formHatasi, setFormHatasi] = useState<string | null>(null)
  const [kaydediliyor, setKaydediliyor] = useState(false)

  const [silmeOnayiId, setSilmeOnayiId] = useState<number | null>(null)
  const [siliniyorId, setSiliniyorId] = useState<number | null>(null)
  const [islemHatasi, setIslemHatasi] = useState<string | null>(null)

  useEffect(() => {
    if (!belirtec) {
      return
    }

    let iptal = false
    Promise.all([
      butceleriGetir(belirtec, aktifAy),
      kategorileriGetir(belirtec, 'gider'),
      aylikRaporGetir(belirtec, aktifAy),
    ])
      .then(([butceListesi, giderKategorileri, rapor]) => {
        if (iptal) {
          return
        }
        setSeciliKategoriId((onceki) => {
          if (onceki && giderKategorileri.some((k) => String(k.id) === onceki)) {
            return onceki
          }
          return giderKategorileri[0] ? String(giderKategorileri[0].id) : ''
        })
        setSayfaVerisi({
          anahtar: yuklemeAnahtari,
          butceler: butceListesi,
          kategoriler: giderKategorileri,
          rapor,
          hata: null,
        })
      })
      .catch((yakalanan) => {
        if (iptal) {
          return
        }
        const mesaj =
          yakalanan instanceof ApiHatasi
            ? yakalanan.ayrinti
            : 'Bütçeler yüklenirken beklenmeyen bir hata oluştu.'
        setSayfaVerisi({
          anahtar: yuklemeAnahtari,
          butceler: [],
          kategoriler: [],
          rapor: null,
          hata: mesaj,
        })
      })

    return () => {
      iptal = true
    }
  }, [belirtec, aktifAy, yuklemeAnahtari])

  const yukleniyor = Boolean(belirtec) && sayfaVerisi.anahtar !== yuklemeAnahtari

  const harcananHaritasi = useMemo(() => {
    const harita = new Map<number, number>()
    if (sayfaVerisi.rapor) {
      for (const kalem of sayfaVerisi.rapor.kategoriHarcamalari) {
        harita.set(kalem.kategoriId, kalem.toplamKurus)
      }
    }
    return harita
  }, [sayfaVerisi.rapor])

  const toplamSinirKurus = useMemo(
    () => sayfaVerisi.butceler.reduce((toplam, b) => toplam + b.sinirKurus, 0),
    [sayfaVerisi.butceler],
  )

  const toplamButceHarcananKurus = useMemo(
    () =>
      sayfaVerisi.butceler.reduce(
        (toplam, b) => toplam + (harcananHaritasi.get(b.kategoriId) ?? 0),
        0,
      ),
    [sayfaVerisi.butceler, harcananHaritasi],
  )

  function aySec(yeniAy: string) {
    if (!yeniAy) {
      return
    }
    const sonraki = new URLSearchParams(searchParams)
    sonraki.set('ay', yeniAy)
    setSearchParams(sonraki)
    if (!duzenlenenButce) {
      setFormAy(yeniAy)
    }
  }

  function formuSifirla(hedefAy = aktifAy) {
    setDuzenlenenButce(null)
    setFormAy(hedefAy)
    setSinirMetni('')
    setSinirHatasi(null)
    setFormHatasi(null)
  }

  function duzenlemeyiBaslat(butce: Butce) {
    setDuzenlenenButce(butce)
    setSeciliKategoriId(String(butce.kategoriId))
    setFormAy(butce.ay)
    setSinirMetni(kurustanGirdiMetnine(butce.sinirKurus))
    setSinirHatasi(null)
    setFormHatasi(null)
    setIslemHatasi(null)
  }

  async function formGonder(olay: FormEvent<HTMLFormElement>) {
    olay.preventDefault()
    if (!belirtec) {
      return
    }
    setSinirHatasi(null)
    setFormHatasi(null)
    setIslemHatasi(null)

    const sinirKurus = turkcePozitifTutarKurusaCevir(sinirMetni)
    if (sinirKurus === null) {
      setSinirHatasi('Geçerli bir tutar girin (ör. 1200,50)')
      return
    }

    setKaydediliyor(true)
    try {
      if (duzenlenenButce !== null) {
        await butceGuncelle(belirtec, duzenlenenButce.id, { sinirKurus })
        formuSifirla(aktifAy)
        setYenileSayaci((s) => s + 1)
      } else {
        const kategoriId = Number(seciliKategoriId)
        if (!Number.isSafeInteger(kategoriId) || kategoriId <= 0) {
          setFormHatasi('Lütfen bir gider kategorisi seçin.')
          setKaydediliyor(false)
          return
        }
        if (!ayGecerliMi(formAy)) {
          setFormHatasi('Ay biçimi YYYY-AA olmalıdır.')
          setKaydediliyor(false)
          return
        }

        await butceOlustur(belirtec, {
          kategoriId,
          ay: formAy,
          sinirKurus,
        })
        formuSifirla(formAy)
        if (formAy !== aktifAy) {
          aySec(formAy)
        } else {
          setYenileSayaci((s) => s + 1)
        }
      }
    } catch (yakalanan) {
      if (yakalanan instanceof ApiHatasi) {
        setFormHatasi(yakalanan.ayrinti)
      } else {
        setFormHatasi('Bütçe kaydedilirken beklenmeyen bir hata oluştu.')
      }
    } finally {
      setKaydediliyor(false)
    }
  }

  async function silmeyiOnayla(butceId: number) {
    if (!belirtec) {
      return
    }
    setSiliniyorId(butceId)
    setIslemHatasi(null)
    try {
      await butceSil(belirtec, butceId)
      if (duzenlenenButce?.id === butceId) {
        formuSifirla()
      }
      setSilmeOnayiId(null)
      setYenileSayaci((s) => s + 1)
    } catch (yakalanan) {
      if (yakalanan instanceof ApiHatasi) {
        setIslemHatasi(yakalanan.ayrinti)
      } else {
        setIslemHatasi('Bütçe silinirken beklenmeyen bir hata oluştu.')
      }
    } finally {
      setSiliniyorId(null)
    }
  }

  return (
    <section className="butceler-alani" aria-labelledby="butceler-basligi">
      <header className="sayfa-basligi ay-secici-cubuk">
        <div>
          <p className="kucuk-etiket">Aylık Bütçe Yönetimi</p>
          <h1 id="butceler-basligi">Bütçeler</h1>
          <p className="aciklama">
            {ayGecerli
              ? `${ayEtiketiBicimle(aktifAy)} dönemi için gider kategorilerine aylık harcama sınırları tanımlayın.`
              : 'Seçili ay için aylık kategori bütçelerini yönetin.'}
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

          <label className="gizli-etiket" htmlFor="butce-ay-filtre">
            Ay seçin
          </label>
          <input
            id="butce-ay-filtre"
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

      <div className="metrik-seridi">
        <article className="kart metrik-karti">
          <span className="metrik-etiket">Tanımlı bütçe sayısı</span>
          <strong className="metrik-deger">{sayfaVerisi.butceler.length}</strong>
        </article>
        <article className="kart metrik-karti">
          <span className="metrik-etiket">Toplam bütçe sınırı</span>
          <strong className="metrik-deger">{kurustanTlBicimle(toplamSinirKurus)}</strong>
        </article>
        <article className="kart metrik-karti">
          <span className="metrik-etiket">Bütçeli kategorilerde harcanan</span>
          <strong className="metrik-deger tutar-gider">
            {kurustanTlBicimle(toplamButceHarcananKurus)}
          </strong>
        </article>
      </div>

      <div className="butceler-duzeni">
        <article className="kart">
          <h2>{duzenlenenButce ? 'Bütçe sınırını güncelle' : 'Yeni aylık bütçe'}</h2>
          <p className="aciklama">
            Her gider kategorisi için aynı ayda yalnızca bir bütçe sınırı tanımlanabilir.
          </p>

          <form className="form" onSubmit={formGonder} noValidate>
            {duzenlenenButce ? (
              <div className="bilgi-listesi">
                <div>
                  <dt>Kategori</dt>
                  <dd>{duzenlenenButce.kategoriAd}</dd>
                </div>
                <div>
                  <dt>Ay</dt>
                  <dd>{ayEtiketiBicimle(duzenlenenButce.ay)}</dd>
                </div>
              </div>
            ) : (
              <>
                <div className="alan">
                  <label htmlFor="butce-kategori">Gider kategorisi</label>
                  <select
                    id="butce-kategori"
                    value={seciliKategoriId}
                    onChange={(olay) => setSeciliKategoriId(olay.target.value)}
                    disabled={kaydediliyor || sayfaVerisi.kategoriler.length === 0}
                    required
                  >
                    {sayfaVerisi.kategoriler.length === 0 ? (
                      <option value="">Gider kategorisi bulunamadı</option>
                    ) : (
                      sayfaVerisi.kategoriler.map((kat) => (
                        <option key={kat.id} value={kat.id}>
                          {kat.ad} ({kat.varsayilan ? 'Varsayılan' : 'Özel'})
                        </option>
                      ))
                    )}
                  </select>
                </div>

                <div className="alan">
                  <label htmlFor="butce-form-ay">Ay</label>
                  <input
                    id="butce-form-ay"
                    type="month"
                    value={formAy}
                    onChange={(olay) => setFormAy(olay.target.value)}
                    disabled={kaydediliyor}
                    required
                  />
                </div>
              </>
            )}

            <div className="alan">
              <label htmlFor="butce-sinir">Aylık bütçe sınırı (TL)</label>
              <input
                id="butce-sinir"
                name="sinirMetni"
                type="text"
                inputMode="decimal"
                placeholder="Örn. 1000,00"
                value={sinirMetni}
                onChange={(olay) => {
                  setSinirMetni(olay.target.value)
                  if (sinirHatasi) {
                    setSinirHatasi(null)
                  }
                }}
                disabled={kaydediliyor}
                aria-invalid={sinirHatasi ? true : undefined}
                required
              />
              <span className="alan-ipucu">
                Ondalık ayırıcı olarak virgül kullanın; binlik nokta girmeyin.
              </span>
              {sinirHatasi && (
                <p className="alan-hata" role="alert">
                  {sinirHatasi}
                </p>
              )}
            </div>

            {formHatasi && (
              <div className="hata-mesaji" role="alert">
                {formHatasi}
              </div>
            )}

            <div className="form-dugmeler">
              <button
                type="submit"
                className="dugme birincil"
                disabled={
                  kaydediliyor ||
                  (!duzenlenenButce && sayfaVerisi.kategoriler.length === 0)
                }
              >
                {kaydediliyor
                  ? 'Kaydediliyor...'
                  : duzenlenenButce
                    ? 'Sınırı güncelle'
                    : 'Bütçe tanımla'}
              </button>

              {duzenlenenButce && (
                <button
                  type="button"
                  className="dugme ikincil"
                  onClick={() => formuSifirla(aktifAy)}
                  disabled={kaydediliyor}
                >
                  Vazgeç
                </button>
              )}
            </div>
          </form>
        </article>

        <div className="hesap-liste-sutunu">
          {islemHatasi && (
            <div className="hata-mesaji" role="alert">
              {islemHatasi}
            </div>
          )}

          {yukleniyor ? (
            <article className="kart" role="status" aria-live="polite">
              <p>Bütçeler yükleniyor...</p>
            </article>
          ) : sayfaVerisi.hata ? (
            <article className="kart hata-kutu" role="alert">
              <h2>Bütçeler yüklenemedi</h2>
              <p>{sayfaVerisi.hata}</p>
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
          ) : sayfaVerisi.butceler.length === 0 ? (
            <article className="kart bos-durum">
              <h2>{ayEtiketiBicimle(aktifAy)} için tanımlı bütçe yok</h2>
              <p>
                Soldaki formdan bir gider kategorisi için aylık harcama sınırı
                ekleyebilirsiniz.
              </p>
              <div className="kart-alt-eylem">
                <Link to={`/?ay=${aktifAy}`} className="dugme ikincil kucuk">
                  Aylık özete git
                </Link>
              </div>
            </article>
          ) : (
            <div className="hesap-kartlari">
              {sayfaVerisi.butceler.map((butce) => {
                const harcanan = harcananHaritasi.get(butce.kategoriId) ?? 0
                const onayBekliyor = silmeOnayiId === butce.id
                const siliniyor = siliniyorId === butce.id
                const islemLink = `/islemler?baslangic=${aySinirlari.baslangic}&bitis=${aySinirlari.bitis}&kategoriId=${butce.kategoriId}&tur=gider`

                return (
                  <article key={butce.id} className="kart butce-karti">
                    <ButceCubugu
                      kategoriAd={butce.kategoriAd}
                      harcananKurus={harcanan}
                      sinirKurus={butce.sinirKurus}
                      islemBaglantisi={islemLink}
                    />

                    <div className="kart-eylemler">
                      <button
                        type="button"
                        className="dugme ikincil kucuk"
                        onClick={() => duzenlemeyiBaslat(butce)}
                        disabled={siliniyor}
                      >
                        Düzenle
                      </button>

                      {onayBekliyor ? (
                        <>
                          <button
                            type="button"
                            className="dugme tehlike kucuk"
                            onClick={() => silmeyiOnayla(butce.id)}
                            disabled={siliniyor}
                          >
                            {siliniyor ? 'Siliniyor...' : 'Silmeyi onayla'}
                          </button>
                          <button
                            type="button"
                            className="dugme ikincil kucuk"
                            onClick={() => setSilmeOnayiId(null)}
                            disabled={siliniyor}
                          >
                            Vazgeç
                          </button>
                        </>
                      ) : (
                        <button
                          type="button"
                          className="dugme ikincil kucuk"
                          onClick={() => setSilmeOnayiId(butce.id)}
                          disabled={siliniyor}
                        >
                          Sil
                        </button>
                      )}
                    </div>
                  </article>
                )
              })}
            </div>
          )}
        </div>
      </div>
    </section>
  )
}
