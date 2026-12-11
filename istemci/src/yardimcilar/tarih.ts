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
