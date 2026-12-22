const tlBicimleyici = new Intl.NumberFormat('tr-TR', {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
})

export function kurustanTlBicimle(kurus: number): string {
  return `${tlBicimleyici.format(kurus / 100)} TL`
}

const kisaSayiBicimleyici = new Intl.NumberFormat('tr-TR', {
  maximumFractionDigits: 1,
})

export function kurustanKisaTlBicimle(kurus: number): string {
  const tl = kurus / 100
  const mutlak = Math.abs(tl)
  const isaret = tl < 0 ? '-' : ''
  if (mutlak >= 1_000_000) {
    return `${isaret}${kisaSayiBicimleyici.format(mutlak / 1_000_000)} Mn`
  }
  if (mutlak >= 1_000) {
    return `${isaret}${kisaSayiBicimleyici.format(mutlak / 1_000)} B`
  }
  return `${isaret}${Math.round(mutlak)} ₺`
}

export function kurustanGirdiMetnine(kurus: number): string {
  const eksi = kurus < 0 ? '-' : ''
  const mutlak = Math.abs(kurus)
  const tl = Math.floor(mutlak / 100)
  const kalanKurus = String(mutlak % 100).padStart(2, '0')
  return `${eksi}${tl},${kalanKurus}`
}

export function turkceAcilisBakiyesiKurusaCevir(metin: string): number | null {
  const temiz = metin.trim()
  if (!/^-?\d+(?:,\d{1,2})?$/.test(temiz)) {
    return null
  }

  const eksi = temiz.startsWith('-')
  const isaretsiz = eksi ? temiz.slice(1) : temiz
  const [tlMetni, kurusMetni = ''] = isaretsiz.split(',')

  const tl = Number(tlMetni)
  const kurus = Number(kurusMetni.padEnd(2, '0'))
  const toplam = tl * 100 + kurus
  const sonuc = eksi ? (toplam === 0 ? 0 : -toplam) : toplam

  return Number.isSafeInteger(sonuc) ? sonuc : null
}

export function turkcePozitifTutarKurusaCevir(metin: string): number | null {
  const temiz = metin.trim()
  if (!/^\d+(?:,\d{1,2})?$/.test(temiz)) {
    return null
  }

  const [tlMetni, kurusMetni = ''] = temiz.split(',')
  const tl = Number(tlMetni)
  const kurus = Number(kurusMetni.padEnd(2, '0'))
  const toplam = tl * 100 + kurus

  if (!Number.isSafeInteger(toplam) || toplam <= 0) {
    return null
  }

  return toplam
}
