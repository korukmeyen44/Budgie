import type { EylemDurumu, EylemTaslagi, EylemTuru } from '../tipler/asistan'

interface EylemOnayKartiProps {
  eylemTaslagi: EylemTaslagi
  eylemDurumu: EylemDurumu
  gonderiliyor?: boolean
  onKarar?: (karar: 'onayla' | 'reddet') => void
}

const EYLEM_TURU_ETIKETLERI: Record<EylemTuru, string> = {
  islem_olustur: 'İşlem Ekleme',
  butce_olustur: 'Bütçe Oluşturma',
  butce_guncelle: 'Bütçe Güncelleme',
  tekrarlayan_olustur: 'Tekrarlayan Kural',
}

const DURUM_ROZET_BILGISI: Record<
  Exclude<EylemDurumu, 'yok'>,
  { etiket: string; sinifAdi: string }
> = {
  onay_bekliyor: {
    etiket: 'Onay bekliyor',
    sinifAdi: 'asistan-durum-rozeti durum-bekliyor',
  },
  onaylandi: {
    etiket: 'Onaylandı',
    sinifAdi: 'asistan-durum-rozeti durum-onaylandi',
  },
  reddedildi: {
    etiket: 'Reddedildi',
    sinifAdi: 'asistan-durum-rozeti durum-reddedildi',
  },
  hata: {
    etiket: 'Hata',
    sinifAdi: 'asistan-durum-rozeti durum-hata',
  },
}

export function EylemOnayKarti({
  eylemTaslagi,
  eylemDurumu,
  gonderiliyor = false,
  onKarar,
}: EylemOnayKartiProps) {
  const alanlar = Object.entries(eylemTaslagi.gosterimAlanlari)
  const turEtiketi = EYLEM_TURU_ETIKETLERI[eylemTaslagi.eylemTuru]
  const rozet = eylemDurumu === 'yok' ? null : DURUM_ROZET_BILGISI[eylemDurumu]

  return (
    <section
      className={`eylem-onay-karti durum-kart-${eylemDurumu}`}
      aria-label={
        eylemDurumu === 'onay_bekliyor' ? 'Onay bekleyen eylem' : 'Eylem özeti'
      }
    >
      <header className="eylem-onay-ust">
        <div className="eylem-onay-baslik-grubu">
          <span className="kucuk-etiket">
            {eylemDurumu === 'onay_bekliyor' ? 'Onay Bekleyen Eylem' : 'Eylem Kaydı'}
          </span>
          <span className="tur-rozeti eylem-tur-etiketi">{turEtiketi}</span>
        </div>
        {rozet && <span className={rozet.sinifAdi}>{rozet.etiket}</span>}
      </header>

      <p className="eylem-onay-ozet">{eylemTaslagi.ozet}</p>

      {alanlar.length > 0 && (
        <div className="tablo-sarici eylem-alan-sarici">
          <table className="eylem-alan-tablosu">
            <tbody>
              {alanlar.map(([etiket, deger]) => (
                <tr key={etiket}>
                  <th scope="row">{etiket}</th>
                  <td>{deger}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {eylemDurumu === 'onay_bekliyor' && onKarar && (
        <div className="eylem-onay-dugmeler">
          <button
            type="button"
            className="dugme ikincil kucuk"
            onClick={() => onKarar('reddet')}
            disabled={gonderiliyor}
          >
            {gonderiliyor ? 'İşleniyor...' : 'Reddet'}
          </button>
          <button
            type="button"
            className="dugme birincil kucuk"
            onClick={() => onKarar('onayla')}
            disabled={gonderiliyor}
          >
            {gonderiliyor ? 'İşleniyor...' : 'Onayla'}
          </button>
        </div>
      )}
    </section>
  )
}
