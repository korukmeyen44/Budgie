import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router'
import { hesaplariGetir } from '../api/hesaplar'
import { islemGetir, islemGuncelle, islemOlustur } from '../api/islemler'
import { ApiHatasi } from '../api/istemci'
import { kategorileriGetir, kategoriOlustur } from '../api/kategoriler'
import { useOturum } from '../kancalar/useOturum'
import type { Hesap } from '../tipler/hesap'
import type { Kategori, KategoriTuru } from '../tipler/kategori'
import {
  kurustanGirdiMetnine,
  turkcePozitifTutarKurusaCevir,
} from '../yardimcilar/para'
import { bugununIsoTarihi } from '../yardimcilar/tarih'

interface BaslangicDurumu {
  anahtar: string
  hesaplar: Hesap[]
  kategoriler: Kategori[]
  hata: string | null
}

export function IslemFormuSayfasi() {
  const { id } = useParams<{ id?: string }>()
  const [searchParams] = useSearchParams()
  const navigate = useNavigate()
  const { belirtec } = useOturum()

  const duzenlemeModu = id !== undefined
  const gecersizKimlik = duzenlemeModu && !/^\d+$/.test(id ?? '')
  const duzenlenenId =
    duzenlemeModu && !gecersizKimlik ? Number(id) : null
  const onSeciliHesapParam = searchParams.get('hesapId')
  const onSeciliHesapId =
    onSeciliHesapParam && /^\d+$/.test(onSeciliHesapParam)
      ? Number(onSeciliHesapParam)
      : null

  const [yenileSayaci, setYenileSayaci] = useState(0)
  const yuklemeAnahtari = useMemo(() => {
    if (!belirtec || gecersizKimlik) {
      return ''
    }
    return `${belirtec}:${duzenlenenId ?? 'yeni'}:${onSeciliHesapId ?? ''}:${yenileSayaci}`
  }, [belirtec, gecersizKimlik, duzenlenenId, onSeciliHesapId, yenileSayaci])

  const [baslangic, setBaslangic] = useState<BaslangicDurumu>({
    anahtar: '',
    hesaplar: [],
    kategoriler: [],
    hata: null,
  })

  const [hesapId, setHesapId] = useState('')
  const [kategoriId, setKategoriId] = useState('')
  const [tutarMetni, setTutarMetni] = useState('')
  const [tarih, setTarih] = useState(() => bugununIsoTarihi())
  const [aciklama, setAciklama] = useState('')

  const [tutarHatasi, setTutarHatasi] = useState<string | null>(null)
  const [genelHata, setGenelHata] = useState<string | null>(null)
  const [kaydediliyor, setKaydediliyor] = useState(false)

  const [kategoriPaneliAcik, setKategoriPaneliAcik] = useState(false)
  const [yeniKatAd, setYeniKatAd] = useState('')
  const [yeniKatTur, setYeniKatTur] = useState<KategoriTuru>('gider')
  const [katHatasi, setKatHatasi] = useState<string | null>(null)
  const [katEkleniyor, setKatEkleniyor] = useState(false)

  useEffect(() => {
    if (!belirtec || gecersizKimlik) {
      return
    }

    let iptal = false
    Promise.all([
      hesaplariGetir(belirtec),
      kategorileriGetir(belirtec),
      duzenlenenId !== null ? islemGetir(belirtec, duzenlenenId) : Promise.resolve(null),
    ])
      .then(([hesapListesi, kategoriListesi, mevcutIslem]) => {
        if (iptal) {
          return
        }

        if (mevcutIslem) {
          setHesapId(String(mevcutIslem.hesapId))
          setKategoriId(String(mevcutIslem.kategoriId))
          setTutarMetni(kurustanGirdiMetnine(mevcutIslem.tutarKurus))
          setTarih(mevcutIslem.tarih)
          setAciklama(mevcutIslem.aciklama)
        } else {
          const secilecekHesap =
            onSeciliHesapId !== null &&
            hesapListesi.some((h) => h.id === onSeciliHesapId)
              ? onSeciliHesapId
              : hesapListesi[0]?.id
          setHesapId(secilecekHesap !== undefined ? String(secilecekHesap) : '')

          const varsayilanGider =
            kategoriListesi.find((k) => k.tur === 'gider') ?? kategoriListesi[0]
          setKategoriId(varsayilanGider ? String(varsayilanGider.id) : '')
          setTutarMetni('')
          setTarih(bugununIsoTarihi())
          setAciklama('')
        }

        setTutarHatasi(null)
        setGenelHata(null)
        setBaslangic({
          anahtar: yuklemeAnahtari,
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
            : 'İşlem formu verileri yüklenirken beklenmeyen bir hata oluştu.'
        setBaslangic({
          anahtar: yuklemeAnahtari,
          hesaplar: [],
          kategoriler: [],
          hata: mesaj,
        })
      })

    return () => {
      iptal = true
    }
  }, [belirtec, gecersizKimlik, duzenlenenId, onSeciliHesapId, yuklemeAnahtari])

  const yukleniyor =
    !gecersizKimlik && Boolean(belirtec) && baslangic.anahtar !== yuklemeAnahtari

  const gelirKategorileri = useMemo(
    () => baslangic.kategoriler.filter((k) => k.tur === 'gelir'),
    [baslangic.kategoriler],
  )
  const giderKategorileri = useMemo(
    () => baslangic.kategoriler.filter((k) => k.tur === 'gider'),
    [baslangic.kategoriler],
  )

  async function formGonder(olay: FormEvent<HTMLFormElement>) {
    olay.preventDefault()
    if (!belirtec) {
      return
    }

    setTutarHatasi(null)
    setGenelHata(null)

    const seciliHesap = Number(hesapId)
    if (!Number.isSafeInteger(seciliHesap) || seciliHesap <= 0) {
      setGenelHata('Lütfen geçerli bir hesap seçin.')
      return
    }

    const seciliKategori = Number(kategoriId)
    if (!Number.isSafeInteger(seciliKategori) || seciliKategori <= 0) {
      setGenelHata('Lütfen geçerli bir kategori seçin.')
      return
    }

    const tutarKurus = turkcePozitifTutarKurusaCevir(tutarMetni)
    if (tutarKurus === null) {
      setTutarHatasi('Geçerli bir tutar girin (ör. 1200,50)')
      return
    }

    if (!/^\d{4}-\d{2}-\d{2}$/.test(tarih)) {
      setGenelHata('Lütfen geçerli bir tarih seçin.')
      return
    }

    const girdi = {
      hesapId: seciliHesap,
      kategoriId: seciliKategori,
      tutarKurus,
      tarih,
      aciklama: aciklama.trim(),
    }

    setKaydediliyor(true)
    try {
      if (duzenlenenId !== null) {
        await islemGuncelle(belirtec, duzenlenenId, girdi)
      } else {
        await islemOlustur(belirtec, girdi)
      }
      navigate('/islemler')
    } catch (yakalanan) {
      if (yakalanan instanceof ApiHatasi) {
        setGenelHata(yakalanan.ayrinti)
      } else {
        setGenelHata('İşlem kaydedilirken beklenmeyen bir hata oluştu.')
      }
    } finally {
      setKaydediliyor(false)
    }
  }

  async function ozelKategoriEkle() {
    if (!belirtec) {
      return
    }
    setKatHatasi(null)

    const temizAd = yeniKatAd.trim()
    if (!temizAd) {
      setKatHatasi('Lütfen yeni kategori adını girin.')
      return
    }

    setKatEkleniyor(true)
    try {
      const eklenen = await kategoriOlustur(belirtec, {
        ad: temizAd,
        tur: yeniKatTur,
      })
      setBaslangic((onceki) => ({
        ...onceki,
        kategoriler: [...onceki.kategoriler, eklenen],
      }))
      setKategoriId(String(eklenen.id))
      setYeniKatAd('')
      setKategoriPaneliAcik(false)
    } catch (yakalanan) {
      if (yakalanan instanceof ApiHatasi) {
        setKatHatasi(yakalanan.ayrinti)
      } else {
        setKatHatasi('Kategori eklenirken beklenmeyen bir hata oluştu.')
      }
    } finally {
      setKatEkleniyor(false)
    }
  }

  if (gecersizKimlik) {
    return (
      <section className="islem-form-alani">
        <article className="kart hata-kutu" role="alert">
          <h1>Geçersiz işlem kimliği</h1>
          <p>Düzenlemek istediğiniz işlem numarası geçerli değil.</p>
          <div className="form-dugmeler">
            <Link to="/islemler" className="dugme ikincil">
              İşlemlere dön
            </Link>
          </div>
        </article>
      </section>
    )
  }

  return (
    <section className="islem-form-alani" aria-labelledby="islem-form-basligi">
      <header className="sayfa-basligi sayfa-basligi-satir">
        <div>
          <p className="kucuk-etiket">
            {duzenlemeModu ? 'İşlem Düzenleme' : 'Yeni İşlem'}
          </p>
          <h1 id="islem-form-basligi">
            {duzenlemeModu ? 'İşlemi güncelle' : 'Elle işlem ekle'}
          </h1>
        </div>

        <Link to="/islemler" className="dugme ikincil">
          Listeye dön
        </Link>
      </header>

      {yukleniyor ? (
        <article className="kart" role="status" aria-live="polite">
          <p>Form bilgileri yükleniyor...</p>
        </article>
      ) : baslangic.hata ? (
        <article className="kart hata-kutu" role="alert">
          <h2>İşlem bilgileri yüklenemedi</h2>
          <p>{baslangic.hata}</p>
          <div className="form-dugmeler">
            <button
              type="button"
              className="dugme ikincil"
              onClick={() => setYenileSayaci((s) => s + 1)}
            >
              Tekrar dene
            </button>
            <Link to="/islemler" className="dugme ikincil">
              İşlemlere dön
            </Link>
          </div>
        </article>
      ) : baslangic.hesaplar.length === 0 ? (
        <article className="kart bos-durum">
          <h2>Önce bir hesap oluşturmalısınız</h2>
          <p>
            İşlem ekleyebilmek için nakit, kredi veya banka türlerinden en az bir hesabınız
            olmalıdır.
          </p>
          <div className="kart-alt-eylem">
            <Link to="/hesaplar" className="dugme birincil">
              Hesap oluşturmaya git
            </Link>
          </div>
        </article>
      ) : (
        <div className="islem-form-duzeni">
          <article className="kart">
            <form className="form form-sifir" onSubmit={formGonder} noValidate>
              <div className="alan">
                <label htmlFor="islem-hesap">Hesap</label>
                <select
                  id="islem-hesap"
                  name="hesapId"
                  value={hesapId}
                  onChange={(olay) => setHesapId(olay.target.value)}
                  disabled={kaydediliyor}
                  required
                >
                  {baslangic.hesaplar.map((hesap) => (
                    <option key={hesap.id} value={hesap.id}>
                      {hesap.ad} ({hesap.tur})
                    </option>
                  ))}
                </select>
              </div>

              <div className="alan">
                <div className="alan-baslik-satir">
                  <label htmlFor="islem-kategori">Kategori</label>
                  <button
                    type="button"
                    className="baglanti-dugme"
                    onClick={() => setKategoriPaneliAcik((acik) => !acik)}
                  >
                    {kategoriPaneliAcik ? 'Kapat' : '+ Yeni özel kategori'}
                  </button>
                </div>

                {baslangic.kategoriler.length === 0 ? (
                  <p className="alan-ipucu">
                    Henüz kategori yok. Sağdaki düğmeden özel kategori ekleyebilirsiniz.
                  </p>
                ) : (
                  <select
                    id="islem-kategori"
                    name="kategoriId"
                    value={kategoriId}
                    onChange={(olay) => setKategoriId(olay.target.value)}
                    disabled={kaydediliyor}
                    required
                  >
                    {giderKategorileri.length > 0 && (
                      <optgroup label="Gider kategorileri">
                        {giderKategorileri.map((kat) => (
                          <option key={kat.id} value={kat.id}>
                            {kat.ad} ({kat.varsayilan ? 'Varsayılan' : 'Özel'})
                          </option>
                        ))}
                      </optgroup>
                    )}
                    {gelirKategorileri.length > 0 && (
                      <optgroup label="Gelir kategorileri">
                        {gelirKategorileri.map((kat) => (
                          <option key={kat.id} value={kat.id}>
                            {kat.ad} ({kat.varsayilan ? 'Varsayılan' : 'Özel'})
                          </option>
                        ))}
                      </optgroup>
                    )}
                  </select>
                )}
              </div>

              {kategoriPaneliAcik && (
                <div className="hizli-kategori-kutu">
                  <h3>Yeni özel kategori ekle</h3>
                  <div className="hizli-kategori-satir">
                    <div className="alan">
                      <label htmlFor="yeni-kat-ad">Kategori adı</label>
                      <input
                        id="yeni-kat-ad"
                        type="text"
                        placeholder="Örn. Kahve veya Freelance"
                        value={yeniKatAd}
                        onChange={(olay) => setYeniKatAd(olay.target.value)}
                        disabled={katEkleniyor}
                        maxLength={120}
                      />
                    </div>

                    <div className="alan">
                      <label htmlFor="yeni-kat-tur">Tür</label>
                      <select
                        id="yeni-kat-tur"
                        value={yeniKatTur}
                        onChange={(olay) =>
                          setYeniKatTur(olay.target.value as KategoriTuru)
                        }
                        disabled={katEkleniyor}
                      >
                        <option value="gider">Gider</option>
                        <option value="gelir">Gelir</option>
                      </select>
                    </div>
                  </div>

                  {katHatasi && (
                    <div className="hata-mesaji" role="alert">
                      {katHatasi}
                    </div>
                  )}

                  <div className="form-dugmeler">
                    <button
                      type="button"
                      className="dugme ikincil kucuk"
                      onClick={ozelKategoriEkle}
                      disabled={katEkleniyor}
                    >
                      {katEkleniyor ? 'Ekleniyor...' : 'Kategoriyi ekle'}
                    </button>
                  </div>
                </div>
              )}

              <div className="alan">
                <label htmlFor="islem-tutar">Tutar (TL)</label>
                <input
                  id="islem-tutar"
                  name="tutarMetni"
                  type="text"
                  inputMode="decimal"
                  placeholder="Örn. 12,50"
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
                <span className="alan-ipucu">
                  Ondalık ayırıcı olarak virgül kullanın; binlik nokta girmeyin.
                </span>
                {tutarHatasi && (
                  <p className="alan-hata" role="alert">
                    {tutarHatasi}
                  </p>
                )}
              </div>

              <div className="alan">
                <label htmlFor="islem-tarih">Tarih</label>
                <input
                  id="islem-tarih"
                  name="tarih"
                  type="date"
                  value={tarih}
                  onChange={(olay) => setTarih(olay.target.value)}
                  disabled={kaydediliyor}
                  required
                />
              </div>

              <div className="alan">
                <label htmlFor="islem-aciklama">Açıklama</label>
                <input
                  id="islem-aciklama"
                  name="aciklama"
                  type="text"
                  placeholder="İsteğe bağlı açıklama"
                  value={aciklama}
                  onChange={(olay) => setAciklama(olay.target.value)}
                  disabled={kaydediliyor}
                  maxLength={500}
                />
              </div>

              {genelHata && (
                <div className="hata-mesaji" role="alert">
                  {genelHata}
                </div>
              )}

              <div className="form-dugmeler">
                <button
                  type="submit"
                  className="dugme birincil"
                  disabled={kaydediliyor || baslangic.kategoriler.length === 0}
                >
                  {kaydediliyor
                    ? 'Kaydediliyor...'
                    : duzenlemeModu
                      ? 'Değişiklikleri kaydet'
                      : 'İşlemi kaydet'}
                </button>
                <Link to="/islemler" className="dugme ikincil">
                  İptal
                </Link>
              </div>
            </form>
          </article>
        </div>
      )}
    </section>
  )
}
