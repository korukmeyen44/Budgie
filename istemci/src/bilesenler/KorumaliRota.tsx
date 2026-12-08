import { Navigate, Outlet, useLocation } from 'react-router'
import { useOturum } from '../kancalar/useOturum'
import type { Rol } from '../tipler/kimlik'

interface KorumaliRotaOzellikleri {
  izinliRoller?: Rol[]
}

export function KorumaliRota({ izinliRoller }: KorumaliRotaOzellikleri) {
  const { kullanici, yukleniyor } = useOturum()
  const konum = useLocation()

  if (yukleniyor) {
    return (
      <main className="sayfa oturum-yukleniyor" role="status" aria-live="polite">
        <p>Oturum doğrulanıyor...</p>
      </main>
    )
  }

  if (kullanici === null) {
    return <Navigate to="/giris" replace state={{ nereden: konum.pathname }} />
  }

  if (izinliRoller && !izinliRoller.includes(kullanici.rol)) {
    return (
      <main className="sayfa">
        <section className="kart hata-kutu" role="alert">
          <h1>Erişim yetkiniz yok</h1>
          <p>Bu sayfayı görüntülemek için gerekli role sahip değilsiniz.</p>
        </section>
      </main>
    )
  }

  return <Outlet />
}
