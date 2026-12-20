import { useEffect, useState, type FormEvent } from 'react'
import { ApiHatasi } from '../api/istemci'
import {
  yonetimKategoriGuncelle,
  yonetimKategorileriGetir,
  yonetimKategoriOlustur,
  yonetimKategoriSil,
  yonetimOzetGetir,
} from '../api/yonetim'
import { useOturum } from '../kancalar/useOturum'
import type { KategoriTuru } from '../tipler/kategori'
import type { YonetimKategori, YonetimOzet } from '../tipler/yonetim'

interface YonetimDurumu {
  anahtar: string
  ozet: YonetimOzet | null
  kategoriler: YonetimKategori[]
  hata: string | null
}

export function YonetimPaneli() {
  const { belirtec } = useOturum()
  const [yenileSayaci, setYenileSayaci] = useState(0)
  const yuklemeAnahtari = belirtec ? `${belirtec}:${yenileSayaci}` : ''

  const [durum, setDurum] = useState<YonetimDurumu>({
    anahtar: '',
    ozet: null,
    kategoriler: [],
    hata: null,
  })

  const [duzenlenen, setDuzenlenen] = useState<YonetimKategori | null>(null)
  const [ad, setAd] = useState('')
  const [tur, setTur] = useState<KategoriTuru>('gider')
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
    Promise.all([yonetimOzetGetir(belirtec), yonetimKategorileriGetir(belirtec)])
      .then(([ozet, kategoriler]) => {
        if (!iptal) {
          setDurum({
            anahtar: yuklemeAnahtari,
            ozet,
            kategoriler,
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
            : 'Yönetim paneli verileri yüklenirken beklenmeyen bir hata oluştu.'
        setDurum({
          anahtar: yuklemeAnahtari,
          ozet: null,
          kategoriler: [],
          hata: mesaj,
        })
      })

    return () => {
      iptal = true
    }
  }, [belirtec, yuklemeAnahtari])

  const yukleniyor = Boolean(belirtec) && durum.anahtar !== yuklemeAnahtari

  function formuSifirla() {
    setDuzenlenen(null)
    setAd('')
    setTur('gider')
    setFormHatasi(null)
  }

  function duzenlemeyiBaslat(kategori: YonetimKategori) {
    setDuzenlenen(kategori)
    setAd(kategori.ad)
    setTur(kategori.tur)
    setFormHatasi(null)
    setIslemHatasi(null)
  }

  async function formGonder(olay: FormEvent<HTMLFormElement>) {
    olay.preventDefault()
    if (!belirtec) {
      return
    }
    setFormHatasi(null)
    setIslemHatasi(null)

    const temizAd = ad.trim()
    if (!temizAd) {
      setFormHatasi('Lütfen varsayılan kategori adını girin.')
      return
    }

    setKaydediliyor(true)
    try {
      if (duzenlenen !== null) {
        await yonetimKategoriGuncelle(belirtec, duzenlenen.id, {
          ad: temizAd,
          tur,
        })
      } else {
        await yonetimKategoriOlustur(belirtec, {
          ad: temizAd,
          tur,
        })
      }
      formuSifirla()
      setYenileSayaci((s) => s + 1)
    } catch (yakalanan) {
      if (yakalanan instanceof ApiHatasi) {
        setFormHatasi(yakalanan.ayrinti)
      } else {
        setFormHatasi('Kategori kaydedilirken beklenmeyen bir hata oluştu.')
      }
    } finally {
      setKaydediliyor(false)
    }
  }

  async function silmeyiOnayla(kategoriId: number) {
    if (!belirtec) {
      return
    }
    setSiliniyorId(kategoriId)
    setIslemHatasi(null)
    try {
      await yonetimKategoriSil(belirtec, kategoriId)
      if (duzenlenen?.id === kategoriId) {
        formuSifirla()
      }
      setSilmeOnayiId(null)
      setYenileSayaci((s) => s + 1)
    } catch (yakalanan) {
      if (yakalanan instanceof ApiHatasi) {
        setIslemHatasi(yakalanan.ayrinti)
      } else {
        setIslemHatasi('Kategori silinirken beklenmeyen bir hata oluştu.')
      }
    } finally {
      setSiliniyorId(null)
    }
  }

  const ozet = durum.ozet

  return (
    <section className="yonetim-alani" aria-labelledby="yonetim-basligi">
      <header className="sayfa-basligi">
        <div>
          <p className="kucuk-etiket">Yönetici Paneli</p>
          <h1 id="yonetim-basligi">Varsayılan kategoriler ve anonim sistem özeti</h1>
          <p className="aciklama">
            Tüm kullanıcıların ortak eriştiği varsayılan kategorileri yönetin ve kişisel
            finans kayıtlarını görmeden sistem istatistiklerini izleyin.
          </p>
        </div>
      </header>

      <article className="kart yonetim-gizlilik-notu" role="note">
        <strong>Gizlilik sınırı:</strong> Yönetici rolü kullanıcıların kişisel
        hesaplarına, işlem tutarlarına, açıklamalarına ve bütçelerine erişemez;
        yalnızca anonim toplam sayılar görüntülenir.
      </article>

      {yukleniyor ? (
        <article className="kart" role="status" aria-live="polite">
          <p>Yönetim verileri yükleniyor...</p>
        </article>
      ) : durum.hata ? (
        <article className="kart hata-kutu" role="alert">
          <h2>Yönetim verileri yüklenemedi</h2>
          <p>{durum.hata}</p>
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
      ) : (
        <>
          {ozet && (
            <div className="metrik-seridi">
              <article className="kart metrik-karti">
                <span className="metrik-etiket">Toplam kullanıcı</span>
                <strong className="metrik-deger">{ozet.toplamKullanici}</strong>
                <span className="metrik-alt">
                  {ozet.normalKullaniciSayisi} kullanıcı · {ozet.yoneticiSayisi} yönetici
                </span>
              </article>

              <article className="kart metrik-karti">
                <span className="metrik-etiket">Tanımlı hesaplar</span>
                <strong className="metrik-deger">{ozet.toplamHesap}</strong>
                <span className="metrik-alt">
                  {ozet.bankaHesapSayisi} banka · {ozet.nakitHesapSayisi} nakit ·{' '}
                  {ozet.krediHesapSayisi} kredi
                </span>
              </article>

              <article className="kart metrik-karti">
                <span className="metrik-etiket">Kategoriler</span>
                <strong className="metrik-deger">
                  {ozet.varsayilanKategoriSayisi + ozet.ozelKategoriSayisi}
                </strong>
                <span className="metrik-alt">
                  {ozet.varsayilanKategoriSayisi} varsayılan · {ozet.ozelKategoriSayisi}{' '}
                  özel
                </span>
              </article>

              <article className="kart metrik-karti">
                <span className="metrik-etiket">İşlem / Bütçe / Döküm</span>
                <strong className="metrik-deger">{ozet.toplamIslem}</strong>
                <span className="metrik-alt">
                  {ozet.toplamButce} bütçe · {ozet.toplamIceAktarma} döküm aktarımı
                </span>
              </article>
            </div>
          )}

          <div className="hesaplar-duzeni">
            <article className="kart">
              <h2>
                {duzenlenen
                  ? 'Varsayılan kategoriyi düzenle'
                  : 'Yeni varsayılan kategori'}
              </h2>
              <p className="aciklama">
                Burada eklenen kategoriler tüm kullanıcıların işlem ve bütçe formlarında
                görünür.
              </p>

              <form className="form" onSubmit={formGonder} noValidate>
                <div className="alan">
                  <label htmlFor="yonetim-kat-ad">Kategori adı</label>
                  <input
                    id="yonetim-kat-ad"
                    type="text"
                    placeholder="Örn. Eğitim veya Kira"
                    value={ad}
                    onChange={(olay) => setAd(olay.target.value)}
                    disabled={kaydediliyor}
                    maxLength={120}
                    required
                  />
                </div>

                <div className="alan">
                  <label htmlFor="yonetim-kat-tur">Tür</label>
                  <select
                    id="yonetim-kat-tur"
                    value={tur}
                    onChange={(olay) => setTur(olay.target.value as KategoriTuru)}
                    disabled={kaydediliyor || (duzenlenen !== null && !duzenlenen.silinebilir)}
                  >
                    <option value="gider">Gider</option>
                    <option value="gelir">Gelir</option>
                  </select>
                  {duzenlenen !== null && !duzenlenen.silinebilir && (
                    <span className="alan-ipucu">
                      İşlem veya bütçede kullanıldığı için türü değiştirilemez.
                    </span>
                  )}
                </div>

                {formHatasi && (
                  <div className="hata-mesaji" role="alert">
                    {formHatasi}
                  </div>
                )}

                <div className="form-dugmeler">
                  <button type="submit" className="dugme birincil" disabled={kaydediliyor}>
                    {kaydediliyor
                      ? 'Kaydediliyor...'
                      : duzenlenen
                        ? 'Değişiklikleri kaydet'
                        : 'Varsayılan kategori ekle'}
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
              {islemHatasi && (
                <div className="hata-mesaji" role="alert">
                  {islemHatasi}
                </div>
              )}

              {durum.kategoriler.length === 0 ? (
                <article className="kart bos-durum">
                  <h2>Henüz varsayılan kategori yok</h2>
                  <p>
                    Soldaki formdan kullanıcılar için ilk ortak gelir veya gider
                    kategorisini ekleyebilirsiniz.
                  </p>
                </article>
              ) : (
                <div className="hesap-kartlari">
                  {durum.kategoriler.map((kategori) => {
                    const onayBekliyor = silmeOnayiId === kategori.id
                    const siliniyor = siliniyorId === kategori.id

                    return (
                      <article key={kategori.id} className="kart">
                        <div className="hesap-karti-ust">
                          <div>
                            <span className={`tur-rozeti tur-${kategori.tur}`}>
                              {kategori.tur === 'gelir' ? 'Gelir' : 'Gider'}
                            </span>
                            <h3>{kategori.ad}</h3>
                          </div>

                          <span className="kategori-harcama-adet">
                            {kategori.islemSayisi} işlem · {kategori.butceSayisi} bütçe ·{' '}
                            {kategori.tekrarlayanSayisi} tekrarlayan
                          </span>
                        </div>

                        <div className="kart-eylemler">
                          <button
                            type="button"
                            className="dugme ikincil kucuk"
                            onClick={() => duzenlemeyiBaslat(kategori)}
                            disabled={siliniyor}
                          >
                            Düzenle
                          </button>

                          {kategori.silinebilir &&
                            (onayBekliyor ? (
                              <>
                                <button
                                  type="button"
                                  className="dugme tehlike kucuk"
                                  onClick={() => silmeyiOnayla(kategori.id)}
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
                                onClick={() => setSilmeOnayiId(kategori.id)}
                                disabled={siliniyor}
                              >
                                Sil
                              </button>
                            ))}
                        </div>
                      </article>
                    )
                  })}
                </div>
              )}
            </div>
          </div>
        </>
      )}
    </section>
  )
}
