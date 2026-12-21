import { API_TABANI } from '../api/istemci'

export function mcpSunucuAdresiOlustur(): string {
  if (/^https?:\/\//i.test(API_TABANI)) {
    return `${API_TABANI}/mcp`
  }
  if (!API_TABANI) {
    return `${window.location.origin}/mcp`
  }
  const yol = API_TABANI.startsWith('/') ? API_TABANI : `/${API_TABANI}`
  return `${window.location.origin}${yol}/mcp`
}

export function antigravityYapilandirmasiOlustur(hamAnahtar: string): string {
  return JSON.stringify(
    {
      mcpServers: {
        budgie: {
          serverUrl: mcpSunucuAdresiOlustur(),
          headers: {
            Authorization: `Bearer ${hamAnahtar}`,
          },
        },
      },
    },
    null,
    2,
  )
}
