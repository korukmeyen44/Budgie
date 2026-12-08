export type Rol = 'kullanici' | 'yonetici'

export interface Kullanici {
  id: number
  kullaniciAdi: string
  rol: Rol
}

export interface KayitIstegi {
  kullaniciAdi: string
  sifre: string
}

export interface TokenYaniti {
  access_token: string
  token_type: 'bearer'
}
