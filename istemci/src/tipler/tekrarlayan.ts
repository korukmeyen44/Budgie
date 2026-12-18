import type { Islem } from './islem'
import type { KategoriTuru } from './kategori'

export interface TekrarlayanIslem {
  id: number
  hesapId: number
  hesapAd: string
  kategoriId: number
  kategoriAd: string
  tur: KategoriTuru
  tutarKurus: number
  aciklama: string
  gun: number
  baslangicAyi: string
  bitisAyi: string | null
  sonUretilenAy: string | null
  etkin: boolean
}

export interface TekrarlayanIslemGirdisi {
  hesapId: number
  kategoriId: number
  tutarKurus: number
  gun: number
  baslangicAyi: string
  bitisAyi: string | null
  aciklama: string
  etkin: boolean
}

export interface TekrarlayanUretimYaniti {
  hedefAy: string
  uretilenSayisi: number
  islemler: Islem[]
}
