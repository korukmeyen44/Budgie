export type EylemTuru =
  | 'islem_olustur'
  | 'butce_olustur'
  | 'butce_guncelle'
  | 'tekrarlayan_olustur'

export type EylemDurumu =
  | 'yok'
  | 'onay_bekliyor'
  | 'onaylandi'
  | 'reddedildi'
  | 'hata'

export interface IzAdimi {
  dugum: string
  model: string | null
  araclar: string[]
  sureMs: number
  notBilgisi: string | null
}

export interface IzOzeti {
  rota: string
  sureMs: number
  ajanlar: string[]
  araclar: string[]
  dogrulamaOnayli: boolean
  dogrulamaNotu: string | null
  duzeltmeYapildi: boolean
  tokenToplam: number | null
  adimlar: IzAdimi[]
}

export interface EylemTaslagi {
  eylemTuru: EylemTuru
  ozet: string
  yuk: Record<string, unknown>
  gosterimAlanlari: Record<string, string>
}

export interface EylemSonucu {
  basarili: boolean
  eylemTuru: EylemTuru
  kayitId: number | null
  mesaj: string
  hataKodu: number | null
}

export interface OturumOzeti {
  id: string
  baslik: string
  olusturulmaZamani: string
  guncellenmeZamani: string
  bekleyenOnayVarMi: boolean
  sonMesajOzeti: string | null
}

export interface AsistanMesaji {
  id: number
  rol: 'kullanici' | 'asistan'
  icerik: string
  izOzeti: IzOzeti | null
  eylemTaslagi: EylemTaslagi | null
  eylemDurumu: EylemDurumu
  olusturulmaZamani: string
}

export interface OturumDetay {
  id: string
  baslik: string
  olusturulmaZamani: string
  guncellenmeZamani: string
  mesajlar: AsistanMesaji[]
}

export interface EylemKararYaniti {
  guncellenenTaslakMesaji: AsistanMesaji
  sonucMesaji: AsistanMesaji
  eylemSonucu: EylemSonucu
}

export type SseOlayi =
  | { tur: 'durum'; veri: { dugum: string; aciklama: string } }
  | {
      tur: 'arac'
      veri: {
        dugum: string
        aracAdi: string
        durum: 'basladi' | 'tamamlandi'
        sureMs?: number
      }
    }
  | { tur: 'metin'; veri: { parca: string } }
  | { tur: 'eylem_onayi'; veri: { mesajId: number; eylemTaslagi: EylemTaslagi } }
  | {
      tur: 'tamamlandi'
      veri: {
        mesajId: number
        izOzeti: IzOzeti | null
        eylemDurumu: EylemDurumu
      }
    }
  | { tur: 'hata'; veri: { kod: string; mesaj: string } }
