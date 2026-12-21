import { useEffect, useRef, useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router'
import { API_TABANI, ApiHatasi } from '../api/istemci'
import { hesabimiSil } from '../api/kimlik'
import {
  mcpAnahtarlariniListele,
  mcpAnahtariOlustur,
  mcpAnahtariSil,
} from '../api/mcp'
import { useOturum } from '../kancalar/useOturum'
import type { McpAnahtari, YeniMcpAnahtariCiktisi } from '../tipler/mcp'

const MAKS_MCP_ANAHTARI = 10

const GECERLILIK_SECENEKLERI = [
  { deger: '', etiket: 'Süresiz' },
  { deger: '30', etiket: '30 gün' },
  { deger: '90', etiket: '90 gün' },
  { deger: '365', etiket: '365 gün' },
] as const

const ZAMAN_BICIMLEYICI = new Intl.DateTimeFormat('tr-TR', {
  day: '2-digit',
  month: '2-digit',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
})

interface McpAnahtarDurumu {
  yuklenenAnahtar: string | null
  liste: McpAnahtari[]
  hata: string | null
}

function zamanBicimle(iso: string): string {
  const saatDilimli = /(?:Z|[+-]\d{2}:\d{2})$/i.test(iso) ? iso : `${iso}Z`
  const tarih = new Date(saatDilimli)
  if (Number.isNaN(tarih.getTime())) {
    return iso
  }
  return ZAMAN_BICIMLEYICI.format(tarih)
}

function mcpSunucuAdresiOlustur(): string {
  if (/^https?:\/\//i.test(API_TABANI)) {
    return `${API_TABANI}/mcp`
  }
  const yol = API_TABANI.startsWith('/') ? API_TABANI : `/${API_TABANI}`
  return `${window.location.origin}${yol}/mcp`
}

function antigravityYapilandirmasiOlustur(hamAnahtar: string): string {
  return JSON.stringify(
    {
      mcpServers: {
        budgie: {
          serverUrl: mcpSunucuAdresiOlustur(),
          headers: {
            Authorization: `Bearer ${hamAnahtar}`,
          },
        },
      },
    },
    null,
    2,
  )
}

export function ProfilSayfasi() {
  const { kullanici, belirtec, cikisYap } = useOturum()
  const yonlendir = useNavigate()

  const [onayAcik, setOnayAcik] = useState(false)
  const [onayMetni, setOnayMetni] = useState('')
  const [siliniyor, setSiliniyor] = useState(false)
  const [hata, setHata] = useState<string | null>(null)

  const [yenilemeSayaci, setYenilemeSayaci] = useState(0)
  const yuklemeAnahtari = `${belirtec ?? ''}:${yenilemeSayaci}`
  const [anahtarDurumu, setAnahtarDurumu] = useState<McpAnahtarDurumu>({
    yuklenenAnahtar: null,
    liste: [],
    hata: null,
  })

  const [anahtarAdi, setAnahtarAdi] = useState('')
  const [gecerlilikGunu, setGecerlilikGunu] = useState('')
  const [olusturuluyor, setOlusturuluyor] = useState(false)
  const [formHatasi, setFormHatasi] = useState<string | null>(null)

  const [yeniAnahtar, setYeniAnahtar] = useState<YeniMcpAnahtariCiktisi | null>(null)
  const [kopyalanan, setKopyalanan] = useState<'anahtar' | 'yapilandirma' | null>(null)
  const [kopyaHatasi, setKopyaHatasi] = useState<string | null>(null)

  const [onaylananAnahtarId, setOnaylananAnahtarId] = useState<number | null>(null)
  const [iptalEdilenId, setIptalEdilenId] = useState<number | null>(null)
  const [iptalHatasi, setIptalHatasi] = useState<string | null>(null)

  const kopyaZamanlayiciRef = useRef<number | null>(null)

  useEffect(() => {
    return () => {
      if (kopyaZamanlayiciRef.current !== null) {
        window.clearTimeout(kopyaZamanlayiciRef.current)
      }
    }
  }, [])

  useEffect(() => {
    if (!belirtec) {
      return
    }

    let iptal = false
    mcpAnahtarlariniListele(belirtec)
      .then((liste) => {
        if (iptal) {
          return
        }
        setAnahtarDurumu({
          yuklenenAnahtar: yuklemeAnahtari,
          liste,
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
            : 'MCP erişim anahtarları yüklenirken beklenmeyen bir hata oluştu.'
        setAnahtarDurumu({
          yuklenenAnahtar: yuklemeAnahtari,
          liste: [],
          hata: mesaj,
        })
      })

    return () => {
      iptal = true
    }
  }, [belirtec, yuklemeAnahtari])

  if (!kullanici) {
    return null
  }

  const onayEslesiyor = onayMetni.trim() === kullanici.kullaniciAdi
  const anahtarlarYukleniyor =
    Boolean(belirtec) && anahtarDurumu.yuklenenAnahtar !== yuklemeAnahtari
  const listeHatasi = anahtarlarYukleniyor ? null : anahtarDurumu.hata
  const anahtarlar = anahtarlarYukleniyor ? [] : anahtarDurumu.liste
  const limitDoldu = anahtarlar.length >= MAKS_MCP_ANAHTARI
  const yapilandirmaMetni = yeniAnahtar
    ? antigravityYapilandirmasiOlustur(yeniAnahtar.anahtar)
    : ''

  function kopyaDurumunuSifirla() {
    if (kopyaZamanlayiciRef.current !== null) {
      window.clearTimeout(kopyaZamanlayiciRef.current)
      kopyaZamanlayiciRef.current = null
    }
    setKopyalanan(null)
    setKopyaHatasi(null)
  }

  async function metniKopyala(metin: string, tur: 'anahtar' | 'yapilandirma') {
    setKopyaHatasi(null)
    if (!navigator.clipboard?.writeText) {
      setKopyalanan(null)
      setKopyaHatasi(
        'Tarayıcınız otomatik kopyalamayı desteklemiyor. Metni seçip elle kopyalayabilirsiniz.',
      )
      return
    }
    try {
      await navigator.clipboard.writeText(metin)
      setKopyalanan(tur)
      if (kopyaZamanlayiciRef.current !== null) {
        window.clearTimeout(kopyaZamanlayiciRef.current)
      }
      kopyaZamanlayiciRef.current = window.setTimeout(() => {
        setKopyalanan(null)
        kopyaZamanlayiciRef.current = null
      }, 2000)
    } catch {
      setKopyalanan(null)
      setKopyaHatasi(
        'Pano erişimi reddedildi veya bu bağlantıda kullanılamıyor. Metni seçip elle kopyalayabilirsiniz.',
      )
    }
  }

  async function anahtarOlusturmayiGonder(olay: FormEvent<HTMLFormElement>) {
    olay.preventDefault()
    if (!belirtec || olusturuluyor || anahtarlarYukleniyor || listeHatasi !== null) {
      return
    }
    if (limitDoldu) {
      setFormHatasi(`En fazla ${MAKS_MCP_ANAHTARI} adet MCP anahtarı oluşturabilirsiniz.`)
      return
    }

    const temizAd = anahtarAdi.trim()
    if (!temizAd) {
      setFormHatasi('Anahtar adı boş olamaz.')
      return
    }
    if (temizAd.length > 80) {
      setFormHatasi('Anahtar adı en fazla 80 karakter olabilir.')
      return
    }

    const secilenGun = gecerlilikGunu === '' ? null : Number(gecerlilikGunu)
    if (
      secilenGun !== null &&
      (!Number.isInteger(secilenGun) || secilenGun < 1 || secilenGun > 365)
    ) {
      setFormHatasi('Geçerli bir süre seçin.')
      return
    }

    setOlusturuluyor(true)
    setFormHatasi(null)
    setIptalHatasi(null)

    try {
      const olusturulan = await mcpAnahtariOlustur(belirtec, {
        ad: temizAd,
        gecerlilikGunu: secilenGun,
      })
      kopyaDurumunuSifirla()
      setYeniAnahtar(olusturulan)
      setAnahtarDurumu((onceki) => ({
        yuklenenAnahtar: yuklemeAnahtari,
        liste: [
          {
            id: olusturulan.id,
            ad: olusturulan.ad,
            anahtarOneki: olusturulan.anahtarOneki,
            olusturulmaZamani: olusturulan.olusturulmaZamani,
            sonKullanilmaZamani: null,
            sonGecerlilikZamani: olusturulan.sonGecerlilikZamani,
          },
          ...onceki.liste,
        ],
        hata: null,
      }))
      setAnahtarAdi('')
      setGecerlilikGunu('')
    } catch (yakalanan) {
      if (yakalanan instanceof ApiHatasi) {
        setFormHatasi(yakalanan.ayrinti)
      } else {
        setFormHatasi('MCP erişim anahtarı oluşturulurken beklenmeyen bir hata oluştu.')
      }
    } finally {
      setOlusturuluyor(false)
    }
  }

  async function anahtarIptaliniOnayla(anahtarId: number) {
    if (!belirtec || iptalEdilenId !== null) {
      return
    }
    setIptalEdilenId(anahtarId)
    setIptalHatasi(null)
    setFormHatasi(null)

    try {
      await mcpAnahtariSil(belirtec, anahtarId)
      setAnahtarDurumu((onceki) => ({
        ...onceki,
        liste: onceki.liste.filter((kayit) => kayit.id !== anahtarId),
      }))
      setOnaylananAnahtarId(null)
      if (yeniAnahtar?.id === anahtarId) {
        kopyaDurumunuSifirla()
        setYeniAnahtar(null)
      }
    } catch (yakalanan) {
      if (yakalanan instanceof ApiHatasi) {
        setIptalHatasi(yakalanan.ayrinti)
      } else {
        setIptalHatasi('MCP erişim anahtarı iptal edilirken beklenmeyen bir hata oluştu.')
      }
    } finally {
      setIptalEdilenId(null)
    }
  }

  async function silmeyiGonder(olay: FormEvent<HTMLFormElement>) {
    olay.preventDefault()
    if (!belirtec || !onayEslesiyor) {
      return
    }
    setSiliniyor(true)
    setHata(null)
    try {
      await hesabimiSil(belirtec)
      cikisYap()
      void yonlendir('/giris', { replace: true })
    } catch (yakalanan) {
      if (yakalanan instanceof ApiHatasi) {
        setHata(yakalanan.ayrinti)
      } else {
        setHata('Hesap silinirken beklenmeyen bir hata oluştu.')
      }
      setSiliniyor(false)
    }
  }

  return (
    <section className="ozet-alani" aria-labelledby="profil-basligi">
      <header className="sayfa-basligi">
        <p className="kucuk-etiket">Hesap ve Güvenlik</p>
        <h1 id="profil-basligi">Profilim</h1>
        <p className="aciklama">
          Oturum bilgilerinizi görüntüleyebilir, MCP erişim anahtarlarınızı
          yönetebilir ve hesabınızı kalıcı olarak silebilirsiniz.
        </p>
      </header>

      <article className="kart">
        <h2>Kullanıcı bilgileri</h2>
        <dl className="bilgi-listesi">
          <div>
            <dt>Kullanıcı adı</dt>
            <dd>{kullanici.kullaniciAdi}</dd>
          </div>
          <div>
            <dt>Rol</dt>
            <dd>{kullanici.rol === 'yonetici' ? 'Yönetici' : 'Kullanıcı'}</dd>
          </div>
        </dl>
      </article>

      <article className="kart" aria-labelledby="mcp-anahtarlari-basligi">
        <h2 id="mcp-anahtarlari-basligi">MCP Erişim Anahtarları (Salt-Okunur)</h2>
        <p className="aciklama">
          Antigravity ve uyumlu MCP istemcilerinden hesap, işlem, bütçe ve
          tekrarlayan kural verilerinizi yalnızca okuma yetkisiyle sorgulamak
          için erişim anahtarı oluşturabilirsiniz. Bu anahtarlarla hiçbir
          ekleme, silme veya değiştirme işlemi yapılmaz.
        </p>

        <form className="form" onSubmit={anahtarOlusturmayiGonder} noValidate>
          <div className="mcp-form-izgara">
            <div className="alan">
              <label htmlFor="mcp-anahtar-adi">Anahtar adı</label>
              <input
                id="mcp-anahtar-adi"
                type="text"
                value={anahtarAdi}
                onChange={(olay) => setAnahtarAdi(olay.target.value)}
                placeholder="Antigravity Dizüstü"
                maxLength={80}
                disabled={olusturuluyor || limitDoldu}
                autoComplete="off"
                required
              />
            </div>

            <div className="alan">
              <label htmlFor="mcp-anahtar-suresi">Geçerlilik süresi</label>
              <select
                id="mcp-anahtar-suresi"
                value={gecerlilikGunu}
                onChange={(olay) => setGecerlilikGunu(olay.target.value)}
                disabled={olusturuluyor || limitDoldu}
              >
                {GECERLILIK_SECENEKLERI.map((secenek) => (
                  <option key={secenek.deger || 'suresiz'} value={secenek.deger}>
                    {secenek.etiket}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {limitDoldu && (
            <p className="alan-ipucu" role="status">
              En fazla {MAKS_MCP_ANAHTARI} aktif anahtar oluşturabilirsiniz. Yeni
              bir anahtar oluşturmak için mevcut anahtarlardan birini iptal edin.
            </p>
          )}

          {formHatasi && (
            <div className="hata-mesaji" role="alert">
              {formHatasi}
            </div>
          )}

          <div className="form-dugmeler form-sifir">
            <button
              type="submit"
              className="dugme birincil"
              disabled={
                olusturuluyor ||
                anahtarlarYukleniyor ||
                listeHatasi !== null ||
                limitDoldu ||
                !anahtarAdi.trim()
              }
            >
              {olusturuluyor ? 'Oluşturuluyor...' : 'Anahtar oluştur'}
            </button>
          </div>
        </form>

        {yeniAnahtar && (
          <section className="mcp-yeni-anahtar" aria-labelledby="yeni-mcp-basligi">
            <div className="mcp-yeni-anahtar-ust">
              <h3 id="yeni-mcp-basligi">Yeni anahtar hazır: {yeniAnahtar.ad}</h3>
              <button
                type="button"
                className="dugme ikincil kucuk"
                onClick={() => {
                  kopyaDurumunuSifirla()
                  setYeniAnahtar(null)
                }}
              >
                Kapat
              </button>
            </div>

            <p className="mcp-uyari-metni" role="status">
              Bu anahtar yalnızca bir kez gösterilir; şimdi kopyalayıp güvenli
              bir yere kaydedin.
            </p>

            <div className="mcp-alt-kutu">
              <div className="mcp-bolum-etiket">
                <span>Erişim anahtarı</span>
                <button
                  type="button"
                  className="dugme ikincil kucuk"
                  onClick={() => void metniKopyala(yeniAnahtar.anahtar, 'anahtar')}
                >
                  {kopyalanan === 'anahtar' ? 'Kopyalandı' : 'Kopyala'}
                </button>
              </div>
              <code className="mcp-kod-satir">{yeniAnahtar.anahtar}</code>
            </div>

            <div className="mcp-alt-kutu">
              <div className="mcp-bolum-etiket">
                <span>Antigravity yapılandırması (~/.gemini/config/mcp_config.json)</span>
                <button
                  type="button"
                  className="dugme ikincil kucuk"
                  onClick={() => void metniKopyala(yapilandirmaMetni, 'yapilandirma')}
                >
                  {kopyalanan === 'yapilandirma'
                    ? 'Yapılandırma kopyalandı'
                    : 'Yapılandırmayı kopyala'}
                </button>
              </div>
              <pre className="mcp-kod-blok">
                <code>{yapilandirmaMetni}</code>
              </pre>
            </div>

            {kopyaHatasi && (
              <div className="hata-mesaji" role="alert">
                {kopyaHatasi}
              </div>
            )}
          </section>
        )}

        <div className="mcp-liste-bolum">
          <h3 className="mcp-liste-baslik">
            Aktif anahtarlar ({anahtarlar.length} / {MAKS_MCP_ANAHTARI})
          </h3>

          {iptalHatasi && (
            <div className="hata-mesaji" role="alert">
              {iptalHatasi}
            </div>
          )}

          {anahtarlarYukleniyor ? (
            <p className="aciklama" role="status">
              Erişim anahtarları yükleniyor...
            </p>
          ) : listeHatasi ? (
            <div className="mcp-alt-kutu">
              <div className="hata-mesaji" role="alert">
                {listeHatasi}
              </div>
              <div className="form-dugmeler form-sifir">
                <button
                  type="button"
                  className="dugme ikincil kucuk"
                  onClick={() => setYenilemeSayaci((onceki) => onceki + 1)}
                >
                  Tekrar dene
                </button>
              </div>
            </div>
          ) : anahtarlar.length === 0 ? (
            <p className="aciklama">
              Henüz oluşturulmuş bir MCP erişim anahtarınız yok.
            </p>
          ) : (
            <ul className="mcp-anahtar-listesi">
              {anahtarlar.map((anahtar) => {
                const onayBekliyor = onaylananAnahtarId === anahtar.id
                const iptalEdiliyor = iptalEdilenId === anahtar.id
                return (
                  <li key={anahtar.id} className="mcp-anahtar-satir">
                    <div className="mcp-anahtar-bilgi">
                      <div className="mcp-anahtar-ad">
                        <strong>{anahtar.ad}</strong>
                        <code className="mcp-anahtar-onek">
                          {anahtar.anahtarOneki}...
                        </code>
                      </div>
                      <div className="mcp-anahtar-meta">
                        <span>
                          Oluşturulma: {zamanBicimle(anahtar.olusturulmaZamani)}
                        </span>
                        <span>
                          Son kullanım:{' '}
                          {anahtar.sonKullanilmaZamani
                            ? zamanBicimle(anahtar.sonKullanilmaZamani)
                            : 'Henüz kullanılmadı'}
                        </span>
                        <span>
                          Son geçerlilik:{' '}
                          {anahtar.sonGecerlilikZamani
                            ? zamanBicimle(anahtar.sonGecerlilikZamani)
                            : 'Süresiz'}
                        </span>
                      </div>
                    </div>

                    <div className="mcp-satir-eylemler">
                      {onayBekliyor ? (
                        <>
                          <button
                            type="button"
                            className="dugme tehlike kucuk"
                            onClick={() => void anahtarIptaliniOnayla(anahtar.id)}
                            disabled={iptalEdiliyor}
                          >
                            {iptalEdiliyor ? 'İptal ediliyor...' : 'Onayla'}
                          </button>
                          <button
                            type="button"
                            className="dugme ikincil kucuk"
                            onClick={() => setOnaylananAnahtarId(null)}
                            disabled={iptalEdiliyor}
                          >
                            Vazgeç
                          </button>
                        </>
                      ) : (
                        <button
                          type="button"
                          className="dugme ikincil kucuk"
                          onClick={() => {
                            setOnaylananAnahtarId(anahtar.id)
                            setIptalHatasi(null)
                          }}
                          disabled={iptalEdilenId !== null}
                        >
                          İptal et
                        </button>
                      )}
                    </div>
                  </li>
                )
              })}
            </ul>
          )}
        </div>
      </article>

      <article className="kart tehlike-alani">
        <h2>Tehlikeli alan</h2>
        <p className="aciklama">
          Hesabınızı sildiğinizde tüm hesaplarınız, işlemleriniz, banka dökümü
          kayıtlarınız, özel kategorileriniz, bütçeleriniz ve tekrarlayan işlem
          kurallarınız geri döndürülemez biçimde silinir.
        </p>

        {!onayAcik ? (
          <div className="form-dugmeler">
            <button
              type="button"
              className="dugme tehlike"
              onClick={() => {
                setOnayAcik(true)
                setOnayMetni('')
                setHata(null)
              }}
            >
              Hesabımı sil
            </button>
          </div>
        ) : (
          <form className="form" onSubmit={silmeyiGonder} noValidate>
            <div className="alan">
              <label htmlFor="profil-sil-onay">
                Onaylamak için kullanıcı adınızı yazın:{' '}
                <strong>{kullanici.kullaniciAdi}</strong>
              </label>
              <input
                id="profil-sil-onay"
                type="text"
                value={onayMetni}
                onChange={(olay) => setOnayMetni(olay.target.value)}
                disabled={siliniyor}
                autoComplete="off"
                required
              />
            </div>

            {hata && (
              <div className="hata-mesaji" role="alert">
                {hata}
              </div>
            )}

            <div className="form-dugmeler">
              <button
                type="submit"
                className="dugme tehlike"
                disabled={siliniyor || !onayEslesiyor}
              >
                {siliniyor ? 'Hesap siliniyor...' : 'Kalıcı olarak sil'}
              </button>
              <button
                type="button"
                className="dugme ikincil"
                onClick={() => {
                  setOnayAcik(false)
                  setOnayMetni('')
                  setHata(null)
                }}
                disabled={siliniyor}
              >
                Vazgeç
              </button>
            </div>
          </form>
        )}
      </article>
    </section>
  )
}
