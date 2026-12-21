import type {
  McpAnahtari,
  McpAnahtariOlusturGirdisi,
  YeniMcpAnahtariCiktisi,
} from '../tipler/mcp'
import { istekGonder } from './istemci'

export function mcpAnahtarlariniListele(belirtec: string): Promise<McpAnahtari[]> {
  return istekGonder<McpAnahtari[]>('/auth/mcp-anahtarlari', {
    method: 'GET',
    belirtec,
  })
}

export function mcpAnahtariOlustur(
  belirtec: string,
  veri: McpAnahtariOlusturGirdisi,
): Promise<YeniMcpAnahtariCiktisi> {
  return istekGonder<YeniMcpAnahtariCiktisi>('/auth/mcp-anahtarlari', {
    method: 'POST',
    belirtec,
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(veri),
  })
}

export function mcpAnahtariSil(belirtec: string, anahtarId: number): Promise<void> {
  return istekGonder<void>(`/auth/mcp-anahtarlari/${anahtarId}`, {
    method: 'DELETE',
    belirtec,
  })
}
