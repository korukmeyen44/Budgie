import type {
  DokumAktarmaYaniti,
  DokumOnizlemeYaniti,
  IceAktarmaOzeti,
} from '../tipler/iceAktarma'
import { istekGonder } from './istemci'

export function dokumleriGetir(
  belirtec: string,
  hesapId: number,
): Promise<IceAktarmaOzeti[]> {
  return istekGonder<IceAktarmaOzeti[]>(`/hesaplar/${hesapId}/dokumler`, {
    method: 'GET',
    belirtec,
  })
}

export function dokumOnizle(
  belirtec: string,
  hesapId: number,
  formVerisi: FormData,
): Promise<DokumOnizlemeYaniti> {
  return istekGonder<DokumOnizlemeYaniti>(`/hesaplar/${hesapId}/dokumler/onizle`, {
    method: 'POST',
    belirtec,
    body: formVerisi,
  })
}

export function dokumAktar(
  belirtec: string,
  hesapId: number,
  formVerisi: FormData,
): Promise<DokumAktarmaYaniti> {
  return istekGonder<DokumAktarmaYaniti>(`/hesaplar/${hesapId}/dokumler`, {
    method: 'POST',
    belirtec,
    body: formVerisi,
  })
}
