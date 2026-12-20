import { Navigate, Route, Routes } from 'react-router'
import { OturumSaglayici } from './baglam/OturumSaglayici'
import { KorumaliRota } from './bilesenler/KorumaliRota'
import { UygulamaYerlesimi } from './bilesenler/UygulamaYerlesimi'
import { AsistanSayfasi } from './sayfalar/AsistanSayfasi'
import { ButcelerSayfasi } from './sayfalar/ButcelerSayfasi'
import { DokumYuklemeSayfasi } from './sayfalar/DokumYuklemeSayfasi'
import { GirisSayfasi } from './sayfalar/GirisSayfasi'
import { HesaplarSayfasi } from './sayfalar/HesaplarSayfasi'
import { IslemFormuSayfasi } from './sayfalar/IslemFormuSayfasi'
import { IslemlerSayfasi } from './sayfalar/IslemlerSayfasi'
import { KayitSayfasi } from './sayfalar/KayitSayfasi'
import { OzetSayfasi } from './sayfalar/OzetSayfasi'
import { ProfilSayfasi } from './sayfalar/ProfilSayfasi'
import { TekrarlayanSayfasi } from './sayfalar/TekrarlayanSayfasi'
import { YonetimPaneli } from './sayfalar/YonetimPaneli'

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
            <Route
              path="/hesaplar/:hesapId/dokum-yukle"
              element={<DokumYuklemeSayfasi />}
            />
            <Route path="/islemler" element={<IslemlerSayfasi />} />
            <Route path="/islemler/yeni" element={<IslemFormuSayfasi />} />
            <Route path="/islemler/:id" element={<IslemFormuSayfasi />} />
            <Route path="/butceler" element={<ButcelerSayfasi />} />
            <Route path="/tekrarlayan" element={<TekrarlayanSayfasi />} />
            <Route path="/asistan" element={<AsistanSayfasi />} />
            <Route path="/profil" element={<ProfilSayfasi />} />
            <Route element={<KorumaliRota izinliRoller={['yonetici']} />}>
              <Route path="/yonetim" element={<YonetimPaneli />} />
            </Route>
          </Route>
        </Route>

        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </OturumSaglayici>
  )
}
