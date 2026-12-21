export interface McpAnahtari {
  id: number
  ad: string
  anahtarOneki: string
  olusturulmaZamani: string
  sonKullanilmaZamani: string | null
  sonGecerlilikZamani: string | null
}

export interface McpAnahtariOlusturGirdisi {
  ad: string
  gecerlilikGunu?: number | null
}

export interface YeniMcpAnahtariCiktisi {
  id: number
  ad: string
  anahtarOneki: string
  anahtar: string
  olusturulmaZamani: string
  sonGecerlilikZamani: string | null
}
