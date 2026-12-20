import { Link, NavLink, Outlet, useLocation } from 'react-router'
import { useOturum } from '../kancalar/useOturum'

export function UygulamaYerlesimi() {
  const { kullanici, cikisYap } = useOturum()
  const { pathname } = useLocation()
  const asistanSayfasiMi = pathname === '/asistan'

  return (
    <div className="kabuk">
      <header className="ust-cubuk">
        <div className="ust-cubuk-ic">
          <div className="ust-sol">
            <Link to="/" className="marka">
              Budgie
            </Link>
            <nav className="gezinme" aria-label="Ana gezinme">
              <NavLink
                to="/"
                end
                className={({ isActive }) =>
                  isActive ? 'gezinme-baglanti etkin' : 'gezinme-baglanti'
                }
              >
                Özet
              </NavLink>
              <NavLink
                to="/hesaplar"
                className={({ isActive }) =>
                  isActive ? 'gezinme-baglanti etkin' : 'gezinme-baglanti'
                }
              >
                Hesaplar
              </NavLink>
              <NavLink
                to="/islemler"
                className={({ isActive }) =>
                  isActive ? 'gezinme-baglanti etkin' : 'gezinme-baglanti'
                }
              >
                İşlemler
              </NavLink>
              <NavLink
                to="/butceler"
                className={({ isActive }) =>
                  isActive ? 'gezinme-baglanti etkin' : 'gezinme-baglanti'
                }
              >
                Bütçeler
              </NavLink>
              <NavLink
                to="/tekrarlayan"
                className={({ isActive }) =>
                  isActive ? 'gezinme-baglanti etkin' : 'gezinme-baglanti'
                }
              >
                Tekrarlayan
              </NavLink>
              <NavLink
                to="/asistan"
                className={({ isActive }) =>
                  isActive ? 'gezinme-baglanti etkin' : 'gezinme-baglanti'
                }
              >
                Asistan
              </NavLink>
              {kullanici?.rol === 'yonetici' && (
                <NavLink
                  to="/yonetim"
                  className={({ isActive }) =>
                    isActive ? 'gezinme-baglanti etkin' : 'gezinme-baglanti'
                  }
                >
                  Yönetim
                </NavLink>
              )}
            </nav>
          </div>

          {kullanici && (
            <div className="ust-sag">
              <Link to="/profil" className="kullanici-etiketi" title="Profil ve hesap ayarları">
                <strong>{kullanici.kullaniciAdi}</strong>
                <span className="rol-rozeti">
                  {kullanici.rol === 'yonetici' ? 'Yönetici' : 'Kullanıcı'}
                </span>
              </Link>
              <button type="button" className="dugme ikincil" onClick={cikisYap}>
                Çıkış yap
              </button>
            </div>
          )}
        </div>
      </header>

      <main className={asistanSayfasiMi ? 'sayfa sayfa-asistan' : 'sayfa'}>
        <Outlet />
      </main>
    </div>
  )
}
