export function bugununIsoTarihi(): string {
  const simdi = new Date()
  const yil = simdi.getFullYear()
  const ay = String(simdi.getMonth() + 1).padStart(2, '0')
  const gun = String(simdi.getDate()).padStart(2, '0')
  return `${yil}-${ay}-${gun}`
}

export function isoTarihBicimle(iso: string): string {
  const parcalar = iso.split('-')
  if (parcalar.length !== 3) {
    return iso
  }
  const [yil, ay, gun] = parcalar
  return `${gun}.${ay}.${yil}`
}

export function buAyIso(): string {
  const simdi = new Date()
  const yil = simdi.getFullYear()
  const ay = String(simdi.getMonth() + 1).padStart(2, '0')
  return `${yil}-${ay}`
}

export function ayGecerliMi(ay: string): boolean {
  return /^\d{4}-(0[1-9]|1[0-2])$/.test(ay)
}

export function ayKaydir(ay: string, fark: number): string {
  if (!ayGecerliMi(ay)) {
    return buAyIso()
  }
  const [yilMetni, ayMetni] = ay.split('-')
  const tarih = new Date(Number(yilMetni), Number(ayMetni) - 1 + fark, 1)
  const yeniYil = tarih.getFullYear()
  const yeniAy = String(tarih.getMonth() + 1).padStart(2, '0')
  return `${yeniYil}-${yeniAy}`
}

export function ayEtiketiBicimle(ay: string): string {
  if (!ayGecerliMi(ay)) {
    return ay
  }
  const [yilMetni, ayMetni] = ay.split('-')
  const tarih = new Date(Number(yilMetni), Number(ayMetni) - 1, 1)
  const metin = new Intl.DateTimeFormat('tr-TR', {
    month: 'long',
    year: 'numeric',
  }).format(tarih)
  return metin.charAt(0).toLocaleUpperCase('tr-TR') + metin.slice(1)
}

export function kisaAyEtiketiBicimle(ay: string): string {
  if (!ayGecerliMi(ay)) {
    return ay
  }
  const [yilMetni, ayMetni] = ay.split('-')
  const tarih = new Date(Number(yilMetni), Number(ayMetni) - 1, 1)
  const metin = new Intl.DateTimeFormat('tr-TR', {
    month: 'short',
    year: '2-digit',
  }).format(tarih)
  return metin.charAt(0).toLocaleUpperCase('tr-TR') + metin.slice(1)
}

export function aySinirTarihleri(ay: string): { baslangic: string; bitis: string } {
  if (!ayGecerliMi(ay)) {
    return aySinirTarihleri(buAyIso())
  }
  const [yilMetni, ayMetni] = ay.split('-')
  const yil = Number(yilMetni)
  const ayNo = Number(ayMetni)
  const sonGun = String(new Date(yil, ayNo, 0).getDate()).padStart(2, '0')
  return {
    baslangic: `${ay}-01`,
    bitis: `${ay}-${sonGun}`,
  }
}
