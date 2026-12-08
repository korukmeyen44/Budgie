import type { Hesap, HesapGirdisi } from '../tipler/hesap'
import { istekGonder } from './istemci'

export function hesaplariGetir(belirtec: string): Promise<Hesap[]> {
  return istekGonder<Hesap[]>('/hesaplar', {
    method: 'GET',
    belirtec,
  })
}

export function hesapGetir(belirtec: string, hesapId: number): Promise<Hesap> {
  return istekGonder<Hesap>(`/hesaplar/${hesapId}`, {
    method: 'GET',
    belirtec,
  })
}

export function hesapOlustur(belirtec: string, veri: HesapGirdisi): Promise<Hesap> {
  return istekGonder<Hesap>('/hesaplar', {
    method: 'POST',
    belirtec,
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(veri),
  })
}

export function hesapGuncelle(
  belirtec: string,
  hesapId: number,
  veri: HesapGirdisi,
): Promise<Hesap> {
  return istekGonder<Hesap>(`/hesaplar/${hesapId}`, {
    method: 'PUT',
    belirtec,
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(veri),
  })
}

export function hesapSil(belirtec: string, hesapId: number): Promise<void> {
  return istekGonder<void>(`/hesaplar/${hesapId}`, {
    method: 'DELETE',
    belirtec,
  })
}
