export type ButceSeviyesi = 'normal' | 'uyari' | 'asim'

export interface ButceDolulukSonucu {
  yuzde: number
  gorselGenislik: number
  seviye: ButceSeviyesi
  kalanKurus: number
}

export function butceDolulukHesapla(
  harcananKurus: number,
  sinirKurus: number,
): ButceDolulukSonucu {
  const guvenliHarcanan = Math.max(0, harcananKurus)
  const yuzde =
    sinirKurus > 0 ? Math.floor((guvenliHarcanan * 100) / sinirKurus) : 0
  const gorselGenislik = Math.min(100, Math.max(0, yuzde))

  let seviye: ButceSeviyesi = 'normal'
  if (yuzde >= 100) {
    seviye = 'asim'
  } else if (yuzde >= 80) {
    seviye = 'uyari'
  }

  return {
    yuzde,
    gorselGenislik,
    seviye,
    kalanKurus: sinirKurus - guvenliHarcanan,
  }
}
