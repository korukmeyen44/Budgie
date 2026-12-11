export type { ButceSeviyesi } from '../yardimcilar/butce'
import type { ButceSeviyesi } from '../yardimcilar/butce'

export interface Butce {
  id: number
  kategoriId: number
  kategoriAd: string
  ay: string
  sinirKurus: number
}

export interface ButceOlusturGirdisi {
  kategoriId: number
  ay: string
  sinirKurus: number
}

export interface ButceGuncelleGirdisi {
  sinirKurus: number
}

export interface ButceDurumu {
  butceId: number
  kategoriId: number
  kategoriAd: string
  sinirKurus: number
  harcananKurus: number
  kalanKurus: number
  dolulukYuzdesi: number
  durum: ButceSeviyesi
}
