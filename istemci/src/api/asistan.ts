import type {
  EylemKararYaniti,
  OturumDetay,
  OturumOzeti,
  SseOlayi,
} from '../tipler/asistan'
import { API_TABANI, ApiHatasi, hataMesajiniCoz, istekGonder } from './istemci'

export function oturumlariGetir(belirtec: string): Promise<OturumOzeti[]> {
  return istekGonder<OturumOzeti[]>('/asistan/oturumlar', {
    method: 'GET',
    belirtec,
  })
}

export function oturumOlustur(
  belirtec: string,
  baslik?: string,
): Promise<OturumOzeti> {
  const govde = baslik && baslik.trim() ? { baslik: baslik.trim() } : {}
  return istekGonder<OturumOzeti>('/asistan/oturumlar', {
    method: 'POST',
    belirtec,
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(govde),
  })
}

export function oturumDetayGetir(
  belirtec: string,
  oturumId: string,
): Promise<OturumDetay> {
  return istekGonder<OturumDetay>(
    `/asistan/oturumlar/${encodeURIComponent(oturumId)}`,
    {
      method: 'GET',
      belirtec,
    },
  )
}

export function oturumSil(belirtec: string, oturumId: string): Promise<void> {
  return istekGonder<void>(
    `/asistan/oturumlar/${encodeURIComponent(oturumId)}`,
    {
      method: 'DELETE',
      belirtec,
    },
  )
}

export function eylemKarariGonder(
  belirtec: string,
  oturumId: string,
  karar: 'onayla' | 'reddet',
): Promise<EylemKararYaniti> {
  return istekGonder<EylemKararYaniti>(
    `/asistan/oturumlar/${encodeURIComponent(oturumId)}/eylem-karari`,
    {
      method: 'POST',
      belirtec,
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({ karar }),
    },
  )
}

const BILINEN_SSE_TURLERI = new Set<SseOlayi['tur']>([
  'durum',
  'arac',
  'metin',
  'eylem_onayi',
  'tamamlandi',
  'hata',
])

function sseBlogunuAyristir(blok: string): SseOlayi | null {
  let olayTuru = ''
  const veriSatirlari: string[] = []

  for (const hamSatir of blok.split('\n')) {
    const satir = hamSatir.endsWith('\r') ? hamSatir.slice(0, -1) : hamSatir
    if (!satir || satir.startsWith(':')) {
      continue
    }

    const ayiriciKonumu = satir.indexOf(':')
    const alan = ayiriciKonumu === -1 ? satir : satir.slice(0, ayiriciKonumu)
    let deger = ayiriciKonumu === -1 ? '' : satir.slice(ayiriciKonumu + 1)
    if (deger.startsWith(' ')) {
      deger = deger.slice(1)
    }

    if (alan === 'event') {
      olayTuru = deger.trim()
    } else if (alan === 'data') {
      veriSatirlari.push(deger)
    }
  }

  if (!olayTuru || veriSatirlari.length === 0) {
    return null
  }

  if (!BILINEN_SSE_TURLERI.has(olayTuru as SseOlayi['tur'])) {
    return null
  }

  const hamVeri = veriSatirlari.join('\n')
  try {
    const veri: unknown = JSON.parse(hamVeri)
    return {
      tur: olayTuru,
      veri,
    } as SseOlayi
  } catch {
    return {
      tur: 'hata',
      veri: {
        kod: 'ayristirma_hatasi',
        mesaj: 'Sunucudan gelen akış verisi okunamadı.',
      },
    }
  }
}

export async function mesajGonderSSE(
  belirtec: string,
  oturumId: string,
  mesaj: string,
  onOlay: (olay: SseOlayi) => void,
  signal?: AbortSignal,
  onAkisBasladi?: () => void,
): Promise<void> {
  let yanit: Response
  try {
    yanit = await fetch(
      `${API_TABANI}/asistan/oturumlar/${encodeURIComponent(oturumId)}/mesajlar`,
      {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Accept: 'text/event-stream',
          Authorization: `Bearer ${belirtec}`,
        },
        body: JSON.stringify({ mesaj }),
        signal,
      },
    )
  } catch (yakalanan) {
    if (yakalanan instanceof DOMException && yakalanan.name === 'AbortError') {
      throw yakalanan
    }
    throw new ApiHatasi(
      0,
      'Sunucuya bağlanılamadı. Arka uç servisinin çalıştığından emin olun.',
    )
  }

  if (!yanit.ok) {
    const icerikTuru = yanit.headers.get('content-type') ?? ''
    let govde: unknown = null
    if (icerikTuru.includes('application/json')) {
      try {
        govde = await yanit.json()
      } catch {
        govde = null
      }
    }

    const varsayilanMesaj = `Asistan isteği başarısız oldu (${yanit.status}).`
    let ayrinti = hataMesajiniCoz(govde, varsayilanMesaj)

    if (yanit.status === 429) {
      const tekrarSure = yanit.headers.get('Retry-After')?.trim()
      if (tekrarSure && /^\d+$/.test(tekrarSure) && Number(tekrarSure) > 0) {
        ayrinti = `${ayrinti} (${tekrarSure} sn sonra tekrar deneyin.)`
      }
    }

    throw new ApiHatasi(yanit.status, ayrinti)
  }

  onAkisBasladi?.()

  if (!yanit.body) {
    throw new ApiHatasi(0, 'Asistan yanıt akışı başlatılamadı.')
  }

  const okuyucu = yanit.body.getReader()
  const cozu = new TextDecoder('utf-8')
  let tampon = ''

  try {
    while (true) {
      const { value, done } = await okuyucu.read()
      if (done) {
        tampon = (tampon + cozu.decode()).replace(/\r\n/g, '\n')
        break
      }

      tampon = (tampon + cozu.decode(value, { stream: true })).replace(
        /\r\n/g,
        '\n',
      )

      let sinir = tampon.indexOf('\n\n')
      while (sinir !== -1) {
        const blok = tampon.slice(0, sinir)
        tampon = tampon.slice(sinir + 2)
        const olay = sseBlogunuAyristir(blok)
        if (olay !== null) {
          onOlay(olay)
        }
        sinir = tampon.indexOf('\n\n')
      }
    }

    const kalan = tampon.replace(/\r\n/g, '\n').trim()
    if (kalan) {
      const olay = sseBlogunuAyristir(kalan)
      if (olay !== null) {
        onOlay(olay)
      }
    }
  } finally {
    okuyucu.releaseLock()
  }
}
