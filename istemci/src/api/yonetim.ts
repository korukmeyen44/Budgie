import type {
  YonetimKategori,
  YonetimKategoriGirdisi,
  YonetimOzet,
} from '../tipler/yonetim'
import { istekGonder } from './istemci'

export function yonetimOzetGetir(belirtec: string): Promise<YonetimOzet> {
  return istekGonder<YonetimOzet>('/yonetim/ozet', {
    method: 'GET',
    belirtec,
  })
}

export function yonetimKategorileriGetir(
  belirtec: string,
): Promise<YonetimKategori[]> {
  return istekGonder<YonetimKategori[]>('/yonetim/kategoriler', {
    method: 'GET',
    belirtec,
  })
}

export function yonetimKategoriOlustur(
  belirtec: string,
  veri: YonetimKategoriGirdisi,
): Promise<YonetimKategori> {
  return istekGonder<YonetimKategori>('/yonetim/kategoriler', {
    method: 'POST',
    belirtec,
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(veri),
  })
}

export function yonetimKategoriGuncelle(
  belirtec: string,
  kategoriId: number,
  veri: YonetimKategoriGirdisi,
): Promise<YonetimKategori> {
  return istekGonder<YonetimKategori>(`/yonetim/kategoriler/${kategoriId}`, {
    method: 'PUT',
    belirtec,
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(veri),
  })
}

export function yonetimKategoriSil(
  belirtec: string,
  kategoriId: number,
): Promise<void> {
  return istekGonder<void>(`/yonetim/kategoriler/${kategoriId}`, {
    method: 'DELETE',
    belirtec,
  })
}
