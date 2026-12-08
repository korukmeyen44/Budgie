export type HesapTuru = 'nakit' | 'banka' | 'kredi'

export interface Hesap {
  id: number
  ad: string
  tur: HesapTuru
  acilisKurus: number
  guncelKurus: number
}

export interface HesapGirdisi {
  ad: string
  tur: HesapTuru
  acilisKurus: number
}
