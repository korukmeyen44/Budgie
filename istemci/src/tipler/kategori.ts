export type KategoriTuru = 'gelir' | 'gider'

export interface Kategori {
  id: number
  ad: string
  tur: KategoriTuru
  varsayilan: boolean
}

export interface KategoriGirdisi {
  ad: string
  tur: KategoriTuru
}
