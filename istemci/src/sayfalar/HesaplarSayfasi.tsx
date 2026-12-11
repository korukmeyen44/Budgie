import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import {
  hesapGuncelle,
  hesaplariGetir,
  hesapOlustur,
  hesapSil,
} from '../api/hesaplar'
import { ApiHatasi } from '../api/istemci'
import { useOturum } from '../kancalar/useOturum'
import type { Hesap, HesapTuru } from '../tipler/hesap'
import {
  kurustanGirdiMetnine,
  kurustanTlBicimle,
  turkceAcilisBakiyesiKurusaCevir,
} from '../yardimcilar/para'

const TUR_ETIKETLERI: Record<HesapTuru, string> = {
  banka: 'Banka profili',
  nakit: 'Nakit',
  kredi: 'Kredi',
}

export function HesaplarSayfasi() {
  const { belirtec } = useOturum()

  const [hesaplar, setHesaplar] = useState<Hesap[]>([])
  const [yukleniyor, setYukleniyor] = useState<boolean>(() => Boolean(belirtec))
  const [listeHatasi, setListeHatasi] = useState<string | null>(null)
  const [seciliHesapId, setSeciliHesapId] = useState<number | null>(null)

  const [duzenlenenId, setDuzenlenenId] = useState<number | null>(null)
  const [ad, setAd] = useState('')
  const [tur, setTur] = useState<HesapTuru>('banka')
  const [acilisMetni, setAcilisMetni] = useState('0,00')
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
    hesaplariGetir(belirtec)
      .then((liste) => {
        if (iptal) {
          return
        }
        setHesaplar(liste)
        setListeHatasi(null)
        setSeciliHesapId((onceki) => {
          if (onceki !== null && liste.some((hesap) => hesap.id === onceki)) {
            return onceki
          }
          const ilkBanka = liste.find((hesap) => hesap.tur === 'banka')
          return ilkBanka?.id ?? liste[0]?.id ?? null
        })
      })
      .catch((yakalanan) => {
        if (iptal) {
          return
        }
        if (yakalanan instanceof ApiHatasi) {
          setListeHatasi(yakalanan.ayrinti)
        } else {
          setListeHatasi('Hesaplar yüklenirken beklenmeyen bir hata oluştu.')
        }
      })
      .finally(() => {
        if (!iptal) {
          setYukleniyor(false)
        }
      })

    return () => {
      iptal = true
    }
  }, [belirtec])

  async function listeyiYenile() {
    if (!belirtec) {
      return
    }
    setYukleniyor(true)
    setListeHatasi(null)
    try {
      const liste = await hesaplariGetir(belirtec)
      setHesaplar(liste)
      setSeciliHesapId((onceki) => {
        if (onceki !== null && liste.some((hesap) => hesap.id === onceki)) {
          return onceki
        }
        const ilkBanka = liste.find((hesap) => hesap.tur === 'banka')
        return ilkBanka?.id ?? liste[0]?.id ?? null
      })
    } catch (yakalanan) {
      if (yakalanan instanceof ApiHatasi) {
        setListeHatasi(yakalanan.ayrinti)
      } else {
        setListeHatasi('Hesaplar yüklenirken beklenmeyen bir hata oluştu.')
      }
    } finally {
      setYukleniyor(false)
    }
  }

  function formuSifirla() {
    setDuzenlenenId(null)
    setAd('')
    setTur('banka')
    setAcilisMetni('0,00')
    setFormHatasi(null)
  }

  function duzenlemeyiBaslat(hesap: Hesap) {
    setDuzenlenenId(hesap.id)
    setAd(hesap.ad)
    setTur(hesap.tur)
    setAcilisMetni(kurustanGirdiMetnine(hesap.acilisKurus))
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
      setFormHatasi('Lütfen hesap veya banka profili adını girin.')
      return
    }

    const acilisKurus = turkceAcilisBakiyesiKurusaCevir(acilisMetni)
    if (acilisKurus === null) {
      setFormHatasi('Geçerli bir açılış bakiyesi girin (ör. 1000,00 veya -250,50).')
      return
    }

    setKaydediliyor(true)
    try {
      if (duzenlenenId !== null) {
        const guncel = await hesapGuncelle(belirtec, duzenlenenId, {
          ad: temizAd,
          tur,
          acilisKurus,
        })
        setHesaplar((onceki) =>
          onceki.map((oge) => (oge.id === guncel.id ? guncel : oge)),
        )
        setSeciliHesapId(guncel.id)
      } else {
        const yeni = await hesapOlustur(belirtec, {
          ad: temizAd,
          tur,
          acilisKurus,
        })
        setHesaplar((onceki) => [...onceki, yeni])
        setSeciliHesapId(yeni.id)
      }
      formuSifirla()
    } catch (yakalanan) {
      if (yakalanan instanceof ApiHatasi) {
        setFormHatasi(yakalanan.ayrinti)
      } else {
        setFormHatasi('Hesap kaydedilirken beklenmeyen bir hata oluştu.')
      }
    } finally {
      setKaydediliyor(false)
    }
  }

  async function silmeyiOnayla(hesapId: number) {
    if (!belirtec) {
      return
    }
    setSiliniyorId(hesapId)
    setIslemHatasi(null)
    try {
      await hesapSil(belirtec, hesapId)
      setHesaplar((onceki) => {
        const kalanlar = onceki.filter((oge) => oge.id !== hesapId)
        setSeciliHesapId((mevcutSecim) => {
          if (mevcutSecim !== hesapId) {
            return mevcutSecim
          }
          const ilkBanka = kalanlar.find((oge) => oge.tur === 'banka')
          return ilkBanka?.id ?? kalanlar[0]?.id ?? null
        })
        return kalanlar
      })
      if (duzenlenenId === hesapId) {
        formuSifirla()
      }
      setSilmeOnayiId(null)
    } catch (yakalanan) {
      if (yakalanan instanceof ApiHatasi) {
        setIslemHatasi(yakalanan.ayrinti)
      } else {
        setIslemHatasi('Hesap silinirken beklenmeyen bir hata oluştu.')
      }
    } finally {
      setSiliniyorId(null)
    }
  }

  const toplamBakiyeKurus = useMemo(
    () => hesaplar.reduce((toplam, hesap) => toplam + hesap.guncelKurus, 0),
    [hesaplar],
  )

  const bankaProfiliSayisi = useMemo(
    () => hesaplar.filter((hesap) => hesap.tur === 'banka').length,
    [hesaplar],
  )

  const seciliHesap = useMemo(
    () => hesaplar.find((hesap) => hesap.id === seciliHesapId) ?? null,
    [hesaplar, seciliHesapId],
  )

  return (
    <section className="hesaplar-alani" aria-labelledby="hesaplar-basligi">
      <header className="sayfa-basligi">
        <div>
          <p className="kucuk-etiket">Hesap Yönetimi</p>
          <h1 id="hesaplar-basligi">Hesaplar ve banka profilleri</h1>
          <p className="aciklama">
            Nakit, kredi ve aynı bankadaki birden fazla hesabınız için ayrı profiller
            tanımlayın.
          </p>
        </div>
      </header>

      <div className="metrik-seridi">
        <article className="kart metrik-karti">
          <span className="metrik-etiket">Toplam güncel bakiye</span>
          <strong className="metrik-deger">{kurustanTlBicimle(toplamBakiyeKurus)}</strong>
        </article>
        <article className="kart metrik-karti">
          <span className="metrik-etiket">Toplam hesap</span>
          <strong className="metrik-deger">{hesaplar.length}</strong>
        </article>
        <article className="kart metrik-karti">
          <span className="metrik-etiket">Banka hesabı profili</span>
          <strong className="metrik-deger">{bankaProfiliSayisi}</strong>
        </article>
      </div>

      <div className="hesaplar-duzeni">
        <article className="kart">
          <h2>
            {duzenlenenId !== null
              ? 'Hesabı düzenle'
              : 'Yeni hesap veya banka profili'}
          </h2>
          <p className="aciklama">
            Aynı bankadaki Maaş ve Günlük gibi hesaplar için ayrı banka profilleri
            açabilirsiniz.
          </p>

          <form className="form" onSubmit={formGonder} noValidate>
            <div className="alan">
              <label htmlFor="hesap-ad">Hesap veya profil adı</label>
              <input
                id="hesap-ad"
                name="ad"
                type="text"
                placeholder="Örn. Maaş veya Günlük"
                value={ad}
                onChange={(olay) => setAd(olay.target.value)}
                disabled={kaydediliyor}
                maxLength={120}
                required
              />
            </div>

            <div className="alan">
              <label htmlFor="hesap-tur">Hesap türü</label>
              <select
                id="hesap-tur"
                name="tur"
                value={tur}
                onChange={(olay) => setTur(olay.target.value as HesapTuru)}
                disabled={kaydediliyor}
              >
                <option value="banka">Banka hesabı profili</option>
                <option value="nakit">Nakit</option>
                <option value="kredi">Kredi</option>
              </select>
            </div>

            <div className="alan">
              <label htmlFor="hesap-acilis">Açılış bakiyesi (TL)</label>
              <input
                id="hesap-acilis"
                name="acilisMetni"
                type="text"
                inputMode="decimal"
                value={acilisMetni}
                onChange={(olay) => setAcilisMetni(olay.target.value)}
                disabled={kaydediliyor}
                required
              />
              <span className="alan-ipucu">
                Örn. 1000,00 veya -250,50 (binlik ayırıcı nokta kullanmayın).
              </span>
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
                  : duzenlenenId !== null
                    ? 'Değişiklikleri kaydet'
                    : 'Hesap oluştur'}
              </button>

              {duzenlenenId !== null && (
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

          {yukleniyor ? (
            <article className="kart" role="status" aria-live="polite">
              <p>Hesaplar yükleniyor...</p>
            </article>
          ) : listeHatasi ? (
            <article className="kart hata-kutu" role="alert">
              <h2>Hesaplar yüklenemedi</h2>
              <p>{listeHatasi}</p>
              <div className="form-dugmeler">
                <button type="button" className="dugme ikincil" onClick={listeyiYenile}>
                  Tekrar dene
                </button>
              </div>
            </article>
          ) : hesaplar.length === 0 ? (
            <article className="kart bos-durum">
              <h2>Henüz kayıtlı hesabınız yok</h2>
              <p>
                Soldaki formdan nakit, kredi veya ilk banka hesabı profilinizi oluşturarak
                başlayabilirsiniz.
              </p>
            </article>
          ) : (
            <div className="hesap-kartlari">
              {hesaplar.map((hesap) => {
                const secili = hesap.id === seciliHesapId
                const onayBekliyor = silmeOnayiId === hesap.id
                const siliniyor = siliniyorId === hesap.id

                return (
                  <article
                    key={hesap.id}
                    className={secili ? 'kart hesap-karti secili' : 'kart hesap-karti'}
                  >
                    <div className="hesap-karti-ust">
                      <div>
                        <span className={`tur-rozeti tur-${hesap.tur}`}>
                          {TUR_ETIKETLERI[hesap.tur]}
                        </span>
                        <h3>{hesap.ad}</h3>
                      </div>

                      <div className="bakiye-blogu">
                        <span className="bakiye-etiket">Güncel bakiye</span>
                        <strong className="bakiye-deger">
                          {kurustanTlBicimle(hesap.guncelKurus)}
                        </strong>
                      </div>
                    </div>

                    <p className="hesap-alt-bilgi">
                      Açılış bakiyesi: {kurustanTlBicimle(hesap.acilisKurus)}
                    </p>

                    <div className="kart-eylemler">
                      <button
                        type="button"
                        className={secili ? 'dugme birincil kucuk' : 'dugme ikincil kucuk'}
                        onClick={() => setSeciliHesapId(hesap.id)}
                        aria-pressed={secili}
                      >
                        {secili ? 'Seçili profil' : 'Seç'}
                      </button>

                      <button
                        type="button"
                        className="dugme ikincil kucuk"
                        onClick={() => duzenlemeyiBaslat(hesap)}
                        disabled={siliniyor}
                      >
                        Düzenle
                      </button>

                      {hesap.tur === 'banka' && (
                        <Link
                          to={`/hesaplar/${hesap.id}/dokum-yukle`}
                          className="dugme ikincil kucuk"
                        >
                          Döküm yükle
                        </Link>
                      )}

                      {onayBekliyor ? (
                        <>
                          <button
                            type="button"
                            className="dugme tehlike kucuk"
                            onClick={() => silmeyiOnayla(hesap.id)}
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
                          onClick={() => setSilmeOnayiId(hesap.id)}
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

          {seciliHesap && (
            <article className="kart secili-profil-paneli" aria-live="polite">
              <p className="kucuk-etiket">Seçili Hesap / Profil</p>
              <h2>{seciliHesap.ad}</h2>
              <dl className="bilgi-listesi">
                <div>
                  <dt>Tür</dt>
                  <dd>{TUR_ETIKETLERI[seciliHesap.tur]}</dd>
                </div>
                <div>
                  <dt>Hesap kimliği</dt>
                  <dd>#{seciliHesap.id}</dd>
                </div>
                <div>
                  <dt>Güncel bakiye</dt>
                  <dd>{kurustanTlBicimle(seciliHesap.guncelKurus)}</dd>
                </div>
              </dl>
              <p className="profil-notu">
                {seciliHesap.tur === 'banka'
                  ? 'Bu banka hesabı profiline doğrudan Excel veya CSV hesap dökümü yükleyebilir ya da elle işlem ekleyebilirsiniz.'
                  : 'Bu hesaba doğrudan elle gelir ve gider işlemleri ekleyebilir ve hareketlerini inceleyebilirsiniz.'}
              </p>
              <div className="kart-alt-eylem">
                {seciliHesap.tur === 'banka' && (
                  <Link
                    to={`/hesaplar/${seciliHesap.id}/dokum-yukle`}
                    className="dugme birincil kucuk"
                  >
                    Hesap dökümü yükle
                  </Link>
                )}
                <Link
                  to={`/islemler?hesapId=${seciliHesap.id}`}
                  className="dugme ikincil kucuk"
                >
                  İşlemleri gör
                </Link>
                <Link
                  to={`/islemler/yeni?hesapId=${seciliHesap.id}`}
                  className={
                    seciliHesap.tur === 'banka'
                      ? 'dugme ikincil kucuk'
                      : 'dugme birincil kucuk'
                  }
                >
                  Elle işlem ekle
                </Link>
              </div>
            </article>
          )}
        </div>
      </div>
    </section>
  )
}
