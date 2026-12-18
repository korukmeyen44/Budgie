const hamApiTabani = import.meta.env.VITE_API_URL as string | undefined
export const API_TABANI = (hamApiTabani?.trim() || 'http://localhost:8000').replace(/\/+$/, '')

export class ApiHatasi extends Error {
  durum: number
  ayrinti: string

  constructor(durum: number, ayrinti: string) {
    super(ayrinti)
    this.name = 'ApiHatasi'
    this.durum = durum
    this.ayrinti = ayrinti
  }
}

interface IstekSecenekleri extends Omit<RequestInit, 'headers'> {
  belirtec?: string | null
  headers?: Record<string, string>
}

interface DogrulamaOgesi {
  msg?: unknown
}

export function hataMesajiniCoz(govde: unknown, varsayilan: string): string {
  if (typeof govde !== 'object' || govde === null || !('detail' in govde)) {
    return varsayilan
  }

  const ayrinti = (govde as { detail: unknown }).detail
  if (typeof ayrinti === 'string' && ayrinti.trim()) {
    return ayrinti
  }

  if (Array.isArray(ayrinti) && ayrinti.length > 0) {
    const mesajlar = ayrinti
      .map((oge) => {
        if (typeof oge === 'object' && oge !== null && 'msg' in oge) {
          const msg = (oge as DogrulamaOgesi).msg
          return typeof msg === 'string' ? msg.replace(/^Value error,\s*/i, '') : ''
        }
        return ''
      })
      .filter(Boolean)

    if (mesajlar.length > 0) {
      return mesajlar.join(' ')
    }
  }

  return varsayilan
}

export async function istekGonder<T>(
  yol: string,
  secenekler: IstekSecenekleri = {},
): Promise<T> {
  const { belirtec, headers = {}, ...kalan } = secenekler
  const basliklar: Record<string, string> = { ...headers }

  if (belirtec) {
    basliklar.Authorization = `Bearer ${belirtec}`
  }

  let yanit: Response
  try {
    yanit = await fetch(`${API_TABANI}${yol}`, {
      ...kalan,
      headers: basliklar,
    })
  } catch {
    throw new ApiHatasi(
      0,
      'Sunucuya bağlanılamadı. Arka uç servisinin çalıştığından emin olun.',
    )
  }

  if (yanit.status === 204) {
    return undefined as T
  }

  const icerikTuru = yanit.headers.get('content-type') ?? ''
  let govde: unknown = null
  if (icerikTuru.includes('application/json')) {
    try {
      govde = await yanit.json()
    } catch {
      govde = null
    }
  }

  if (!yanit.ok) {
    const varsayilanMesaj = `İstek başarısız oldu (${yanit.status}).`
    throw new ApiHatasi(yanit.status, hataMesajiniCoz(govde, varsayilanMesaj))
  }

  return govde as T
}
