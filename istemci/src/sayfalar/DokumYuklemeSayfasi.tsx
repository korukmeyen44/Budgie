import { useEffect, useMemo, useRef, useState, type FormEvent } from 'react'
import { Link, useParams } from 'react-router'
import { hesapGetir } from '../api/hesaplar'
import { dokumAktar, dokumleriGetir, dokumOnizle } from '../api/iceAktarma'
import { ApiHatasi } from '../api/istemci'
import { kategorileriGetir } from '../api/kategoriler'
import { useOturum } from '../kancalar/useOturum'
import type { Hesap } from '../tipler/hesap'
import type {
  DokumAktarmaYaniti,
  DokumOnizlemeYaniti,
  EslesmeNedeni,
  IceAktarmaOzeti,
} from '../tipler/iceAktarma'
import type { Kategori } from '../tipler/kategori'
import { kurustanTlBicimle } from '../yardimcilar/para'
import { isoTarihBicimle } from '../yardimcilar/tarih'

function eslesmeNedeniEtiketi(neden: EslesmeNedeni): string {
  if (neden === 'tutar_ve_aciklama') {
    return 'Tutar + açıklama eşleşti'
  }
  if (neden === 'tutar') {
    return 'Tutar eşleşti'
  }
  return 'Açıklama eşleşti'
}

interface SayfaVerisi {
  anahtar: string
  hesap: Hesap | null
  kategoriler: Kategori[]
  gecmis: IceAktarmaOzeti[]
  hata: string | null
}

function tarihSaatBicimle(isoMetin: string): string {
  const tarih = new Date(isoMetin.endsWith('Z') ? isoMetin : `${isoMetin}Z`)
  if (Number.isNaN(tarih.getTime())) {
    return isoMetin
  }
  return tarih.toLocaleString('tr-TR', {
    dateStyle: 'medium',
    timeStyle: 'short',
  })
}

