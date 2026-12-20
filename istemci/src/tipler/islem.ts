import type { KategoriTuru } from './kategori'

export interface Islem {
  id: number
  hesapId: number
  hesapAd: string
  kategoriId: number
  kategoriAd: string
  tur: KategoriTuru
  tutarKurus: number
  tarih: string
  aciklama: string
  iceAktarmaId: number | null
  tekrarlayanIslemId: number | null
  eslendi: boolean
  eslesenTekrarlayanId: number | null
  eslesenTekrarlayanAd: string | null
}

export interface IslemGirdisi {
  hesapId: number
  kategoriId: number
  tutarKurus: number
  tarih: string
  aciklama: string
}

export interface IslemEslesmeGirdisi {
  eslendi: boolean
  tekrarlayanIslemId: number | null
}

export interface IslemSuzgecleri {
  baslangic?: string
  bitis?: string
  hesapId?: number
  kategoriId?: number
  tur?: KategoriTuru
  eslendi?: boolean
  sayfa?: number
  boyut?: number
}

export interface IslemListeYaniti {
  ogeler: Islem[]
  toplam: number
  sayfa: number
  boyut: number
  toplamSayfa: number
}
