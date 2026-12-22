import { useMemo } from 'react'
import {
  Area,
  Bar,
  CartesianGrid,
  ComposedChart,
  Legend,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import type { GunlukHarcamaNoktasi } from '../../tipler/rapor'
import { kurustanKisaTlBicimle, kurustanTlBicimle } from '../../yardimcilar/para'
import { isoTarihBicimle } from '../../yardimcilar/tarih'

interface GunlukHarcamaGrafigiProps {
  gunlukHarcamalar: GunlukHarcamaNoktasi[]
  toplamButceSiniriKurus: number
  ayEtiketi: string
}

interface GunlukIpucuProps {
  active?: boolean
  payload?: ReadonlyArray<{ payload: GunlukHarcamaNoktasi }>
}

function GunlukIpucu({ active, payload }: GunlukIpucuProps) {
  if (!active || !payload || payload.length === 0) {
    return null
  }
  const nokta = payload[0].payload
  return (
    <div className="grafik-ipucu">
      <strong>{isoTarihBicimle(nokta.tarih)}</strong>
      <div>Günlük harcama: {kurustanTlBicimle(nokta.giderKurus)}</div>
      <div className="grafik-ipucu-alt">
        Kümülatif toplam: {kurustanTlBicimle(nokta.kumulatifGiderKurus)}
      </div>
    </div>
  )
}

export function GunlukHarcamaGrafigi({
  gunlukHarcamalar,
  toplamButceSiniriKurus,
  ayEtiketi,
}: GunlukHarcamaGrafigiProps) {
  const harcamaVar = useMemo(
    () =>
      gunlukHarcamalar.length > 0 &&
      gunlukHarcamalar[gunlukHarcamalar.length - 1].kumulatifGiderKurus > 0,
    [gunlukHarcamalar],
  )

  return (
    <article
      className="kart grafik-karti"
      aria-labelledby="gunluk-harcama-basligi"
    >
      <div className="alan-baslik-satir">
        <div>
          <h2 id="gunluk-harcama-basligi">Günlük harcama temposu</h2>
          <p className="grafik-alt-baslik">
            {ayEtiketi} günlük giderler ve kümülatif toplam
            {toplamButceSiniriKurus > 0
              ? ` · Toplam bütçe sınırı: ${kurustanTlBicimle(toplamButceSiniriKurus)}`
              : ''}
          </p>
        </div>
      </div>

      {!harcamaVar ? (
        <div className="grafik-bos">
          <p>{ayEtiketi} için günlük harcama grafiği oluşturacak gider kaydı yok.</p>
        </div>
      ) : (
        <div className="grafik-kapsayici">
          <ResponsiveContainer width="100%" height={260}>
            <ComposedChart
              data={gunlukHarcamalar}
              margin={{ top: 10, right: 16, left: 4, bottom: 4 }}
            >
              <CartesianGrid strokeDasharray="3 3" stroke="#e4eae6" vertical={false} />
              <XAxis
                dataKey="gun"
                tick={{ fontSize: 12, fill: '#4f6058' }}
                axisLine={{ stroke: '#d5ddd7' }}
                tickLine={false}
                interval="preserveStartEnd"
              />
              <YAxis
                tickFormatter={(deger: number) => kurustanKisaTlBicimle(deger)}
                tick={{ fontSize: 12, fill: '#4f6058' }}
                axisLine={false}
                tickLine={false}
                width={64}
              />
              <Tooltip content={<GunlukIpucu />} />
              <Legend wrapperStyle={{ fontSize: '0.85rem' }} />
              {toplamButceSiniriKurus > 0 && (
                <ReferenceLine
                  y={toplamButceSiniriKurus}
                  stroke="#b42318"
                  strokeDasharray="5 4"
                  label={{
                    value: 'Bütçe sınırı',
                    position: 'insideTopRight',
                    fill: '#b42318',
                    fontSize: 11,
                  }}
                />
              )}
              <Bar
                dataKey="giderKurus"
                name="Günlük gider"
                fill="#9ec5b5"
                radius={[3, 3, 0, 0]}
                maxBarSize={14}
              />
              <Area
                type="monotone"
                dataKey="kumulatifGiderKurus"
                name="Kümülatif gider"
                stroke="#1f6f50"
                strokeWidth={2.2}
                fill="#1f6f50"
                fillOpacity={0.12}
              />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      )}
    </article>
  )
}
