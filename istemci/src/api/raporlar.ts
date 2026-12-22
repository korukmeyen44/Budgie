import type { AylikRapor, GrafikRaporu } from '../tipler/rapor'
import { istekGonder } from './istemci'

export function aylikRaporGetir(
  belirtec: string,
  ay: string,
): Promise<AylikRapor> {
  return istekGonder<AylikRapor>(
    `/raporlar/aylik?ay=${encodeURIComponent(ay)}`,
    {
      method: 'GET',
      belirtec,
    },
  )
}

export function grafikRaporuGetir(
  belirtec: string,
  ay: string,
  aySayisi = 6,
): Promise<GrafikRaporu> {
  return istekGonder<GrafikRaporu>(
    `/raporlar/grafikler?ay=${encodeURIComponent(ay)}&aySayisi=${encodeURIComponent(String(aySayisi))}`,
    {
      method: 'GET',
      belirtec,
    },
  )
}
