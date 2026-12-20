import type { KategoriTuru } from './kategori'

export interface YonetimOzet {
  toplamKullanici: number
  normalKullaniciSayisi: number
  yoneticiSayisi: number
  varsayilanKategoriSayisi: number
  ozelKategoriSayisi: number
  toplamHesap: number
  bankaHesapSayisi: number
  nakitHesapSayisi: number
  krediHesapSayisi: number
  toplamIslem: number
  toplamButce: number
  toplamIceAktarma: number
}

export interface YonetimKategori {
  id: number
  ad: string
  tur: KategoriTuru
  islemSayisi: number
  butceSayisi: number
  tekrarlayanSayisi: number
  silinebilir: boolean
}

export interface YonetimKategoriGirdisi {
  ad: string
  tur: KategoriTuru
}
