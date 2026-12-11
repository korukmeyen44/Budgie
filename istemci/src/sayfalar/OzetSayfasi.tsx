import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router'
import { hesaplariGetir } from '../api/hesaplar'
import { ApiHatasi } from '../api/istemci'
import { useOturum } from '../kancalar/useOturum'
import type { Hesap } from '../tipler/hesap'
import { kurustanTlBicimle } from '../yardimcilar/para'

export function OzetSayfasi() {
  const { kullanici, belirtec } = useOturum()
  const [hesaplar, setHesaplar] = useState<Hesap[]>([])
  const [yukleniyor, setYukleniyor] = useState<boolean>(() => Boolean(belirtec))
  const [hata, setHata] = useState<string | null>(null)

  useEffect(() => {
    if (!belirtec) {
      return
    }

    let iptal = false
    hesaplariGetir(belirtec)
      .then((liste) => {
        if (!iptal) {
          setHesaplar(liste)
          setHata(null)
        }
      })
      .catch((yakalanan) => {
        if (iptal) {
          return
        }
        if (yakalanan instanceof ApiHatasi) {
          setHata(yakalanan.ayrinti)
        } else {
          setHata('Hesap özeti yüklenirken hata oluştu.')
        }
      })
      .finally(() => {
        if (!iptal) {
          setYukleniyor(false)
        }
      })

    return () => {
      iptal = true
    }
  }, [belirtec])

  const toplamBakiyeKurus = useMemo(
    () => hesaplar.reduce((toplam, hesap) => toplam + hesap.guncelKurus, 0),
    [hesaplar],
  )

  const bankaProfiliSayisi = useMemo(
    () => hesaplar.filter((hesap) => hesap.tur === 'banka').length,
    [hesaplar],
  )

  return (
    <section className="ozet-alani" aria-labelledby="ozet-basligi">
      <header className="sayfa-basligi">
        <div>
          <p className="kucuk-etiket">Aylık Özet</p>
          <h1 id="ozet-basligi">Hoş geldin, {kullanici?.kullaniciAdi}</h1>
        </div>
      </header>

      <div className="ozet-izgara">
        <article className="kart">
          <h2>Hesap özeti</h2>
          {yukleniyor ? (
            <p role="status">Hesaplarınız yükleniyor...</p>
          ) : hata ? (
            <p className="hata-mesaji" role="alert">
              {hata}
            </p>
          ) : hesaplar.length === 0 ? (
            <p>
              Henüz kayıtlı hesabınız bulunmuyor. İlk hesabınızı veya banka profilinizi
              ekleyerek başlayın.
            </p>
          ) : (
            <dl className="bilgi-listesi">
              <div>
                <dt>Toplam güncel bakiye</dt>
                <dd>{kurustanTlBicimle(toplamBakiyeKurus)}</dd>
              </div>
              <div>
                <dt>Hesap sayısı</dt>
                <dd>{hesaplar.length}</dd>
              </div>
              <div>
                <dt>Banka hesabı profili</dt>
                <dd>{bankaProfiliSayisi}</dd>
              </div>
            </dl>
          )}
          <div className="kart-alt-eylem">
            <Link to="/hesaplar" className="dugme ikincil">
              Hesapları yönet
            </Link>
            <Link to="/islemler" className="dugme ikincil">
              İşlemleri gör
            </Link>
            <Link to="/islemler/yeni" className="dugme birincil">
              Elle işlem ekle
            </Link>
          </div>
        </article>

        <article className="kart bos-durum">
          <h2>Sonraki adımlar hazırlanıyor</h2>
          <p>
            Aylık gelir/gider toplamları ve bütçe doluluk çubukları sonraki
            geliştirme adımında bu ekrana eklenecek.
          </p>
        </article>
      </div>
    </section>
  )
}
