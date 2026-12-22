import { useMemo } from 'react'
import { Link, useNavigate } from 'react-router'
import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from 'recharts'
import type { KategoriHarcama } from '../../tipler/rapor'
import { kurustanTlBicimle } from '../../yardimcilar/para'

const DILIM_RENKLERI = [
  '#1f6f50',
  '#2f8f6b',
  '#d97706',
  '#2563eb',
  '#b42318',
  '#7c3aed',
  '#64748b',
]

const AZAMI_GORUNUR_KATEGORI = 6

interface DilimVerisi {
  kategoriId: number | null
  ad: string
  tutarKurus: number
  islemSayisi: number
  payYuzde: number
  renk: string
}

interface KategoriDagilimGrafigiProps {
  kategoriHarcamalari: KategoriHarcama[]
  toplamGiderKurus: number
  aySinirlari: { baslangic: string; bitis: string }
  ayEtiketi: string
}

interface DonutIpucuProps {
  active?: boolean
  payload?: ReadonlyArray<{ payload: DilimVerisi }>
}

function DonutIpucu({ active, payload }: DonutIpucuProps) {
  if (!active || !payload || payload.length === 0) {
    return null
  }
  const kalem = payload[0].payload
  return (
    <div className="grafik-ipucu">
      <strong>{kalem.ad}</strong>
      <div>{kurustanTlBicimle(kalem.tutarKurus)}</div>
      <div className="grafik-ipucu-alt">
        %{kalem.payYuzde} · {kalem.islemSayisi} işlem
      </div>
    </div>
  )
}

export function KategoriDagilimGrafigi({
  kategoriHarcamalari,
  toplamGiderKurus,
  aySinirlari,
  ayEtiketi,
}: KategoriDagilimGrafigiProps) {
  const navigate = useNavigate()

  const dilimler = useMemo<DilimVerisi[]>(() => {
    if (kategoriHarcamalari.length === 0) {
      return []
    }
    const ilkler = kategoriHarcamalari.slice(0, AZAMI_GORUNUR_KATEGORI)
    const kalanlar = kategoriHarcamalari.slice(AZAMI_GORUNUR_KATEGORI)

    const sonuc: DilimVerisi[] = ilkler.map((kalem, indeks) => ({
      kategoriId: kalem.kategoriId,
      ad: kalem.kategoriAd,
      tutarKurus: kalem.toplamKurus,
      islemSayisi: kalem.islemSayisi,
      payYuzde:
        toplamGiderKurus > 0
          ? Math.round((kalem.toplamKurus / toplamGiderKurus) * 100)
          : 0,
      renk: DILIM_RENKLERI[indeks % (DILIM_RENKLERI.length - 1)],
    }))

    if (kalanlar.length > 0) {
      const digerTutar = kalanlar.reduce((t, k) => t + k.toplamKurus, 0)
      const digerAdet = kalanlar.reduce((t, k) => t + k.islemSayisi, 0)
      sonuc.push({
        kategoriId: null,
        ad: `Diğer (${kalanlar.length})`,
        tutarKurus: digerTutar,
        islemSayisi: digerAdet,
        payYuzde:
          toplamGiderKurus > 0
            ? Math.round((digerTutar / toplamGiderKurus) * 100)
            : 0,
        renk: DILIM_RENKLERI[DILIM_RENKLERI.length - 1],
      })
    }

    return sonuc
  }, [kategoriHarcamalari, toplamGiderKurus])

  function kategoriBaglantisi(kategoriId: number): string {
    return `/islemler?baslangic=${aySinirlari.baslangic}&bitis=${aySinirlari.bitis}&kategoriId=${kategoriId}&tur=gider`
  }

  return (
    <article className="kart grafik-karti" aria-labelledby="donut-grafik-basligi">
      <div className="alan-baslik-satir">
        <div>
          <h2 id="donut-grafik-basligi">Harcama dağılımı</h2>
          <p className="grafik-alt-baslik">{ayEtiketi} kategori payları</p>
        </div>
      </div>

      {dilimler.length === 0 ? (
        <div className="grafik-bos">
          <p>{ayEtiketi} için gider kaydı bulunmuyor.</p>
          <Link to="/islemler/yeni" className="dugme ikincil kucuk">
            Gider ekle
          </Link>
        </div>
      ) : (
        <div className="donut-yerlesim">
          <div className="donut-grafik-alani">
            <ResponsiveContainer width="100%" height={220}>
              <PieChart>
                <Pie
                  data={dilimler}
                  dataKey="tutarKurus"
                  nameKey="ad"
                  cx="50%"
                  cy="50%"
                  innerRadius={60}
                  outerRadius={88}
                  paddingAngle={2}
                  strokeWidth={0}
                  onClick={(_veri, indeks) => {
                    const secili = dilimler[indeks]
                    if (secili && secili.kategoriId !== null) {
                      void navigate(kategoriBaglantisi(secili.kategoriId))
                    }
                  }}
                >
                  {dilimler.map((dilim) => (
                    <Cell
                      key={dilim.ad}
                      fill={dilim.renk}
                      style={{
                        cursor: dilim.kategoriId !== null ? 'pointer' : 'default',
                      }}
                    />
                  ))}
                </Pie>
                <Tooltip content={<DonutIpucu />} />
              </PieChart>
            </ResponsiveContainer>
            <div className="donut-merkez" aria-hidden="true">
              <span className="donut-merkez-etiket">Toplam gider</span>
              <strong className="donut-merkez-deger">
                {kurustanTlBicimle(toplamGiderKurus)}
              </strong>
            </div>
          </div>

          <ul className="donut-lejant">
            {dilimler.map((dilim) => (
              <li key={dilim.ad} className="donut-lejant-satir">
                <span
                  className="donut-renk-nokta"
                  style={{ backgroundColor: dilim.renk }}
                  aria-hidden="true"
                />
                <div className="donut-lejant-bilgi">
                  {dilim.kategoriId !== null ? (
                    <Link
                      to={kategoriBaglantisi(dilim.kategoriId)}
                      className="donut-lejant-ad"
                    >
                      {dilim.ad}
                    </Link>
                  ) : (
                    <span className="donut-lejant-ad">{dilim.ad}</span>
                  )}
                  <span className="donut-lejant-yuzde">%{dilim.payYuzde}</span>
                </div>
                <strong className="donut-lejant-tutar">
                  {kurustanTlBicimle(dilim.tutarKurus)}
                </strong>
              </li>
            ))}
          </ul>
        </div>
      )}
    </article>
  )
}
