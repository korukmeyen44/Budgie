import { useEffect, useState, type FormEvent } from 'react'
import { hesaplariGetir } from '../api/hesaplar'
import { ApiHatasi } from '../api/istemci'
import { kategorileriGetir } from '../api/kategoriler'
import {
  tekrarlayanGuncelle,
  tekrarlayanlariGetir,
  tekrarlayanlariUret,
  tekrarlayanOlustur,
  tekrarlayanSil,
} from '../api/tekrarlayan'
import { useOturum } from '../kancalar/useOturum'
import type { Hesap } from '../tipler/hesap'
import type { Kategori } from '../tipler/kategori'
import type { TekrarlayanIslem } from '../tipler/tekrarlayan'
import {
  kurustanGirdiMetnine,
  kurustanTlBicimle,
  turkcePozitifTutarKurusaCevir,
} from '../yardimcilar/para'
import { ayGecerliMi, buAyIso } from '../yardimcilar/tarih'

interface SayfaVerisi {
  anahtar: string
  kurallar: TekrarlayanIslem[]
  hesaplar: Hesap[]
  kategoriler: Kategori[]
  hata: string | null
}

export function TekrarlayanSayfasi() {
  const { belirtec } = useOturum()
  const [yenileSayaci, setYenileSayaci] = useState(0)
  const yuklemeAnahtari = belirtec ? `${belirtec}:${yenileSayaci}` : ''

  const [sayfaVerisi, setSayfaVerisi] = useState<SayfaVerisi>({
    anahtar: '',
    kurallar: [],
    hesaplar: [],
    kategoriler: [],
    hata: null,
  })

  const [duzenlenen, setDuzenlenen] = useState<TekrarlayanIslem | null>(null)
  const [hesapId, setHesapId] = useState('')
  const [kategoriId, setKategoriId] = useState('')
  const [tutarMetni, setTutarMetni] = useState('')
  const [gunMetni, setGunMetni] = useState('1')
  const [baslangicAyi, setBaslangicAyi] = useState(() => buAyIso())
  const [bitisAyi, setBitisAyi] = useState('')
  const [aciklama, setAciklama] = useState('')
  const [etkin, setEtkin] = useState(true)

  const [tutarHatasi, setTutarHatasi] = useState<string | null>(null)
  const [formHatasi, setFormHatasi] = useState<string | null>(null)
  const [kaydediliyor, setKaydediliyor] = useState(false)

  const [uretilenBilgi, setUretilenBilgi] = useState<string | null>(null)
  const [uretiliyor, setUretiliyor] = useState(false)
  const [silmeOnayiId, setSilmeOnayiId] = useState<number | null>(null)
  const [islemdekiId, setIslemdekiId] = useState<number | null>(null)
  const [listeHatasi, setListeHatasi] = useState<string | null>(null)

  useEffect(() => {
    if (!belirtec) {
      return
    }

    let iptal = false
    Promise.all([
      tekrarlayanlariGetir(belirtec),
      hesaplariGetir(belirtec),
      kategorileriGetir(belirtec),
    ])
      .then(([kuralListesi, hesapListesi, kategoriListesi]) => {
        if (iptal) {
          return
        }
        setHesapId((onceki) => {
          if (onceki && hesapListesi.some((h) => String(h.id) === onceki)) {
            return onceki
          }
          return hesapListesi[0] ? String(hesapListesi[0].id) : ''
        })
        setKategoriId((onceki) => {
          if (onceki && kategoriListesi.some((k) => String(k.id) === onceki)) {
            return onceki
          }
          return kategoriListesi[0] ? String(kategoriListesi[0].id) : ''
        })
        setSayfaVerisi({
          anahtar: yuklemeAnahtari,
          kurallar: kuralListesi,
          hesaplar: hesapListesi,
          kategoriler: kategoriListesi,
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
            : 'Tekrarlayan işlemler yüklenirken beklenmeyen bir hata oluştu.'
        setSayfaVerisi({
          anahtar: yuklemeAnahtari,
          kurallar: [],
          hesaplar: [],
          kategoriler: [],
          hata: mesaj,
        })
      })

    return () => {
      iptal = true
    }
  }, [belirtec, yuklemeAnahtari])

  const yukleniyor = Boolean(belirtec) && sayfaVerisi.anahtar !== yuklemeAnahtari

  function formuSifirla() {
    setDuzenlenen(null)
    setTutarMetni('')
    setGunMetni('1')
    setBaslangicAyi(buAyIso())
    setBitisAyi('')
    setAciklama('')
    setEtkin(true)
    setTutarHatasi(null)
    setFormHatasi(null)
  }

  function duzenlemeyiBaslat(kural: TekrarlayanIslem) {
    setDuzenlenen(kural)
    setHesapId(String(kural.hesapId))
    setKategoriId(String(kural.kategoriId))
    setTutarMetni(kurustanGirdiMetnine(kural.tutarKurus))
    setGunMetni(String(kural.gun))
    setBaslangicAyi(kural.baslangicAyi)
    setBitisAyi(kural.bitisAyi ?? '')
    setAciklama(kural.aciklama)
    setEtkin(kural.etkin)
    setTutarHatasi(null)
    setFormHatasi(null)
    setListeHatasi(null)
  }

  async function formGonder(olay: FormEvent<HTMLFormElement>) {
    olay.preventDefault()
    if (!belirtec) {
      return
    }
    setTutarHatasi(null)
    setFormHatasi(null)
    setListeHatasi(null)

    const seciliHesap = Number(hesapId)
    const seciliKategori = Number(kategoriId)
    if (!Number.isSafeInteger(seciliHesap) || seciliHesap <= 0) {
      setFormHatasi('Lütfen bir hesap seçin.')
      return
    }
    if (!Number.isSafeInteger(seciliKategori) || seciliKategori <= 0) {
      setFormHatasi('Lütfen bir kategori seçin.')
      return
    }

    const tutarKurus = turkcePozitifTutarKurusaCevir(tutarMetni)
    if (tutarKurus === null) {
      setTutarHatasi('Geçerli bir tutar girin (ör. 1200,50)')
      return
    }

    const gun = Number(gunMetni)
    if (!Number.isInteger(gun) || gun < 1 || gun > 31) {
      setFormHatasi('Ayın günü 1 ile 31 arasında bir tam sayı olmalıdır.')
      return
    }
    if (!ayGecerliMi(baslangicAyi)) {
      setFormHatasi('Başlangıç ayı YYYY-AA biçiminde olmalıdır.')
      return
    }
    const temizBitis = bitisAyi.trim()
    if (temizBitis && !ayGecerliMi(temizBitis)) {
      setFormHatasi('Bitiş ayı YYYY-AA biçiminde olmalıdır.')
      return
    }
    if (temizBitis && temizBitis < baslangicAyi) {
      setFormHatasi('Bitiş ayı başlangıç ayından önce olamaz.')
      return
    }

    setKaydediliyor(true)
    try {
      const veri = {
        hesapId: seciliHesap,
        kategoriId: seciliKategori,
        tutarKurus,
        gun,
        baslangicAyi,
        bitisAyi: temizBitis || null,
        aciklama: aciklama.trim(),
        etkin,
      }
      if (duzenlenen) {
        await tekrarlayanGuncelle(belirtec, duzenlenen.id, veri)
      } else {
        await tekrarlayanOlustur(belirtec, veri)
      }
      formuSifirla()
      setYenileSayaci((s) => s + 1)
    } catch (yakalanan) {
      if (yakalanan instanceof ApiHatasi) {
        setFormHatasi(yakalanan.ayrinti)
      } else {
        setFormHatasi('Tekrarlayan kural kaydedilirken beklenmeyen bir hata oluştu.')
      }
    } finally {
      setKaydediliyor(false)
    }
  }

  async function simdiUret() {
    if (!belirtec) {
      return
    }
    setUretiliyor(true)
    setListeHatasi(null)
    setUretilenBilgi(null)
    try {
      const sonuc = await tekrarlayanlariUret(belirtec)
      setUretilenBilgi(
        sonuc.uretilenSayisi > 0
          ? `${sonuc.hedefAy} dönemine kadar vadesi gelen ${sonuc.uretilenSayisi} işlem oluşturuldu.`
          : `${sonuc.hedefAy} dönemine kadar vadesi gelmiş bekleyen işlem yok.`,
      )
      setYenileSayaci((s) => s + 1)
    } catch (yakalanan) {
      if (yakalanan instanceof ApiHatasi) {
        setListeHatasi(yakalanan.ayrinti)
      } else {
        setListeHatasi('İşlemler oluşturulurken beklenmeyen bir hata oluştu.')
      }
    } finally {
      setUretiliyor(false)
    }
  }

  async function durumDegistir(kural: TekrarlayanIslem) {
    if (!belirtec) {
      return
    }
    setIslemdekiId(kural.id)
    setListeHatasi(null)
    try {
      await tekrarlayanGuncelle(belirtec, kural.id, {
        hesapId: kural.hesapId,
        kategoriId: kural.kategoriId,
        tutarKurus: kural.tutarKurus,
        gun: kural.gun,
        baslangicAyi: kural.baslangicAyi,
        bitisAyi: kural.bitisAyi,
        aciklama: kural.aciklama,
        etkin: !kural.etkin,
      })
      setYenileSayaci((s) => s + 1)
    } catch (yakalanan) {
      if (yakalanan instanceof ApiHatasi) {
        setListeHatasi(yakalanan.ayrinti)
      } else {
        setListeHatasi('Kural durumu değiştirilirken hata oluştu.')
      }
    } finally {
      setIslemdekiId(null)
    }
  }

  async function silmeyiOnayla(kuralId: number) {
    if (!belirtec) {
      return
    }
    setIslemdekiId(kuralId)
    setListeHatasi(null)
    try {
      await tekrarlayanSil(belirtec, kuralId)
      if (duzenlenen?.id === kuralId) {
        formuSifirla()
      }
      setSilmeOnayiId(null)
      setYenileSayaci((s) => s + 1)
    } catch (yakalanan) {
      if (yakalanan instanceof ApiHatasi) {
        setListeHatasi(yakalanan.ayrinti)
      } else {
        setListeHatasi('Kural silinirken beklenmeyen bir hata oluştu.')
      }
    } finally {
      setIslemdekiId(null)
    }
  }

  return (
    <section className="butceler-alani" aria-labelledby="tekrarlayan-basligi">
      <header className="sayfa-basligi sayfa-basligi-satir">
        <div>
          <p className="kucuk-etiket">Otomatik Aylık Kayıtlar</p>
          <h1 id="tekrarlayan-basligi">Tekrarlayan İşlemler</h1>
          <p className="aciklama">
            Kira, abonelik veya maaş gibi aylık tekrarlayan işlemleri tanımlayın; vadesi
            geldiğinde otomatik olarak oluşturulsun.
          </p>
        </div>

        <button
          type="button"
          className="dugme birincil"
          onClick={() => void simdiUret()}
          disabled={uretiliyor}
        >
          {uretiliyor ? 'Oluşturuluyor…' : 'Vadesi gelenleri oluştur'}
        </button>
      </header>

      {uretilenBilgi && (
        <div className="kart basari-kutu" role="status">
          <p>{uretilenBilgi}</p>
        </div>
      )}

      <div className="butceler-duzeni">
        <article className="kart">
          <h2>{duzenlenen ? 'Kuralı düzenle' : 'Yeni tekrarlayan işlem'}</h2>
          <p className="aciklama">
            Ay sonuna denk gelen 29–31. günler kısa aylarda ayın son gününe uyarlanır.
          </p>

          <form className="form" onSubmit={formGonder} noValidate>
            <div className="alan">
              <label htmlFor="tek-hesap">Hesap</label>
              <select
                id="tek-hesap"
                value={hesapId}
                onChange={(olay) => setHesapId(olay.target.value)}
                disabled={kaydediliyor || sayfaVerisi.hesaplar.length === 0}
                required
              >
                {sayfaVerisi.hesaplar.length === 0 ? (
                  <option value="">Hesap bulunamadı</option>
                ) : (
                  sayfaVerisi.hesaplar.map((h) => (
                    <option key={h.id} value={h.id}>
                      {h.ad}
                    </option>
                  ))
                )}
              </select>
            </div>

            <div className="alan">
              <label htmlFor="tek-kategori">Kategori</label>
              <select
                id="tek-kategori"
                value={kategoriId}
                onChange={(olay) => setKategoriId(olay.target.value)}
                disabled={kaydediliyor || sayfaVerisi.kategoriler.length === 0}
                required
              >
                {sayfaVerisi.kategoriler.length === 0 ? (
                  <option value="">Kategori bulunamadı</option>
                ) : (
                  sayfaVerisi.kategoriler.map((k) => (
                    <option key={k.id} value={k.id}>
                      {k.ad} ({k.tur === 'gelir' ? 'Gelir' : 'Gider'})
                    </option>
                  ))
                )}
              </select>
            </div>

            <div className="alan">
              <label htmlFor="tek-tutar">Tutar (TL)</label>
              <input
                id="tek-tutar"
                type="text"
                inputMode="decimal"
                placeholder="Örn. 1500,00"
                value={tutarMetni}
                onChange={(olay) => {
                  setTutarMetni(olay.target.value)
                  if (tutarHatasi) {
                    setTutarHatasi(null)
                  }
                }}
                disabled={kaydediliyor}
                aria-invalid={tutarHatasi ? true : undefined}
                required
              />
              {tutarHatasi && (
                <p className="alan-hata" role="alert">
                  {tutarHatasi}
                </p>
              )}
            </div>

            <div className="alan">
              <label htmlFor="tek-gun">Ayın günü (1–31)</label>
              <input
                id="tek-gun"
                type="number"
                min={1}
                max={31}
                value={gunMetni}
                onChange={(olay) => setGunMetni(olay.target.value)}
                disabled={kaydediliyor}
                required
              />
            </div>

            <div className="alan">
              <label htmlFor="tek-baslangic">Başlangıç ayı</label>
              <input
                id="tek-baslangic"
                type="month"
                value={baslangicAyi}
                onChange={(olay) => setBaslangicAyi(olay.target.value)}
                disabled={kaydediliyor}
                required
              />
            </div>

            <div className="alan">
              <label htmlFor="tek-bitis">Bitiş ayı (isteğe bağlı)</label>
              <input
                id="tek-bitis"
                type="month"
                value={bitisAyi}
                onChange={(olay) => setBitisAyi(olay.target.value)}
                disabled={kaydediliyor}
              />
            </div>

            <div className="alan">
              <label htmlFor="tek-aciklama">Açıklama</label>
              <input
                id="tek-aciklama"
                type="text"
                maxLength={500}
                placeholder="Örn. Ev kirası"
                value={aciklama}
                onChange={(olay) => setAciklama(olay.target.value)}
                disabled={kaydediliyor}
              />
            </div>

            <label className="onay-satiri">
              <input
                type="checkbox"
                checked={etkin}
                onChange={(olay) => setEtkin(olay.target.checked)}
                disabled={kaydediliyor}
              />
              <span>Etkin (otomatik oluşturulsun)</span>
            </label>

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
                  sayfaVerisi.hesaplar.length === 0 ||
                  sayfaVerisi.kategoriler.length === 0
                }
              >
                {kaydediliyor
                  ? 'Kaydediliyor...'
                  : duzenlenen
                    ? 'Kuralı güncelle'
                    : 'Kural ekle'}
              </button>

              {duzenlenen && (
                <button
                  type="button"
                  className="dugme ikincil"
                  onClick={formuSifirla}
                  disabled={kaydediliyor}
                >
                  Vazgeç
                </button>
              )}
            </div>
          </form>
        </article>

        <div className="hesap-liste-sutunu">
          {listeHatasi && (
            <div className="hata-mesaji" role="alert">
              {listeHatasi}
            </div>
          )}

          {yukleniyor ? (
            <article className="kart" role="status" aria-live="polite">
              <p>Tekrarlayan kurallar yükleniyor...</p>
            </article>
          ) : sayfaVerisi.hata ? (
            <article className="kart hata-kutu" role="alert">
              <h2>Tekrarlayan kurallar yüklenemedi</h2>
              <p>{sayfaVerisi.hata}</p>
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
          ) : sayfaVerisi.kurallar.length === 0 ? (
            <article className="kart bos-durum">
              <h2>Henüz tekrarlayan işlem kuralı yok</h2>
              <p>
                Soldaki formdan kira, abonelik veya düzenli gelir kuralları
                ekleyebilirsiniz.
              </p>
            </article>
          ) : (
            <article className="kart tablo-karti">
              <div className="tablo-sarici">
                <table className="islem-tablosu">
                  <thead>
                    <tr>
                      <th>Açıklama / Kategori</th>
                      <th>Hesap</th>
                      <th>Gün</th>
                      <th>Dönem</th>
                      <th>Tutar</th>
                      <th>Durum</th>
                      <th>Eylemler</th>
                    </tr>
                  </thead>
                  <tbody>
                    {sayfaVerisi.kurallar.map((kural) => {
                      const mesgul = islemdekiId === kural.id
                      const onayBekliyor = silmeOnayiId === kural.id
                      return (
                        <tr key={kural.id}>
                          <td>
                            <strong>{kural.aciklama || kural.kategoriAd}</strong>
                            <div className="alan-ipucu">{kural.kategoriAd}</div>
                          </td>
                          <td>{kural.hesapAd}</td>
                          <td>Her ayın {kural.gun}.</td>
                          <td>
                            <div>
                              {kural.baslangicAyi}
                              {kural.bitisAyi ? ` → ${kural.bitisAyi}` : ' → süresiz'}
                            </div>
                            <div className="alan-ipucu">
                              Son: {kural.sonUretilenAy ?? 'Henüz yok'}
                            </div>
                          </td>
                          <td
                            className={
                              kural.tur === 'gelir' ? 'tutar-gelir' : 'tutar-gider'
                            }
                          >
                            {kural.tur === 'gelir' ? '+' : '-'}
                            {kurustanTlBicimle(kural.tutarKurus)}
                          </td>
                          <td>
                            <span
                              className={`butce-seviye-rozeti ${
                                kural.etkin ? 'seviye-normal' : 'seviye-uyari'
                              }`}
                            >
                              {kural.etkin ? 'Etkin' : 'Duraklatıldı'}
                            </span>
                          </td>
                          <td>
                            <div className="tablo-eylemler">
                              <button
                                type="button"
                                className="dugme ikincil kucuk"
                                onClick={() => duzenlemeyiBaslat(kural)}
                                disabled={mesgul}
                              >
                                Düzenle
                              </button>
                              <button
                                type="button"
                                className="dugme ikincil kucuk"
                                onClick={() => void durumDegistir(kural)}
                                disabled={mesgul}
                              >
                                {kural.etkin ? 'Duraklat' : 'Etkinleştir'}
                              </button>
                              {onayBekliyor ? (
                                <>
                                  <button
                                    type="button"
                                    className="dugme tehlike kucuk"
                                    onClick={() => void silmeyiOnayla(kural.id)}
                                    disabled={mesgul}
                                  >
                                    Onayla
                                  </button>
                                  <button
                                    type="button"
                                    className="dugme ikincil kucuk"
                                    onClick={() => setSilmeOnayiId(null)}
                                    disabled={mesgul}
                                  >
                                    Vazgeç
                                  </button>
                                </>
                              ) : (
                                <button
                                  type="button"
                                  className="dugme ikincil kucuk"
                                  onClick={() => setSilmeOnayiId(kural.id)}
                                  disabled={mesgul}
                                >
                                  Sil
                                </button>
                              )}
                            </div>
                          </td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
            </article>
          )}
        </div>
      </div>
    </section>
  )
}
