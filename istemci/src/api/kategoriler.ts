import type { Kategori, KategoriGirdisi, KategoriTuru } from '../tipler/kategori'
import { istekGonder } from './istemci'

export function kategorileriGetir(
  belirtec: string,
  tur?: KategoriTuru,
): Promise<Kategori[]> {
  const yol = tur ? `/kategoriler?tur=${encodeURIComponent(tur)}` : '/kategoriler'
  return istekGonder<Kategori[]>(yol, {
    method: 'GET',
    belirtec,
  })
}

export function kategoriOlustur(
  belirtec: string,
  veri: KategoriGirdisi,
): Promise<Kategori> {
  return istekGonder<Kategori>('/kategoriler', {
    method: 'POST',
    belirtec,
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(veri),
  })
}

export function kategoriSil(belirtec: string, kategoriId: number): Promise<void> {
  return istekGonder<void>(`/kategoriler/${kategoriId}`, {
    method: 'DELETE',
    belirtec,
  })
}
