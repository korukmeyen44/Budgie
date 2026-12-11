import type { AylikRapor } from '../tipler/rapor'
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
