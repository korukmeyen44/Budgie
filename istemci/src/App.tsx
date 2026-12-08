import { Navigate, Route, Routes } from 'react-router'
import { OturumSaglayici } from './baglam/OturumSaglayici'
import { KorumaliRota } from './bilesenler/KorumaliRota'
import { UygulamaYerlesimi } from './bilesenler/UygulamaYerlesimi'
import { GirisSayfasi } from './sayfalar/GirisSayfasi'
import { HesaplarSayfasi } from './sayfalar/HesaplarSayfasi'
import { KayitSayfasi } from './sayfalar/KayitSayfasi'
import { OzetSayfasi } from './sayfalar/OzetSayfasi'

export default function App() {
  return (
    <OturumSaglayici>
      <Routes>
        <Route path="/giris" element={<GirisSayfasi />} />
        <Route path="/kayit" element={<KayitSayfasi />} />

        <Route element={<KorumaliRota />}>
          <Route element={<UygulamaYerlesimi />}>
            <Route path="/" element={<OzetSayfasi />} />
            <Route path="/hesaplar" element={<HesaplarSayfasi />} />
          </Route>
        </Route>

        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </OturumSaglayici>
  )
}
