import type {
  Islem,
  IslemEslesmeGirdisi,
  IslemGirdisi,
  IslemListeYaniti,
  IslemSuzgecleri,
} from '../tipler/islem'
import { API_TABANI, ApiHatasi, hataMesajiniCoz, istekGonder } from './istemci'

function suzgecSorgusuOlustur(suzgecler: IslemSuzgecleri = {}): string {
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
  if (suzgecler.eslendi !== undefined) {
    parametreler.set('eslendi', String(suzgecler.eslendi))
  }
  if (suzgecler.sayfa !== undefined) {
    parametreler.set('sayfa', String(suzgecler.sayfa))
  }
  if (suzgecler.boyut !== undefined) {
    parametreler.set('boyut', String(suzgecler.boyut))
  }

  return parametreler.toString()
}

export function islemleriGetir(
  belirtec: string,
  suzgecler: IslemSuzgecleri = {},
): Promise<IslemListeYaniti> {
  const sorgu = suzgecSorgusuOlustur(suzgecler)
  const yol = sorgu ? `/islemler?${sorgu}` : '/islemler'
  return istekGonder<IslemListeYaniti>(yol, {
    method: 'GET',
    belirtec,
  })
}

export async function islemleriCsvIndir(
  belirtec: string,
  suzgecler: Omit<IslemSuzgecleri, 'sayfa' | 'boyut'> = {},
): Promise<Blob> {
  const sorgu = suzgecSorgusuOlustur(suzgecler)
  const yol = sorgu ? `/islemler/disa-aktar?${sorgu}` : '/islemler/disa-aktar'

  let yanit: Response
  try {
    yanit = await fetch(`${API_TABANI}${yol}`, {
      method: 'GET',
      headers: {
        Authorization: `Bearer ${belirtec}`,
      },
    })
  } catch {
    throw new ApiHatasi(
      0,
      'Sunucuya bağlanılamadı. Arka uç servisinin çalıştığından emin olun.',
    )
  }

  if (!yanit.ok) {
    let govde: unknown = null
    if ((yanit.headers.get('content-type') ?? '').includes('application/json')) {
      try {
        govde = await yanit.json()
      } catch {
        govde = null
      }
    }
    throw new ApiHatasi(
      yanit.status,
      hataMesajiniCoz(govde, `CSV dışa aktarma başarısız oldu (${yanit.status}).`),
    )
  }

  return yanit.blob()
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

export function islemEslesmeGuncelle(
  belirtec: string,
  islemId: number,
  veri: IslemEslesmeGirdisi,
): Promise<Islem> {
  return istekGonder<Islem>(`/islemler/${islemId}/eslesme`, {
    method: 'PATCH',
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
