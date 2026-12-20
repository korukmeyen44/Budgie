import { useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { hesaplariGetir } from '../api/hesaplar'
import {
  islemEslesmeGuncelle,
  islemleriCsvIndir,
  islemleriGetir,
  islemSil,
} from '../api/islemler'
import { ApiHatasi } from '../api/istemci'
import { kategorileriGetir } from '../api/kategoriler'
import { tekrarlayanlariGetir } from '../api/tekrarlayan'
import { useOturum } from '../kancalar/useOturum'
import type { Hesap } from '../tipler/hesap'
import type { IslemListeYaniti, IslemSuzgecleri } from '../tipler/islem'
import type { Kategori, KategoriTuru } from '../tipler/kategori'
import type { TekrarlayanIslem } from '../tipler/tekrarlayan'
import { kurustanTlBicimle } from '../yardimcilar/para'
import { isoTarihBicimle } from '../yardimcilar/tarih'

const VARSAYILAN_BOYUT = 20

function pozitifTamSayiCoz(deger: string | null): number | undefined {
  if (!deger || !/^\d+$/.test(deger)) {
    return undefined
  }
  const sayi = Number(deger)
  return Number.isSafeInteger(sayi) && sayi > 0 ? sayi : undefined
}

function turCoz(deger: string | null): KategoriTuru | undefined {
  if (deger === 'gelir' || deger === 'gider') {
    return deger
  }
  return undefined
}

function eslendiCoz(deger: string | null): boolean | undefined {
  if (deger === 'true') {
    return true
  }
  if (deger === 'false') {
    return false
  }
  return undefined
}

interface ListeSonucu {
  anahtar: string
  veri: IslemListeYaniti | null
  hata: string | null
}

interface ReferansVerisi {
  yuklendi: boolean
  hesaplar: Hesap[]
  kategoriler: Kategori[]
  tekrarlayanlar: TekrarlayanIslem[]
}

export function IslemlerSayfasi() {
  const { belirtec } = useOturum()
  const [searchParams, setSearchParams] = useSearchParams()

  const baslangic = searchParams.get('baslangic') ?? ''
  const bitis = searchParams.get('bitis') ?? ''
  const hesapId = pozitifTamSayiCoz(searchParams.get('hesapId'))
  const kategoriId = pozitifTamSayiCoz(searchParams.get('kategoriId'))
  const tur = turCoz(searchParams.get('tur'))
  const eslendi = eslendiCoz(searchParams.get('eslendi'))
  const sayfa = pozitifTamSayiCoz(searchParams.get('sayfa')) ?? 1
  const boyut = pozitifTamSayiCoz(searchParams.get('boyut')) ?? VARSAYILAN_BOYUT

  const [yenileSayaci, setYenileSayaci] = useState(0)
  const [referanslar, setReferanslar] = useState<ReferansVerisi>({
    yuklendi: false,
    hesaplar: [],
    kategoriler: [],
    tekrarlayanlar: [],
  })
  const [listeSonucu, setListeSonucu] = useState<ListeSonucu>({
    anahtar: '',
    veri: null,
    hata: null,
  })
  const [silmeOnayiId, setSilmeOnayiId] = useState<number | null>(null)
  const [siliniyorId, setSiliniyorId] = useState<number | null>(null)
  const [eslesmeDuzenlenenId, setEslesmeDuzenlenenId] = useState<number | null>(null)
  const [seciliKuralId, setSeciliKuralId] = useState('')
  const [eslesmeIsleniyorId, setEslesmeIsleniyorId] = useState<number | null>(null)
  const [csvIndiriliyor, setCsvIndiriliyor] = useState(false)
  const [islemHatasi, setIslemHatasi] = useState<string | null>(null)

  const suzgecler: IslemSuzgecleri = useMemo(
    () => ({
      baslangic: baslangic || undefined,
      bitis: bitis || undefined,
      hesapId,
      kategoriId,
      tur,
      eslendi,
      sayfa,
      boyut,
    }),
    [baslangic, bitis, hesapId, kategoriId, tur, eslendi, sayfa, boyut],
  )

  const sorguAnahtari = useMemo(
    () =>
      belirtec
        ? JSON.stringify({ belirtec, suzgecler, yenileSayaci })
        : '',
    [belirtec, suzgecler, yenileSayaci],
  )

  useEffect(() => {
    if (!belirtec) {
      return
    }

    let iptal = false
    Promise.all([
      hesaplariGetir(belirtec),
      kategorileriGetir(belirtec),
      tekrarlayanlariGetir(belirtec),
    ])
      .then(([hesapListesi, kategoriListesi, tekrarlayanListesi]) => {
        if (!iptal) {
          setReferanslar({
            yuklendi: true,
            hesaplar: hesapListesi,
            kategoriler: kategoriListesi,
            tekrarlayanlar: tekrarlayanListesi,
          })
        }
      })
      .catch(() => {
        if (!iptal) {
          setReferanslar((onceki) => ({ ...onceki, yuklendi: true }))
        }
      })

    return () => {
      iptal = true
    }
  }, [belirtec])

  useEffect(() => {
    if (!belirtec) {
      return
    }

    let iptal = false
    islemleriGetir(belirtec, suzgecler)
      .then((yanit) => {
        if (!iptal) {
          setListeSonucu({
            anahtar: sorguAnahtari,
            veri: yanit,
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
            : 'İşlemler yüklenirken beklenmeyen bir hata oluştu.'
        setListeSonucu({
          anahtar: sorguAnahtari,
          veri: null,
          hata: mesaj,
        })
      })

    return () => {
      iptal = true
    }
  }, [belirtec, suzgecler, sorguAnahtari])

  const yukleniyor = Boolean(belirtec) && listeSonucu.anahtar !== sorguAnahtari
  const veri = listeSonucu.veri
  const listeHatasi = listeSonucu.hata
  const suzgecEtkin = Boolean(
    baslangic ||
      bitis ||
      hesapId !== undefined ||
      kategoriId !== undefined ||
      tur ||
      eslendi !== undefined,
  )

  function suzgecGuncelle(
    degisiklikler: Record<string, string | undefined>,
    sayfaSifirla = true,
  ) {
    const sonraki = new URLSearchParams(searchParams)
    for (const [anahtar, deger] of Object.entries(degisiklikler)) {
      if (deger) {
        sonraki.set(anahtar, deger)
      } else {
        sonraki.delete(anahtar)
      }
    }
    if (sayfaSifirla) {
      sonraki.delete('sayfa')
    }
    setSearchParams(sonraki)
  }

  function suzgecleriTemizle() {
    const sonraki = new URLSearchParams()
    if (boyut !== VARSAYILAN_BOYUT) {
      sonraki.set('boyut', String(boyut))
    }
    setSearchParams(sonraki)
  }

  function sayfayaGit(hedefSayfa: number) {
    const sonraki = new URLSearchParams(searchParams)
    if (hedefSayfa <= 1) {
      sonraki.delete('sayfa')
    } else {
      sonraki.set('sayfa', String(hedefSayfa))
    }
    setSearchParams(sonraki)
  }

  async function eslesmeKaydet(islemId: number, yeniEslendi: boolean, kuralId: number | null) {
    if (!belirtec) {
      return
    }
    setEslesmeIsleniyorId(islemId)
    setIslemHatasi(null)
    try {
      await islemEslesmeGuncelle(belirtec, islemId, {
        eslendi: yeniEslendi,
        tekrarlayanIslemId: yeniEslendi ? kuralId : null,
      })
      setEslesmeDuzenlenenId(null)
      setSeciliKuralId('')
      setYenileSayaci((s) => s + 1)
    } catch (yakalanan) {
      if (yakalanan instanceof ApiHatasi) {
        setIslemHatasi(yakalanan.ayrinti)
      } else {
        setIslemHatasi('Eşlenme durumu güncellenirken beklenmeyen bir hata oluştu.')
      }
    } finally {
      setEslesmeIsleniyorId(null)
    }
  }

  async function silmeyiOnayla(islemId: number) {
    if (!belirtec) {
      return
    }
    setSiliniyorId(islemId)
    setIslemHatasi(null)
    try {
      await islemSil(belirtec, islemId)
      setSilmeOnayiId(null)
      if (veri && veri.ogeler.length === 1 && sayfa > 1) {
        sayfayaGit(sayfa - 1)
      } else {
        setYenileSayaci((s) => s + 1)
      }
    } catch (yakalanan) {
      if (yakalanan instanceof ApiHatasi) {
        setIslemHatasi(yakalanan.ayrinti)
      } else {
        setIslemHatasi('İşlem silinirken beklenmeyen bir hata oluştu.')
      }
    } finally {
      setSiliniyorId(null)
    }
  }

  async function csvIndir() {
    if (!belirtec) {
      return
    }
    setCsvIndiriliyor(true)
    setIslemHatasi(null)
    try {
      const dosya = await islemleriCsvIndir(belirtec, {
        baslangic: baslangic || undefined,
        bitis: bitis || undefined,
        hesapId,
        kategoriId,
        tur,
        eslendi,
      })
      const nesneUrl = URL.createObjectURL(dosya)
      try {
        const baglanti = document.createElement('a')
        baglanti.href = nesneUrl
        baglanti.download = 'budgie-islemler.csv'
        document.body.appendChild(baglanti)
        baglanti.click()
        baglanti.remove()
      } finally {
        URL.revokeObjectURL(nesneUrl)
      }
    } catch (yakalanan) {
      if (yakalanan instanceof ApiHatasi) {
        setIslemHatasi(yakalanan.ayrinti)
      } else {
        setIslemHatasi('CSV dosyası indirilirken beklenmeyen bir hata oluştu.')
      }
    } finally {
      setCsvIndiriliyor(false)
    }
  }

  const yeniIslemBaglantisi =
    hesapId !== undefined ? `/islemler/yeni?hesapId=${hesapId}` : '/islemler/yeni'

  return (
    <section className="islemler-alani" aria-labelledby="islemler-basligi">
      <header className="sayfa-basligi sayfa-basligi-satir">
        <div>
          <p className="kucuk-etiket">Gelir ve Giderler</p>
          <h1 id="islemler-basligi">İşlemler</h1>
          <p className="aciklama">
            İşlemlerinizi tarih aralığı, hesap, kategori ve türe göre süzüp
            yönetebilirsiniz.
          </p>
        </div>

        <div className="sayfa-basligi-eylemler">
          <button
            type="button"
            className="dugme ikincil"
            onClick={() => void csvIndir()}
            disabled={csvIndiriliyor}
          >
            {csvIndiriliyor ? 'İndiriliyor…' : 'CSV indir'}
          </button>
          <Link to={yeniIslemBaglantisi} className="dugme birincil">
            Yeni işlem ekle
          </Link>
        </div>
      </header>

      <section className="kart" aria-label="İşlem süzgeçleri">
        <div className="suzgec-izgara">
          <div className="alan">
            <label htmlFor="suzgec-baslangic">Başlangıç tarihi</label>
            <input
              id="suzgec-baslangic"
              type="date"
              value={baslangic}
              onChange={(olay) =>
                suzgecGuncelle({ baslangic: olay.target.value || undefined })
              }
            />
          </div>

          <div className="alan">
            <label htmlFor="suzgec-bitis">Bitiş tarihi</label>
            <input
              id="suzgec-bitis"
              type="date"
              value={bitis}
              onChange={(olay) =>
                suzgecGuncelle({ bitis: olay.target.value || undefined })
              }
            />
          </div>

          <div className="alan">
            <label htmlFor="suzgec-hesap">Hesap</label>
            <select
              id="suzgec-hesap"
              value={hesapId !== undefined ? String(hesapId) : ''}
              onChange={(olay) =>
                suzgecGuncelle({ hesapId: olay.target.value || undefined })
              }
              disabled={!referanslar.yuklendi}
            >
              <option value="">Tüm hesaplar</option>
              {referanslar.hesaplar.map((hesap) => (
                <option key={hesap.id} value={hesap.id}>
                  {hesap.ad}
                </option>
              ))}
            </select>
          </div>

          <div className="alan">
            <label htmlFor="suzgec-kategori">Kategori</label>
            <select
              id="suzgec-kategori"
              value={kategoriId !== undefined ? String(kategoriId) : ''}
              onChange={(olay) =>
                suzgecGuncelle({ kategoriId: olay.target.value || undefined })
              }
              disabled={!referanslar.yuklendi}
            >
              <option value="">Tüm kategoriler</option>
              {referanslar.kategoriler.map((kategori) => (
                <option key={kategori.id} value={kategori.id}>
                  {kategori.ad} ({kategori.tur === 'gelir' ? 'Gelir' : 'Gider'})
                </option>
              ))}
            </select>
          </div>

          <div className="alan">
            <label htmlFor="suzgec-tur">Tür</label>
            <select
              id="suzgec-tur"
              value={tur ?? ''}
              onChange={(olay) =>
                suzgecGuncelle({ tur: olay.target.value || undefined })
              }
            >
              <option value="">Tümü</option>
              <option value="gelir">Gelir</option>
              <option value="gider">Gider</option>
            </select>
          </div>

          <div className="alan">
            <label htmlFor="suzgec-eslendi">Durum</label>
            <select
              id="suzgec-eslendi"
              value={eslendi === undefined ? '' : String(eslendi)}
              onChange={(olay) =>
                suzgecGuncelle({ eslendi: olay.target.value || undefined })
              }
            >
              <option value="">Tümü</option>
              <option value="false">Hesaplamaya dahil</option>
              <option value="true">Eşlendi</option>
            </select>
          </div>

          <div className="alan">
            <label htmlFor="suzgec-boyut">Sayfa boyutu</label>
            <select
              id="suzgec-boyut"
              value={String(boyut)}
              onChange={(olay) =>
                suzgecGuncelle({
                  boyut:
                    olay.target.value === String(VARSAYILAN_BOYUT)
                      ? undefined
                      : olay.target.value,
                })
              }
            >
              <option value="10">10 kayıt</option>
              <option value="20">20 kayıt</option>
              <option value="50">50 kayıt</option>
            </select>
          </div>
        </div>

        {suzgecEtkin && (
          <div className="suzgec-alt">
            <button
              type="button"
              className="dugme ikincil kucuk"
              onClick={suzgecleriTemizle}
            >
              Süzgeçleri temizle
            </button>
          </div>
        )}
      </section>

      {islemHatasi && (
        <div className="hata-mesaji" role="alert">
          {islemHatasi}
        </div>
      )}

      {yukleniyor ? (
        <article className="kart" role="status" aria-live="polite">
          <p>İşlemler yükleniyor...</p>
        </article>
      ) : listeHatasi ? (
        <article className="kart hata-kutu" role="alert">
          <h2>İşlemler yüklenemedi</h2>
          <p>{listeHatasi}</p>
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
      ) : !veri || veri.ogeler.length === 0 ? (
        <article className="kart bos-durum">
          <h2>{suzgecEtkin ? 'Seçilen süzgeçlere uyan işlem yok' : 'Henüz işlem kaydı yok'}</h2>
          <p>
            {suzgecEtkin
              ? 'Tarih aralığını veya hesap/kategori seçimlerini değiştirip tekrar deneyebilirsiniz.'
              : 'Hesabınıza ilk gelir veya gider kaydını ekleyerek takibe başlayın.'}
          </p>
          <div className="kart-alt-eylem">
            {suzgecEtkin ? (
              <button
                type="button"
                className="dugme ikincil"
                onClick={suzgecleriTemizle}
              >
                Süzgeçleri temizle
              </button>
            ) : (
              <Link to={yeniIslemBaglantisi} className="dugme birincil">
                İlk işlemi ekle
              </Link>
            )}
          </div>
        </article>
      ) : (
        <article className="kart tablo-karti">
          <div className="tablo-sarici">
            <table className="islem-tablosu">
              <thead>
                <tr>
                  <th>Tarih</th>
                  <th>Hesap</th>
                  <th>Kategori</th>
                  <th>Tür</th>
                  <th>Açıklama</th>
                  <th className="sag-hizali">Tutar</th>
                  <th className="sag-hizali">İşlemler</th>
                </tr>
              </thead>
              <tbody>
                {veri.ogeler.map((islem) => {
                  const onayBekliyor = silmeOnayiId === islem.id
                  const siliniyor = siliniyorId === islem.id
                  const eslesmeAcik = eslesmeDuzenlenenId === islem.id
                  const eslesmeIsleniyor = eslesmeIsleniyorId === islem.id
                  const uyumluKurallar = referanslar.tekrarlayanlar.filter(
                    (kural) => kural.tur === islem.tur,
                  )

                  return (
                    <tr
                      key={islem.id}
                      className={islem.eslendi ? 'satir-eslendi' : undefined}
                    >
                      <td>{isoTarihBicimle(islem.tarih)}</td>
                      <td>{islem.hesapAd}</td>
                      <td>{islem.kategoriAd}</td>
                      <td>
                        <span className={`tur-rozeti tur-${islem.tur}`}>
                          {islem.tur === 'gelir' ? 'Gelir' : 'Gider'}
                        </span>
                        {islem.eslendi && (
                          <span className="tur-rozeti tur-eslendi">Eşlendi</span>
                        )}
                      </td>
                      <td>
                        {islem.aciklama || '—'}
                        {islem.iceAktarmaId !== null && (
                          <span className="dokum-etiketi">Döküm</span>
                        )}
                        {islem.tekrarlayanIslemId !== null && (
                          <span className="tekrarlayan-etiketi">Tekrarlayan</span>
                        )}
                        {islem.eslendi && (
                          <div className="hesap-disi-not">
                            Hesaplamaya dahil değil
                            {islem.eslesenTekrarlayanAd
                              ? ` · Eşleştiği kural: ${islem.eslesenTekrarlayanAd}`
                              : ''}
                          </div>
                        )}
                        {eslesmeAcik && (
                          <div className="eslesme-secici">
                            <select
                              aria-label="Eşleştirilecek tekrarlayan kural"
                              value={seciliKuralId}
                              onChange={(olay) => setSeciliKuralId(olay.target.value)}
                              disabled={eslesmeIsleniyor}
                            >
                              <option value="">Kural seçmeden eşlendi işaretle</option>
                              {uyumluKurallar.map((kural) => (
                                <option key={kural.id} value={kural.id}>
                                  {kural.aciklama || kural.kategoriAd} —{' '}
                                  {kurustanTlBicimle(kural.tutarKurus)} ({kural.hesapAd})
                                </option>
                              ))}
                            </select>
                            <div className="tablo-eylemler">
                              <button
                                type="button"
                                className="dugme birincil kucuk"
                                onClick={() =>
                                  eslesmeKaydet(
                                    islem.id,
                                    true,
                                    seciliKuralId ? Number(seciliKuralId) : null,
                                  )
                                }
                                disabled={eslesmeIsleniyor}
                              >
                                {eslesmeIsleniyor ? 'Kaydediliyor...' : 'Kaydet'}
                              </button>
                              <button
                                type="button"
                                className="dugme ikincil kucuk"
                                onClick={() => {
                                  setEslesmeDuzenlenenId(null)
                                  setSeciliKuralId('')
                                }}
                                disabled={eslesmeIsleniyor}
                              >
                                Vazgeç
                              </button>
                            </div>
                          </div>
                        )}
                      </td>
                      <td className={`sag-hizali tutar-${islem.tur}`}>
                        {islem.tur === 'gelir' ? '+' : '-'}
                        {kurustanTlBicimle(islem.tutarKurus)}
                      </td>
                      <td className="sag-hizali">
                        <div className="tablo-eylemler">
                          {islem.eslendi ? (
                            <button
                              type="button"
                              className="dugme ikincil kucuk"
                              onClick={() => eslesmeKaydet(islem.id, false, null)}
                              disabled={eslesmeIsleniyor || siliniyor}
                            >
                              {eslesmeIsleniyor ? 'Kaldırılıyor...' : 'Eşleşmeyi kaldır'}
                            </button>
                          ) : (
                            islem.tekrarlayanIslemId === null && (
                              <button
                                type="button"
                                className="dugme ikincil kucuk"
                                onClick={() => {
                                  setEslesmeDuzenlenenId(islem.id)
                                  setSeciliKuralId(
                                    uyumluKurallar[0] ? String(uyumluKurallar[0].id) : '',
                                  )
                                }}
                                disabled={eslesmeIsleniyor || siliniyor}
                              >
                                Eşleştir
                              </button>
                            )
                          )}
                          <Link
                            to={`/islemler/${islem.id}`}
                            className="dugme ikincil kucuk"
                          >
                            Düzenle
                          </Link>

                          {onayBekliyor ? (
                            <>
                              <button
                                type="button"
                                className="dugme tehlike kucuk"
                                onClick={() => silmeyiOnayla(islem.id)}
                                disabled={siliniyor}
                              >
                                {siliniyor ? 'Siliniyor...' : 'Onayla'}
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
                              onClick={() => setSilmeOnayiId(islem.id)}
                              disabled={siliniyor}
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

          <div className="sayfalama-cubugu">
            <span className="sayfalama-bilgi">
              Sayfa {veri.sayfa} / {Math.max(veri.toplamSayfa, 1)} (Toplam {veri.toplam}{' '}
              kayıt)
            </span>

            <div className="sayfalama-dugmeler">
              <button
                type="button"
                className="dugme ikincil kucuk"
                disabled={veri.sayfa <= 1}
                onClick={() => sayfayaGit(veri.sayfa - 1)}
              >
                Önceki
              </button>
              <button
                type="button"
                className="dugme ikincil kucuk"
                disabled={veri.sayfa >= veri.toplamSayfa}
                onClick={() => sayfayaGit(veri.sayfa + 1)}
              >
                Sonraki
              </button>
            </div>
          </div>
        </article>
      )}
    </section>
  )
}
