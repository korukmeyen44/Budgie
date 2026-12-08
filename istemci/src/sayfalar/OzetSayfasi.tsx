import { useOturum } from '../kancalar/useOturum'

export function OzetSayfasi() {
  const { kullanici } = useOturum()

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
          <h2>Oturum durumu</h2>
          <p>
            Aktif oturumunuz doğrulandı. Sayfayı yenileseniz bile çıkış yapmadığınız
            sürece oturumunuz korunur.
          </p>
          <dl className="bilgi-listesi">
            <div>
              <dt>Kullanıcı adı</dt>
              <dd>{kullanici?.kullaniciAdi}</dd>
            </div>
            <div>
              <dt>Rol</dt>
              <dd>{kullanici?.rol === 'yonetici' ? 'Yönetici' : 'Kullanıcı'}</dd>
            </div>
          </dl>
        </article>

        <article className="kart bos-durum">
          <h2>Sonraki adımlar hazırlanıyor</h2>
          <p>
            Henüz kayıtlı hesap, işlem veya aylık bütçe sınırı bulunmuyor. Bir sonraki
            geliştirme adımlarında buradan hesaplarınızı tanımlayabilecek, banka
            dökümü yükleyebilecek ve aylık bütçe doluluğunu izleyebileceksiniz.
          </p>
        </article>
      </div>
    </section>
  )
}
