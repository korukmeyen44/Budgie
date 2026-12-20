import type { IzOzeti } from '../tipler/asistan'

interface AnalizIziPaneliProps {
  izOzeti: IzOzeti
}

const ROTA_ETIKETLERI: Record<string, string> = {
  kapsam_disi: 'Kapsam dışı',
  hizli_sorgu: 'Hızlı sorgu',
  derin_analiz: 'Derin analiz',
  eylem: 'Eylem taslağı',
}

function sureSaniyeBicimle(sureMs: number): string {
  const saniye = Math.max(0, sureMs) / 1000
  return `${saniye.toLocaleString('tr-TR', {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  })} sn`
}

function dogrulayiciDurumu(izOzeti: IzOzeti): string {
  if (!izOzeti.dogrulamaOnayli) {
    return izOzeti.duzeltmeYapildi ? 'Düzeltme sonrası uyarı' : 'Uyarı'
  }
  if (izOzeti.duzeltmeYapildi) {
    return 'Düzeltilip onaylandı'
  }
  return 'Onaylandı'
}

export function AnalizIziPaneli({ izOzeti }: AnalizIziPaneliProps) {
  const ajanSayisi = izOzeti.ajanlar.length
  const aracSayisi = izOzeti.araclar.length
  const rotaEtiketi = ROTA_ETIKETLERI[izOzeti.rota] ?? izOzeti.rota

  return (
    <details className="analiz-izi-paneli">
      <summary className="analiz-izi-ozet">
        Analiz İzi ({ajanSayisi} ajan · {sureSaniyeBicimle(izOzeti.sureMs)} ·{' '}
        {aracSayisi} araç çağrısı)
      </summary>

      <div className="analiz-izi-icerik">
        <dl className="analiz-izi-meta">
          <div>
            <dt>Rota</dt>
            <dd>
              {rotaEtiketi}
              {ROTA_ETIKETLERI[izOzeti.rota] ? ` (${izOzeti.rota})` : ''}
            </dd>
          </div>
          <div>
            <dt>Doğrulayıcı</dt>
            <dd>{dogrulayiciDurumu(izOzeti)}</dd>
          </div>
          <div>
            <dt>Token toplamı</dt>
            <dd>
              {izOzeti.tokenToplam !== null
                ? izOzeti.tokenToplam.toLocaleString('tr-TR')
                : 'Ölçülmedi'}
            </dd>
          </div>
        </dl>

        {izOzeti.dogrulamaNotu && (
          <p className="analiz-izi-not">{izOzeti.dogrulamaNotu}</p>
        )}

        {izOzeti.adimlar.length > 0 && (
          <ol className="analiz-izi-adimlar">
            {izOzeti.adimlar.map((adim, sira) => (
              <li key={`${adim.dugum}-${sira}`} className="analiz-izi-adim">
                <div className="analiz-izi-adim-ust">
                  <strong>{adim.dugum}</strong>
                  <span className="analiz-izi-sure">
                    {sureSaniyeBicimle(adim.sureMs)}
                  </span>
                </div>
                <div className="analiz-izi-adim-alt">
                  {adim.model && <span>Model: {adim.model}</span>}
                  {adim.araclar.length > 0 && (
                    <span>Araçlar: {adim.araclar.join(', ')}</span>
                  )}
                  {adim.notBilgisi && <span>Not: {adim.notBilgisi}</span>}
                </div>
              </li>
            ))}
          </ol>
        )}
      </div>
    </details>
  )
}
