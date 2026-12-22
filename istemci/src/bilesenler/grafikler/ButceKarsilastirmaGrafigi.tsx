import { Link } from 'react-router'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import type { ButceDurumu } from '../../tipler/butce'
import { kurustanKisaTlBicimle, kurustanTlBicimle } from '../../yardimcilar/para'

interface ButceKarsilastirmaGrafigiProps {
  butceDurumlari: ButceDurumu[]
  aktifAy: string
  ayEtiketi: string
}

interface ButceIpucuProps {
  active?: boolean
  payload?: ReadonlyArray<{ payload: ButceDurumu }>
}

function durumRengi(durum: ButceDurumu['durum']): string {
  if (durum === 'asim') {
    return '#b42318'
  }
  if (durum === 'uyari') {
    return '#d97706'
  }
  return '#1f6f50'
}

function ButceIpucu({ active, payload }: ButceIpucuProps) {
  if (!active || !payload || payload.length === 0) {
    return null
  }
  const kalem = payload[0].payload
  return (
    <div className="grafik-ipucu">
      <strong>{kalem.kategoriAd}</strong>
      <div>Bütçe sınırı: {kurustanTlBicimle(kalem.sinirKurus)}</div>
      <div>Harcanan: {kurustanTlBicimle(kalem.harcananKurus)}</div>
      <div className="grafik-ipucu-alt">
        Doluluk: %{kalem.dolulukYuzdesi} ·{' '}
        {kalem.kalanKurus >= 0
          ? `Kalan: ${kurustanTlBicimle(kalem.kalanKurus)}`
          : `Aşım: ${kurustanTlBicimle(Math.abs(kalem.kalanKurus))}`}
      </div>
    </div>
  )
}

export function ButceKarsilastirmaGrafigi({
  butceDurumlari,
  aktifAy,
  ayEtiketi,
}: ButceKarsilastirmaGrafigiProps) {
  const yukseklik = Math.max(220, butceDurumlari.length * 46 + 44)

  return (
    <article
      className="kart grafik-karti"
      aria-labelledby="butce-grafik-basligi"
    >
      <div className="alan-baslik-satir">
        <div>
          <h2 id="butce-grafik-basligi">Bütçe vs. gerçekleşen</h2>
          <p className="grafik-alt-baslik">{ayEtiketi} kategori karşılaştırması</p>
        </div>
        <Link to={`/butceler?ay=${aktifAy}`} className="baglanti-dugme">
          Bütçeler
        </Link>
      </div>

      {butceDurumlari.length === 0 ? (
        <div className="grafik-bos">
          <p>{ayEtiketi} için tanımlı bütçe sınırı yok.</p>
          <Link to={`/butceler?ay=${aktifAy}`} className="dugme ikincil kucuk">
            Bütçe tanımla
          </Link>
        </div>
      ) : (
        <div className="grafik-kapsayici">
          <ResponsiveContainer width="100%" height={yukseklik}>
            <BarChart
              data={butceDurumlari}
              layout="vertical"
              margin={{ top: 8, right: 16, left: 4, bottom: 4 }}
              barGap={4}
            >
              <CartesianGrid strokeDasharray="3 3" stroke="#e4eae6" horizontal={false} />
              <XAxis
                type="number"
                tickFormatter={(deger: number) => kurustanKisaTlBicimle(deger)}
                tick={{ fontSize: 12, fill: '#4f6058' }}
                axisLine={{ stroke: '#d5ddd7' }}
                tickLine={false}
              />
              <YAxis
                type="category"
                dataKey="kategoriAd"
                width={92}
                tick={{ fontSize: 12, fill: '#18241f' }}
                axisLine={false}
                tickLine={false}
              />
              <Tooltip content={<ButceIpucu />} />
              <Legend wrapperStyle={{ fontSize: '0.85rem' }} />
              <Bar
                dataKey="sinirKurus"
                name="Bütçe sınırı"
                fill="#cbd8d0"
                radius={[0, 4, 4, 0]}
                barSize={12}
              />
              <Bar
                dataKey="harcananKurus"
                name="Harcanan"
                fill="#1f6f50"
                radius={[0, 4, 4, 0]}
                barSize={12}
              >
                {butceDurumlari.map((kalem) => (
                  <Cell key={kalem.butceId} fill={durumRengi(kalem.durum)} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </article>
  )
}
