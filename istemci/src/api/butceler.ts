import type {
  Butce,
  ButceGuncelleGirdisi,
  ButceOlusturGirdisi,
} from '../tipler/butce'
import { istekGonder } from './istemci'

export function butceleriGetir(
  belirtec: string,
  ay?: string,
): Promise<Butce[]> {
  const yol = ay ? `/butceler?ay=${encodeURIComponent(ay)}` : '/butceler'
  return istekGonder<Butce[]>(yol, {
    method: 'GET',
    belirtec,
  })
}

export function butceOlustur(
  belirtec: string,
  veri: ButceOlusturGirdisi,
): Promise<Butce> {
  return istekGonder<Butce>('/butceler', {
    method: 'POST',
    belirtec,
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(veri),
  })
}

export function butceGuncelle(
  belirtec: string,
  butceId: number,
  veri: ButceGuncelleGirdisi,
): Promise<Butce> {
  return istekGonder<Butce>(`/butceler/${butceId}`, {
    method: 'PUT',
    belirtec,
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(veri),
  })
}

export function butceSil(belirtec: string, butceId: number): Promise<void> {
  return istekGonder<void>(`/butceler/${butceId}`, {
    method: 'DELETE',
    belirtec,
  })
}
