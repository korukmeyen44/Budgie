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

export interface AylikTrendNoktasi {
  ay: string
  toplamGelirKurus: number
  toplamGiderKurus: number
  netKurus: number
}

export interface GunlukHarcamaNoktasi {
  tarih: string
  gun: number
  giderKurus: number
  kumulatifGiderKurus: number
}

export interface GrafikRaporu {
  ay: string
  aySayisi: number
  aylikTrend: AylikTrendNoktasi[]
  gunlukHarcamalar: GunlukHarcamaNoktasi[]
}
