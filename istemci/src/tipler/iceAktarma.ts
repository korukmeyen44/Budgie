import type { KategoriTuru } from './kategori'

export type DokumBicimi = 'csv' | 'xlsx'
export type DokumSablonu = 'vakifbank' | 'genel'

export interface DokumSatirOnizleme {
  satirNo: number
  tarih: string
  tur: KategoriTuru
  tutarKurus: number
  aciklama: string
  kategoriId: number
  kategoriAd: string
  mukerrer: boolean
}

export interface DokumOnizlemeYaniti {
  dosyaAdi: string
  bicim: DokumBicimi
  sablon: DokumSablonu
  toplamSatir: number
  yeniSatirSayisi: number
  atlananMukerrerSayisi: number
  toplamGelirKurus: number
  toplamGiderKurus: number
  satirlar: DokumSatirOnizleme[]
}

export interface DokumAktarmaYaniti {
  aktarmaId: number
  hesapId: number
  dosyaAdi: string
  bicim: DokumBicimi
  sablon: DokumSablonu
  eklenenSayisi: number
  atlananMukerrerSayisi: number
  toplamGelirKurus: number
  toplamGiderKurus: number
  guncelHesapKurus: number
}

export interface IceAktarmaOzeti {
  id: number
  hesapId: number
  dosyaAdi: string
  bicim: DokumBicimi
  durum: 'tamamlandi' | 'hatali'
  islemSayisi: number
  olusturulmaZamani: string
}
