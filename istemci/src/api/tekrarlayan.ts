import type {
  TekrarlayanIslem,
  TekrarlayanIslemGirdisi,
  TekrarlayanUretimYaniti,
} from '../tipler/tekrarlayan'
import { istekGonder } from './istemci'

export function tekrarlayanlariGetir(belirtec: string): Promise<TekrarlayanIslem[]> {
  return istekGonder<TekrarlayanIslem[]>('/tekrarlayan-islemler', {
    method: 'GET',
    belirtec,
  })
}

export function tekrarlayanOlustur(
  belirtec: string,
  veri: TekrarlayanIslemGirdisi,
): Promise<TekrarlayanIslem> {
  return istekGonder<TekrarlayanIslem>('/tekrarlayan-islemler', {
    method: 'POST',
    belirtec,
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(veri),
  })
}

export function tekrarlayanGuncelle(
  belirtec: string,
  kuralId: number,
  veri: TekrarlayanIslemGirdisi,
): Promise<TekrarlayanIslem> {
  return istekGonder<TekrarlayanIslem>(`/tekrarlayan-islemler/${kuralId}`, {
    method: 'PUT',
    belirtec,
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(veri),
  })
}

export function tekrarlayanSil(belirtec: string, kuralId: number): Promise<void> {
  return istekGonder<void>(`/tekrarlayan-islemler/${kuralId}`, {
    method: 'DELETE',
    belirtec,
  })
}

export function tekrarlayanlariUret(
  belirtec: string,
  ay?: string,
): Promise<TekrarlayanUretimYaniti> {
  const yol = ay
    ? `/tekrarlayan-islemler/uret?ay=${encodeURIComponent(ay)}`
    : '/tekrarlayan-islemler/uret'
  return istekGonder<TekrarlayanUretimYaniti>(yol, {
    method: 'POST',
    belirtec,
  })
}
