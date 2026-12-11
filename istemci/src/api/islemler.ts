import type {
  Islem,
  IslemGirdisi,
  IslemListeYaniti,
  IslemSuzgecleri,
} from '../tipler/islem'
import { istekGonder } from './istemci'

export function islemleriGetir(
  belirtec: string,
  suzgecler: IslemSuzgecleri = {},
): Promise<IslemListeYaniti> {
  const parametreler = new URLSearchParams()

  if (suzgecler.baslangic) {
    parametreler.set('baslangic', suzgecler.baslangic)
  }
  if (suzgecler.bitis) {
    parametreler.set('bitis', suzgecler.bitis)
  }
  if (suzgecler.hesapId !== undefined) {
    parametreler.set('hesapId', String(suzgecler.hesapId))
  }
  if (suzgecler.kategoriId !== undefined) {
    parametreler.set('kategoriId', String(suzgecler.kategoriId))
  }
  if (suzgecler.tur) {
    parametreler.set('tur', suzgecler.tur)
  }
  if (suzgecler.sayfa !== undefined) {
    parametreler.set('sayfa', String(suzgecler.sayfa))
  }
  if (suzgecler.boyut !== undefined) {
    parametreler.set('boyut', String(suzgecler.boyut))
  }

  const sorgu = parametreler.toString()
  const yol = sorgu ? `/islemler?${sorgu}` : '/islemler'
  return istekGonder<IslemListeYaniti>(yol, {
    method: 'GET',
    belirtec,
  })
}

export function islemGetir(belirtec: string, islemId: number): Promise<Islem> {
  return istekGonder<Islem>(`/islemler/${islemId}`, {
    method: 'GET',
    belirtec,
  })
}

export function islemOlustur(
  belirtec: string,
  veri: IslemGirdisi,
): Promise<Islem> {
  return istekGonder<Islem>('/islemler', {
    method: 'POST',
    belirtec,
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(veri),
  })
}

export function islemGuncelle(
  belirtec: string,
  islemId: number,
  veri: IslemGirdisi,
): Promise<Islem> {
  return istekGonder<Islem>(`/islemler/${islemId}`, {
    method: 'PUT',
    belirtec,
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(veri),
  })
}

export function islemSil(belirtec: string, islemId: number): Promise<void> {
  return istekGonder<void>(`/islemler/${islemId}`, {
    method: 'DELETE',
    belirtec,
  })
}
