import { Link } from 'react-router'
import { butceDolulukHesapla } from '../yardimcilar/butce'
import { kurustanTlBicimle } from '../yardimcilar/para'

interface ButceCubuguProps {
  kategoriAd: string
  harcananKurus: number
  sinirKurus: number
  islemBaglantisi?: string
}

const SEVIYE_ETIKETI = {
  normal: 'Normal',
  uyari: 'Sınıra yakın',
  asim: 'Aşıldı',
} as const

export function ButceCubugu({
  kategoriAd,
  harcananKurus,
  sinirKurus,
  islemBaglantisi,
}: ButceCubuguProps) {
  const { yuzde, gorselGenislik, seviye, kalanKurus } = butceDolulukHesapla(
    harcananKurus,
    sinirKurus,
  )

  return (
    <div className="butce-cubuk-oge">
      <div className="butce-cubuk-ust">
        <div className="butce-cubuk-baslik">
          {islemBaglantisi ? (
            <Link to={islemBaglantisi} className="kategori-harcama-ad">
              {kategoriAd}
            </Link>
          ) : (
            <span className="butce-kategori-ad">{kategoriAd}</span>
          )}
          <span className={`butce-seviye-rozeti seviye-${seviye}`}>
            %{yuzde} · {SEVIYE_ETIKETI[seviye]}
          </span>
        </div>

        <span className="butce-tutar-ozet">
          <strong>{kurustanTlBicimle(harcananKurus)}</strong> /{' '}
          {kurustanTlBicimle(sinirKurus)}
        </span>
      </div>

      <div
        className="butce-cubuk-dis"
        role="progressbar"
        aria-label={`${kategoriAd} bütçe doluluğu %${yuzde}`}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.min(100, yuzde)}
        aria-valuetext={`${kurustanTlBicimle(harcananKurus)} / ${kurustanTlBicimle(sinirKurus)} (%${yuzde})`}
      >
        <div
          className={`butce-cubuk-ic seviye-${seviye}`}
          style={{ width: `${gorselGenislik}%` }}
        />
      </div>

      <p className="butce-kalan-bilgi">
        {kalanKurus >= 0
          ? `Kalan bütçe: ${kurustanTlBicimle(kalanKurus)}`
          : `Bütçe aşımı: ${kurustanTlBicimle(Math.abs(kalanKurus))}`}
      </p>
    </div>
  )
}
