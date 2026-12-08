import { useState, type FormEvent } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router'
import { ApiHatasi } from '../api/istemci'
import { useOturum } from '../kancalar/useOturum'

interface KonumDurumu {
  nereden?: string
}

export function GirisSayfasi() {
  const { kullanici, yukleniyor, girisYap } = useOturum()
  const yonlendir = useNavigate()
  const konum = useLocation()

  const [kullaniciAdi, setKullaniciAdi] = useState('')
  const [sifre, setSifre] = useState('')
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

  const hedefYol = (konum.state as KonumDurumu | null)?.nereden ?? '/'

  async function formGonder(olay: FormEvent<HTMLFormElement>) {
    olay.preventDefault()
    setHata(null)

    const temizKullaniciAdi = kullaniciAdi.trim()
    if (!temizKullaniciAdi || !sifre) {
      setHata('Lütfen kullanıcı adı ve şifrenizi girin.')
      return
    }

    setGonderiliyor(true)
    try {
      await girisYap(temizKullaniciAdi, sifre)
      yonlendir(hedefYol, { replace: true })
    } catch (yakalanan) {
      if (yakalanan instanceof ApiHatasi) {
        setHata(yakalanan.ayrinti)
      } else {
        setHata('Giriş sırasında beklenmeyen bir hata oluştu.')
      }
    } finally {
      setGonderiliyor(false)
    }
  }

  return (
    <main className="kimlik-sayfasi">
      <section className="kart kimlik-karti" aria-labelledby="giris-basligi">
        <header className="kimlik-baslik">
          <p className="kucuk-etiket">Budgie Kişisel Bütçe</p>
          <h1 id="giris-basligi">Giriş yap</h1>
          <p className="aciklama">Hesaplarınıza ve aylık bütçe özetinize erişin.</p>
        </header>

        <form className="form" onSubmit={formGonder} noValidate>
          <div className="alan">
            <label htmlFor="giris-kullanici-adi">Kullanıcı adı</label>
            <input
              id="giris-kullanici-adi"
              name="kullaniciAdi"
              type="text"
              autoComplete="username"
              value={kullaniciAdi}
              onChange={(olay) => setKullaniciAdi(olay.target.value)}
              disabled={gonderiliyor}
              required
            />
          </div>

          <div className="alan">
            <label htmlFor="giris-sifre">Şifre</label>
            <input
              id="giris-sifre"
              name="sifre"
              type="password"
              autoComplete="current-password"
              value={sifre}
              onChange={(olay) => setSifre(olay.target.value)}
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
            {gonderiliyor ? 'Giriş yapılıyor...' : 'Giriş yap'}
          </button>
        </form>

        <p className="kimlik-alt-baglanti">
          Hesabınız yok mu? <Link to="/kayit">Kayıt olun</Link>
        </p>
      </section>
    </main>
  )
}
