import { useState, type FormEvent } from 'react'
import { Link, Navigate, useNavigate } from 'react-router'
import { ApiHatasi } from '../api/istemci'
import { useOturum } from '../kancalar/useOturum'

const metinKodlayici = new TextEncoder()

export function KayitSayfasi() {
  const { kullanici, yukleniyor, kayitOlVeGirisYap } = useOturum()
  const yonlendir = useNavigate()

  const [kullaniciAdi, setKullaniciAdi] = useState('')
  const [sifre, setSifre] = useState('')
  const [sifreTekrar, setSifreTekrar] = useState('')
  const [hata, setHata] = useState<string | null>(null)
  const [gonderiliyor, setGonderiliyor] = useState(false)

  if (yukleniyor) {
    return (
      <main className="sayfa oturum-yukleniyor" role="status" aria-live="polite">
        <p>Oturum doğrulanıyor...</p>
      </main>
    )
  }

  if (kullanici !== null) {
    return <Navigate to="/" replace />
  }

  function girdiDogrula(temizKullaniciAdi: string): string | null {
    if (temizKullaniciAdi.length < 3 || temizKullaniciAdi.length > 100) {
      return 'Kullanıcı adı 3 ile 100 karakter arasında olmalıdır.'
    }
    if (/\s/.test(temizKullaniciAdi)) {
      return 'Kullanıcı adı boşluk içeremez.'
    }
    if (sifre.length < 6) {
      return 'Şifre en az 6 karakter olmalıdır.'
    }
    if (metinKodlayici.encode(sifre).length > 72) {
      return 'Şifre en fazla 72 bayt olabilir.'
    }
    if (sifre !== sifreTekrar) {
      return 'Girilen şifreler birbiriyle eşleşmiyor.'
    }
    return null
  }

  async function formGonder(olay: FormEvent<HTMLFormElement>) {
    olay.preventDefault()
    setHata(null)

    const temizKullaniciAdi = kullaniciAdi.trim()
    const dogrulamaHatasi = girdiDogrula(temizKullaniciAdi)
    if (dogrulamaHatasi) {
      setHata(dogrulamaHatasi)
      return
    }

    setGonderiliyor(true)
    try {
      await kayitOlVeGirisYap(temizKullaniciAdi, sifre)
      yonlendir('/', { replace: true })
    } catch (yakalanan) {
      if (yakalanan instanceof ApiHatasi) {
        setHata(yakalanan.ayrinti)
      } else {
        setHata('Kayıt sırasında beklenmeyen bir hata oluştu.')
      }
    } finally {
      setGonderiliyor(false)
    }
  }

  return (
    <main className="kimlik-sayfasi">
      <section className="kart kimlik-karti" aria-labelledby="kayit-basligi">
        <header className="kimlik-baslik">
          <p className="kucuk-etiket">Budgie Kişisel Bütçe</p>
          <h1 id="kayit-basligi">Kayıt ol</h1>
          <p className="aciklama">Yeni bir kişisel bütçe hesabı oluşturun.</p>
        </header>

        <form className="form" onSubmit={formGonder} noValidate>
          <div className="alan">
            <label htmlFor="kayit-kullanici-adi">Kullanıcı adı</label>
            <input
              id="kayit-kullanici-adi"
              name="kullaniciAdi"
              type="text"
              autoComplete="username"
              value={kullaniciAdi}
              onChange={(olay) => setKullaniciAdi(olay.target.value)}
              disabled={gonderiliyor}
              required
            />
            <span className="alan-ipucu">En az 3 karakter, boşluksuz.</span>
          </div>

          <div className="alan">
            <label htmlFor="kayit-sifre">Şifre</label>
            <input
              id="kayit-sifre"
              name="sifre"
              type="password"
              autoComplete="new-password"
              value={sifre}
              onChange={(olay) => setSifre(olay.target.value)}
              disabled={gonderiliyor}
              required
            />
            <span className="alan-ipucu">En az 6 karakter.</span>
          </div>

          <div className="alan">
            <label htmlFor="kayit-sifre-tekrar">Şifre (tekrar)</label>
            <input
              id="kayit-sifre-tekrar"
              name="sifreTekrar"
              type="password"
              autoComplete="new-password"
              value={sifreTekrar}
              onChange={(olay) => setSifreTekrar(olay.target.value)}
              disabled={gonderiliyor}
              required
            />
          </div>

          {hata && (
            <div className="hata-mesaji" role="alert">
              {hata}
            </div>
          )}

          <button type="submit" className="dugme birincil" disabled={gonderiliyor}>
            {gonderiliyor ? 'Hesap oluşturuluyor...' : 'Kayıt ol'}
          </button>
        </form>

        <p className="kimlik-alt-baglanti">
          Zaten hesabınız var mı? <Link to="/giris">Giriş yapın</Link>
        </p>
      </section>
    </main>
  )
}
