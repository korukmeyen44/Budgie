import { createContext } from 'react'
import type { Kullanici } from '../tipler/kimlik'

export const OTURUM_ANAHTARI = 'budgie_erisim_belirteci'

export interface OturumDegeri {
  kullanici: Kullanici | null
  belirtec: string | null
  yukleniyor: boolean
  girisYap: (kullaniciAdi: string, sifre: string) => Promise<void>
  kayitOlVeGirisYap: (kullaniciAdi: string, sifre: string) => Promise<void>
  cikisYap: () => void
}

export const OturumBaglami = createContext<OturumDegeri | null>(null)
