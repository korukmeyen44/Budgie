import type { ButceDurumu } from './butce'

export interface KategoriHarcama {
  kategoriId: number
  kategoriAd: string
  toplamKurus: number
  islemSayisi: number
}

export interface AylikRapor {
  ay: string
  toplamGelirKurus: number
  toplamGiderKurus: number
  netKurus: number
  islemSayisi: number
  kategoriHarcamalari: KategoriHarcama[]
  butceDurumlari: ButceDurumu[]
}