export function DokumYuklemeSayfasi() {
  const { hesapId } = useParams<{ hesapId: string }>()
  const { belirtec } = useOturum()

  const gecersizKimlik = !hesapId || !/^\d+$/.test(hesapId)
  const gecerliHesapId = !gecersizKimlik ? Number(hesapId) : null

  const [yenileSayaci, setYenileSayaci] = useState(0)
  const yuklemeAnahtari = useMemo(() => {
    if (!belirtec || gecersizKimlik || gecerliHesapId === null) {
      return ''
    }
    return `${belirtec}:${gecerliHesapId}:${yenileSayaci}`
  }, [belirtec, gecersizKimlik, gecerliHesapId, yenileSayaci])

  const [sayfaVerisi, setSayfaVerisi] = useState<SayfaVerisi>({
    anahtar: '',
    hesap: null,
    kategoriler: [],
    gecmis: [],
    hata: null,
  })

  const dosyaGirdisiRef = useRef<HTMLInputElement | null>(null)
  const [seciliDosya, setSeciliDosya] = useState<File | null>(null)
  const [gelirKategoriId, setGelirKategoriId] = useState('')
  const [giderKategoriId, setGiderKategoriId] = useState('')
  const [otomatikEsle, setOtomatikEsle] = useState(true)

  const [islemDurumu, setIslemDurumu] = useState<'bosta' | 'onizleniyor' | 'aktariliyor'>(
    'bosta',
  )
  const [formHatasi, setFormHatasi] = useState<string | null>(null)
  const [onizleme, setOnizleme] = useState<DokumOnizlemeYaniti | null>(null)
  const [seciliEslesmeler, setSeciliEslesmeler] = useState<Record<number, number>>({})
  const [aktarmaSonucu, setAktarmaSonucu] = useState<DokumAktarmaYaniti | null>(null)

  useEffect(() => {
    if (!belirtec || gecersizKimlik || gecerliHesapId === null) {
      return
    }

    let iptal = false
    Promise.all([
      hesapGetir(belirtec, gecerliHesapId),
      kategorileriGetir(belirtec),
    ])
      .then(async ([hesap, kategoriListesi]) => {
        if (iptal) {
          return
        }

        const gecmisListesi =
          hesap.tur === 'banka'
            ? await dokumleriGetir(belirtec, gecerliHesapId)
            : []
        if (iptal) {
          return
        }

        const ilkGelir = kategoriListesi.find((k) => k.tur === 'gelir')
        const ilkGider = kategoriListesi.find((k) => k.tur === 'gider')
        setGelirKategoriId((onceki) => onceki || (ilkGelir ? String(ilkGelir.id) : ''))
        setGiderKategoriId((onceki) => onceki || (ilkGider ? String(ilkGider.id) : ''))

        setSayfaVerisi({
          anahtar: yuklemeAnahtari,
          hesap,
          kategoriler: kategoriListesi,
          gecmis: gecmisListesi,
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
            : 'Banka profili bilgileri yüklenirken beklenmeyen bir hata oluştu.'
        setSayfaVerisi({
          anahtar: yuklemeAnahtari,
          hesap: null,
          kategoriler: [],
          gecmis: [],
          hata: mesaj,
        })
      })

    return () => {
      iptal = true
    }
  }, [belirtec, gecersizKimlik, gecerliHesapId, yuklemeAnahtari])

  const yukleniyor =
    !gecersizKimlik && Boolean(belirtec) && sayfaVerisi.anahtar !== yuklemeAnahtari

  const gelirKategorileri = useMemo(
    () => sayfaVerisi.kategoriler.filter((k) => k.tur === 'gelir'),
    [sayfaVerisi.kategoriler],
  )
  const giderKategorileri = useMemo(
    () => sayfaVerisi.kategoriler.filter((k) => k.tur === 'gider'),
    [sayfaVerisi.kategoriler],
  )

  function formVerisiOlustur(): FormData | null {
    if (!seciliDosya) {
      setFormHatasi('Lütfen bankanızdan aldığınız .xlsx veya .csv döküm dosyasını seçin.')
      return null
    }

    const veri = new FormData()
    veri.append('dosya', seciliDosya)
    if (gelirKategoriId) {
      veri.append('gelirKategoriId', gelirKategoriId)
    }
    if (giderKategoriId) {
      veri.append('giderKategoriId', giderKategoriId)
    }
    veri.append('otomatikEsle', otomatikEsle ? 'true' : 'false')
    return veri
  }

  async function onizlemeAl() {
    if (!belirtec || gecerliHesapId === null) {
      return
    }
    setFormHatasi(null)
    setAktarmaSonucu(null)

    const veri = formVerisiOlustur()
    if (!veri) {
      return
    }

    setIslemDurumu('onizleniyor')
    try {
      const sonuc = await dokumOnizle(belirtec, gecerliHesapId, veri)
      setOnizleme(sonuc)
      setSeciliEslesmeler({})
    } catch (yakalanan) {
      setOnizleme(null)
      setSeciliEslesmeler({})
      if (yakalanan instanceof ApiHatasi) {
        setFormHatasi(yakalanan.ayrinti)
      } else {
        setFormHatasi('Döküm önizlenirken beklenmeyen bir hata oluştu.')
      }
    } finally {
      setIslemDurumu('bosta')
    }
  }

  function onerilenleriEslestir() {
    if (!onizleme) {
      return
    }
    const yeniSecim: Record<number, number> = {}
    for (const satir of onizleme.satirlar) {
      if (!satir.mukerrer && satir.tekrarlayanAdaylari.length > 0) {
        yeniSecim[satir.satirNo] = satir.tekrarlayanAdaylari[0].tekrarlayanId
      }
    }
    setSeciliEslesmeler(yeniSecim)
  }

  function satirEslesmeDegistir(satirNo: number, tekrarlayanId: number | null) {
    setSeciliEslesmeler((onceki) => {
      const kopya = { ...onceki }
      if (tekrarlayanId === null) {
        delete kopya[satirNo]
      } else {
        kopya[satirNo] = tekrarlayanId
      }
      return kopya
    })
  }

  async function dokumuAktar(olay: FormEvent<HTMLFormElement>) {
    olay.preventDefault()
    if (!belirtec || gecerliHesapId === null) {
      return
    }
    setFormHatasi(null)

    const veri = formVerisiOlustur()
    if (!veri) {
      return
    }

    // Kullanıcı önizleme yapmadan doğrudan aktarırsa önce tekrarlayan çakışması denetlenir;
    // uyarı varsa veritabanına yazmadan seçim ekranı açılır.
    if (!onizleme) {
      setIslemDurumu('onizleniyor')
      try {
        const kontrol = await dokumOnizle(belirtec, gecerliHesapId, veri)
        if (kontrol.tekrarlayanUyariSayisi > 0) {
          setOnizleme(kontrol)
          setSeciliEslesmeler({})
          return
        }
      } catch (yakalanan) {
        if (yakalanan instanceof ApiHatasi) {
          setFormHatasi(yakalanan.ayrinti)
        } else {
          setFormHatasi('Döküm kontrol edilirken beklenmeyen bir hata oluştu.')
        }
        return
      } finally {
        setIslemDurumu('bosta')
      }
    }

    if (onizleme && onizleme.tekrarlayanUyariSayisi > 0) {
      veri.append('uyarilariOnayla', 'true')
      veri.append('eslesmeler', JSON.stringify(seciliEslesmeler))
    }

    setIslemDurumu('aktariliyor')
    try {
      const sonuc = await dokumAktar(belirtec, gecerliHesapId, veri)
      setAktarmaSonucu(sonuc)
      setOnizleme(null)
      setSeciliEslesmeler({})
      setSeciliDosya(null)
      if (dosyaGirdisiRef.current) {
        dosyaGirdisiRef.current.value = ''
      }
      setYenileSayaci((s) => s + 1)
    } catch (yakalanan) {
      if (yakalanan instanceof ApiHatasi) {
        setFormHatasi(yakalanan.ayrinti)
      } else {
        setFormHatasi('Döküm aktarılırken beklenmeyen bir hata oluştu.')
      }
    } finally {
      setIslemDurumu('bosta')
    }
  }

  const canliOnizlemeOzeti = useMemo(() => {
    if (!onizleme) {
      return null
    }
    let normalSayisi = 0
    let eslenenSayisi = 0
    let gelirKurus = 0
    let giderKurus = 0
    for (const satir of onizleme.satirlar) {
      if (satir.mukerrer) {
        continue
      }
      if (seciliEslesmeler[satir.satirNo] !== undefined) {
        eslenenSayisi += 1
        continue
      }
      normalSayisi += 1
      if (satir.tur === 'gelir') {
        gelirKurus += satir.tutarKurus
      } else {
        giderKurus += satir.tutarKurus
      }
    }
    return { normalSayisi, eslenenSayisi, gelirKurus, giderKurus }
  }, [onizleme, seciliEslesmeler])

  if (gecersizKimlik) {
    return (
      <section className="dokum-alani">
        <article className="kart hata-kutu" role="alert">
          <h1>Geçersiz hesap kimliği</h1>
          <p>Döküm yüklemek istediğiniz hesap numarası geçerli değil.</p>
          <div className="form-dugmeler">
            <Link to="/hesaplar" className="dugme ikincil">
              Hesaplara dön
            </Link>
          </div>
        </article>
      </section>
    )
  }

  return (
    <section className="dokum-alani" aria-labelledby="dokum-basligi">
      <header className="sayfa-basligi sayfa-basligi-satir">
        <div>
          <p className="kucuk-etiket">Banka Hesap Dökümü Aktarımı</p>
          <h1 id="dokum-basligi">
            {sayfaVerisi.hesap
              ? `${sayfaVerisi.hesap.ad} — Döküm yükle`
              : 'Hesap dökümü yükle'}
          </h1>
          <p className="aciklama">
            VakıfBank veya genel banka hesap dökümlerinizi (.xlsx / .csv) seçili banka
            profilinize aktarın.
          </p>
        </div>

        <Link to="/hesaplar" className="dugme ikincil">
          Hesaplara dön
        </Link>
      </header>

      {yukleniyor ? (
        <article className="kart" role="status" aria-live="polite">
          <p>Banka profili bilgileri yükleniyor...</p>
        </article>
      ) : sayfaVerisi.hata ? (
        <article className="kart hata-kutu" role="alert">
          <h2>Banka profili yüklenemedi</h2>
          <p>{sayfaVerisi.hata}</p>
          <div className="form-dugmeler">
            <button
              type="button"
              className="dugme ikincil"
              onClick={() => setYenileSayaci((s) => s + 1)}
            >
              Tekrar dene
            </button>
            <Link to="/hesaplar" className="dugme ikincil">
              Hesaplara dön
            </Link>
          </div>
        </article>
      ) : !sayfaVerisi.hesap ? null : sayfaVerisi.hesap.tur !== 'banka' ? (
        <article className="kart hata-kutu" role="alert">
          <h2>Yalnızca banka hesap profillerine yüklenebilir</h2>
          <p>
            <strong>{sayfaVerisi.hesap.ad}</strong> hesabı{' '}
            <code>{sayfaVerisi.hesap.tur}</code> türündedir. Hesap dökümü yüklemek için
            banka türünde bir profil seçin veya oluşturun.
          </p>
          <div className="form-dugmeler">
            <Link to="/hesaplar" className="dugme birincil">
              Banka profili seç
            </Link>
          </div>
        </article>
      ) : (
        <>
          <div className="metrik-seridi">
            <article className="kart metrik-karti">
              <span className="metrik-etiket">Hedef banka profili</span>
              <strong className="metrik-deger">{sayfaVerisi.hesap.ad}</strong>
            </article>
            <article className="kart metrik-karti">
              <span className="metrik-etiket">Güncel bakiye</span>
              <strong className="metrik-deger">
                {kurustanTlBicimle(sayfaVerisi.hesap.guncelKurus)}
              </strong>
            </article>
            <article className="kart metrik-karti">
              <span className="metrik-etiket">Önceki aktarımlar</span>
              <strong className="metrik-deger">{sayfaVerisi.gecmis.length}</strong>
            </article>
          </div>

          {aktarmaSonucu && (
            <article className="kart basari-kutu" role="status" aria-live="polite">
              <h2>Döküm başarıyla aktarıldı</h2>
              <p>
                <strong>{aktarmaSonucu.dosyaAdi}</strong> (
                {aktarmaSonucu.sablon === 'vakifbank' ? 'VakıfBank' : 'Genel'}{' '}
                {aktarmaSonucu.bicim.toUpperCase()}) dosyasından{' '}
                <strong>{aktarmaSonucu.eklenenSayisi}</strong> yeni işlem eklendi
                {aktarmaSonucu.eslenenSayisi > 0
                  ? ` (${aktarmaSonucu.eslenenSayisi} tanesi tekrarlayanla eşlendi ve hesaplamaya katılmadı)`
                  : ''}
                {aktarmaSonucu.atlananMukerrerSayisi > 0
                  ? `, ${aktarmaSonucu.atlananMukerrerSayisi} mükerrer satır atlandı`
                  : ''}
                .
              </p>
              <dl className="bilgi-listesi">
                <div>
                  <dt>Aktarılan gelir</dt>
                  <dd>+{kurustanTlBicimle(aktarmaSonucu.toplamGelirKurus)}</dd>
                </div>
                <div>
                  <dt>Aktarılan gider</dt>
                  <dd>-{kurustanTlBicimle(aktarmaSonucu.toplamGiderKurus)}</dd>
                </div>
                <div>
                  <dt>Güncel hesap bakiyesi</dt>
                  <dd>{kurustanTlBicimle(aktarmaSonucu.guncelHesapKurus)}</dd>
                </div>
              </dl>
              <div className="kart-alt-eylem">
                <Link
                  to={`/islemler?hesapId=${aktarmaSonucu.hesapId}`}
                  className="dugme birincil"
                >
                  Bu hesabın işlemlerini gör
                </Link>
              </div>
            </article>
          )}

          <article className="kart">
            <h2>Hesap dökümü seç</h2>
            <p className="aciklama">
              İlk adımda dosyayı önizleyebilir, ardından onaylayarak seçili hesaba
              aktarabilirsiniz.
            </p>

            <form className="form" onSubmit={dokumuAktar} noValidate>
              <div className="alan">
                <label htmlFor="dokum-dosya">Hesap dökümü dosyası (.xlsx veya .csv)</label>
                <input
                  ref={dosyaGirdisiRef}
                  id="dokum-dosya"
                  name="dosya"
                  type="file"
                  accept=".xlsx,.csv,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                  onChange={(olay) => {
                    const dosya = olay.target.files?.[0] ?? null
                    setSeciliDosya(dosya)
                    setOnizleme(null)
                    setSeciliEslesmeler({})
                    setAktarmaSonucu(null)
                    setFormHatasi(null)
                  }}
                  disabled={islemDurumu !== 'bosta'}
                />
                <span className="alan-ipucu">
                  En fazla 5 MB; VakıfBank hesap hareketleri Excel/CSV ve genel CSV
                  biçimleri desteklenir.
                </span>
              </div>

              <div className="dokum-secenek-izgara">
                <div className="alan">
                  <label htmlFor="varsayilan-gelir-kat">
                    Varsayılan gelir kategorisi
                  </label>
                  <select
                    id="varsayilan-gelir-kat"
                    value={gelirKategoriId}
                    onChange={(olay) => {
                      setGelirKategoriId(olay.target.value)
                      setOnizleme(null)
                    }}
                    disabled={islemDurumu !== 'bosta'}
                  >
                    <option value="">Seçiniz...</option>
                    {gelirKategorileri.map((kat) => (
                      <option key={kat.id} value={kat.id}>
                        {kat.ad} ({kat.varsayilan ? 'Varsayılan' : 'Özel'})
                      </option>
                    ))}
                  </select>
                </div>

                <div className="alan">
                  <label htmlFor="varsayilan-gider-kat">
                    Varsayılan gider kategorisi
                  </label>
                  <select
                    id="varsayilan-gider-kat"
                    value={giderKategoriId}
                    onChange={(olay) => {
                      setGiderKategoriId(olay.target.value)
                      setOnizleme(null)
                    }}
                    disabled={islemDurumu !== 'bosta'}
                  >
                    <option value="">Seçiniz...</option>
                    {giderKategorileri.map((kat) => (
                      <option key={kat.id} value={kat.id}>
                        {kat.ad} ({kat.varsayilan ? 'Varsayılan' : 'Özel'})
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <label className="onay-satiri">
                <input
                  type="checkbox"
                  checked={otomatikEsle}
                  onChange={(olay) => {
                    setOtomatikEsle(olay.target.checked)
                    setOnizleme(null)
                  }}
                  disabled={islemDurumu !== 'bosta'}
                />
                <span>
                  İşlem açıklamasına göre otomatik kategori öner (eşleşmeyenler seçili
                  varsayılana atanır)
                </span>
              </label>

              {formHatasi && (
                <div className="hata-mesaji" role="alert">
                  {formHatasi}
                </div>
              )}

              <div className="form-dugmeler">
                <button
                  type="button"
                  className="dugme ikincil"
                  onClick={onizlemeAl}
                  disabled={islemDurumu !== 'bosta' || !seciliDosya}
                >
                  {islemDurumu === 'onizleniyor' ? 'Önizleniyor...' : 'Önizle'}
                </button>
                <button
                  type="submit"
                  className="dugme birincil"
                  disabled={islemDurumu !== 'bosta' || !seciliDosya}
                >
                  {islemDurumu === 'aktariliyor'
                    ? 'Aktarılıyor...'
                    : onizleme && onizleme.tekrarlayanUyariSayisi > 0
                      ? 'Seçimleri onayla ve aktar'
                      : 'İşlemleri aktar'}
                </button>
              </div>
            </form>
          </article>

          {onizleme && canliOnizlemeOzeti && (
            <article className="kart tablo-karti" aria-live="polite">
              <div className="onizleme-baslik">
                <div>
                  <h2>
                    Önizleme: {onizleme.dosyaAdi} (
                    {onizleme.sablon === 'vakifbank' ? 'VakıfBank' : 'Genel'})
                  </h2>
                  <p className="aciklama">
                    Toplam {onizleme.toplamSatir} satır: {canliOnizlemeOzeti.normalSayisi} normal,{' '}
                    {canliOnizlemeOzeti.eslenenSayisi} eşlenen (hesaplamaya dahil değil),{' '}
                    {onizleme.atlananMukerrerSayisi} mükerrer atlanacak · Gelir +
                    {kurustanTlBicimle(canliOnizlemeOzeti.gelirKurus)} / Gider -
                    {kurustanTlBicimle(canliOnizlemeOzeti.giderKurus)}
                  </p>
                </div>
              </div>

              {onizleme.tekrarlayanUyariSayisi > 0 && (
                <div className="uyari-kutu" role="alert">
                  <div>
                    <strong>
                      {onizleme.tekrarlayanUyariSayisi} satır tekrarlayan işlemlerinizle
                      çakışıyor olabilir.
                    </strong>
                    <p>
                      Aynı tutara (açıklaması boş olsa bile) veya benzer açıklamaya sahip
                      döküm satırlarını seçip <em>Eşlendi</em> olarak kaydedebilirsiniz.
                      Eşlenen işlemler listenizde görünür fakat bakiye, rapor ve özet
                      hesaplamalarına dahil edilmez. Kararınızı sonradan İşlemler
                      sayfasından değiştirebilirsiniz.
                    </p>
                  </div>
                  <div className="form-dugmeler">
                    <button
                      type="button"
                      className="dugme ikincil kucuk"
                      onClick={onerilenleriEslestir}
                      disabled={islemDurumu !== 'bosta'}
                    >
                      Önerilenleri eşleştir
                    </button>
                    <button
                      type="button"
                      className="dugme ikincil kucuk"
                      onClick={() => setSeciliEslesmeler({})}
                      disabled={islemDurumu !== 'bosta'}
                    >
                      Seçimleri temizle
                    </button>
                  </div>
                </div>
              )}

              <div className="tablo-sarici">
                <table className="islem-tablosu">
                  <thead>
                    <tr>
                      <th>Satır</th>
                      <th>Tarih</th>
                      <th>Kategori</th>
                      <th>Durum</th>
                      <th>Açıklama / Eşleştirme</th>
                      <th className="sag-hizali">Tutar</th>
                    </tr>
                  </thead>
                  <tbody>
                    {onizleme.satirlar.map((satir) => {
                      const adayVar = !satir.mukerrer && satir.tekrarlayanAdaylari.length > 0
                      const seciliKuralId = seciliEslesmeler[satir.satirNo]
                      const eslendiSecili = seciliKuralId !== undefined
                      const satirSinifi = satir.mukerrer
                        ? 'satir-mukerrer'
                        : eslendiSecili
                          ? 'satir-eslendi'
                          : adayVar
                            ? 'satir-uyari'
                            : undefined

                      return (
                        <tr
                          key={`${satir.satirNo}-${satir.tarih}-${satir.tutarKurus}`}
                          className={satirSinifi}
                        >
                          <td>#{satir.satirNo}</td>
                          <td>{isoTarihBicimle(satir.tarih)}</td>
                          <td>{satir.kategoriAd}</td>
                          <td>
                            <span
                              className={
                                satir.mukerrer
                                  ? 'tur-rozeti tur-mukerrer'
                                  : eslendiSecili
                                    ? 'tur-rozeti tur-eslendi'
                                    : adayVar
                                      ? 'tur-rozeti tur-uyari'
                                      : `tur-rozeti tur-${satir.tur}`
                              }
                            >
                              {satir.mukerrer
                                ? 'Mükerrer (atlanacak)'
                                : eslendiSecili
                                  ? 'Eşlendi'
                                  : adayVar
                                    ? 'Çakışma adayı'
                                    : 'Yeni'}
                            </span>
                          </td>
                          <td>
                            <div>{satir.aciklama || '—'}</div>
                            {adayVar && (
                              <div className="eslesme-secici">
                                <label className="onay-satiri kucuk-onay">
                                  <input
                                    type="checkbox"
                                    checked={eslendiSecili}
                                    onChange={(olay) =>
                                      satirEslesmeDegistir(
                                        satir.satirNo,
                                        olay.target.checked
                                          ? satir.tekrarlayanAdaylari[0].tekrarlayanId
                                          : null,
                                      )
                                    }
                                    disabled={islemDurumu !== 'bosta'}
                                  />
                                  <span>
                                    Tekrarlayan ile eşleştir (
                                    {eslesmeNedeniEtiketi(
                                      satir.tekrarlayanAdaylari[0].eslesmeNedeni,
                                    )}
                                    )
                                  </span>
                                </label>
                                {eslendiSecili && (
                                  <select
                                    aria-label={`Satır ${satir.satirNo} tekrarlayan eşleştirmesi`}
                                    value={String(seciliKuralId)}
                                    onChange={(olay) =>
                                      satirEslesmeDegistir(
                                        satir.satirNo,
                                        Number(olay.target.value),
                                      )
                                    }
                                    disabled={islemDurumu !== 'bosta'}
                                  >
                                    {satir.tekrarlayanAdaylari.map((aday) => (
                                      <option
                                        key={aday.tekrarlayanId}
                                        value={aday.tekrarlayanId}
                                      >
                                        {aday.aciklama || aday.kategoriAd} —{' '}
                                        {kurustanTlBicimle(aday.tutarKurus)} ({aday.hesapAd},{' '}
                                        {eslesmeNedeniEtiketi(aday.eslesmeNedeni)})
                                      </option>
                                    ))}
                                  </select>
                                )}
                              </div>
                            )}
                          </td>
                          <td className={`sag-hizali tutar-${satir.tur}`}>
                            {satir.tur === 'gelir' ? '+' : '-'}
                            {kurustanTlBicimle(satir.tutarKurus)}
                            {eslendiSecili && (
                              <div className="hesap-disi-not">Hesaplamaya dahil değil</div>
                            )}
                          </td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
            </article>
          )}

          <article className="kart">
            <h2>Aktarım geçmişi</h2>
            {sayfaVerisi.gecmis.length === 0 ? (
              <p className="aciklama">
                Bu banka profiline henüz hesap dökümü yüklenmedi.
              </p>
            ) : (
              <div className="tablo-sarici gecmis-tablo-sarici">
                <table className="islem-tablosu">
                  <thead>
                    <tr>
                      <th>Tarih</th>
                      <th>Dosya</th>
                      <th>Biçim</th>
                      <th className="sag-hizali">Eklenen işlem</th>
                    </tr>
                  </thead>
                  <tbody>
                    {sayfaVerisi.gecmis.map((kayit) => (
                      <tr key={kayit.id}>
                        <td>{tarihSaatBicimle(kayit.olusturulmaZamani)}</td>
                        <td>{kayit.dosyaAdi}</td>
                        <td>{kayit.bicim.toUpperCase()}</td>
                        <td className="sag-hizali">{kayit.islemSayisi}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </article>
        </>
      )}
    </section>
  )
}
