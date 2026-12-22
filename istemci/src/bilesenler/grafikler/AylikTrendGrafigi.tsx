import { useMemo } from 'react'
import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import type { AylikTrendNoktasi } from '../../tipler/rapor'
import { kurustanKisaTlBicimle, kurustanTlBicimle } from '../../yardimcilar/para'
import { ayEtiketiBicimle, kisaAyEtiketiBicimle } from '../../yardimcilar/tarih'

interface AylikTrendGrafigiProps {
  aylikTrend: AylikTrendNoktasi[]
}

interface TrendSatiri extends AylikTrendNoktasi {
  kisaEtiket: string
  tamEtiket: string
}

interface TrendIpucuProps {
  active?: boolean
  payload?: ReadonlyArray<{ payload: TrendSatiri }>
}

function TrendIpucu({ active, payload }: TrendIpucuProps) {
  if (!active || !payload || payload.length === 0) {
    return null
  }
  const satir = payload[0].payload
  return (
    <div className="grafik-ipucu">
      <strong>{satir.tamEtiket}</strong>
      <div className="tutar-gelir">
        Gelir: +{kurustanTlBicimle(satir.toplamGelirKurus)}
      </div>
      <div className="tutar-gider">
        Gider: -{kurustanTlBicimle(satir.toplamGiderKurus)}
      </div>
      <div className="grafik-ipucu-alt">
        Net: {satir.netKurus > 0 ? '+' : ''}
        {kurustanTlBicimle(satir.netKurus)}
      </div>
    </div>
  )
}

export function AylikTrendGrafigi({ aylikTrend }: AylikTrendGrafigiProps) {
  const veriler = useMemo<TrendSatiri[]>(
    () =>
      aylikTrend.map((nokta) => ({
        ...nokta,
        kisaEtiket: kisaAyEtiketiBicimle(nokta.ay),
        tamEtiket: ayEtiketiBicimle(nokta.ay),
      })),
    [aylikTrend],
  )

  const veriVar = useMemo(
    () =>
      veriler.some(
        (v) => v.toplamGelirKurus > 0 || v.toplamGiderKurus > 0,
      ),
    [veriler],
  )

  return (
    <article
      className="kart grafik-karti"
      aria-labelledby="aylik-trend-basligi"
    >
      <div className="alan-baslik-satir">
        <div>
          <h2 id="aylik-trend-basligi">Son {aylikTrend.length} ay gelir, gider ve net akış</h2>
          <p className="grafik-alt-baslik">
            Seçili aya kadar aylık nakit akışı ve net tasarruf eğilimi
          </p>
        </div>
      </div>

      {!veriVar ? (
        <div className="grafik-bos">
          <p>Son {aylikTrend.length} ay içinde kayıtlı gelir veya gider bulunmuyor.</p>
        </div>
      ) : (
        <div className="grafik-kapsayici">
          <ResponsiveContainer width="100%" height={270}>
            <ComposedChart
              data={veriler}
              margin={{ top: 10, right: 16, left: 4, bottom: 4 }}
            >
              <CartesianGrid strokeDasharray="3 3" stroke="#e4eae6" vertical={false} />
              <XAxis
                dataKey="kisaEtiket"
                tick={{ fontSize: 12, fill: '#4f6058' }}
                axisLine={{ stroke: '#d5ddd7' }}
                tickLine={false}
              />
              <YAxis
                tickFormatter={(deger: number) => kurustanKisaTlBicimle(deger)}
                tick={{ fontSize: 12, fill: '#4f6058' }}
                axisLine={false}
                tickLine={false}
                width={64}
              />
              <Tooltip content={<TrendIpucu />} />
              <Legend wrapperStyle={{ fontSize: '0.85rem' }} />
              <ReferenceLine y={0} stroke="#b6c4bc" />
              <Bar
                dataKey="toplamGelirKurus"
                name="Gelir"
                fill="#1f6f50"
                radius={[4, 4, 0, 0]}
                maxBarSize={28}
              />
              <Bar
                dataKey="toplamGiderKurus"
                name="Gider"
                fill="#c2410c"
                radius={[4, 4, 0, 0]}
                maxBarSize={28}
              />
              <Line
                type="monotone"
                dataKey="netKurus"
                name="Net tutar"
                stroke="#1d4ed8"
                strokeWidth={2.5}
                dot={{ r: 3.5, fill: '#1d4ed8' }}
                activeDot={{ r: 5 }}
              />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      )}
    </article>
  )
}
