import { useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router'
import { ApiHatasi } from '../api/istemci'
import { hesabimiSil } from '../api/kimlik'
import { McpAnahtarlariKarti } from '../bilesenler/McpAnahtarlariKarti'
import { useOturum } from '../kancalar/useOturum'

export function ProfilSayfasi() {
  const { kullanici, belirtec, cikisYap } = useOturum()
  const yonlendir = useNavigate()

  const [onayAcik, setOnayAcik] = useState(false)
  const [onayMetni, setOnayMetni] = useState('')
  const [siliniyor, setSiliniyor] = useState(false)
  const [hata, setHata] = useState<string | null>(null)

  if (!kullanici) {
    return null
  }

  const onayEslesiyor = onayMetni.trim() === kullanici.kullaniciAdi

  async function silmeyiGonder(olay: FormEvent<HTMLFormElement>) {
    olay.preventDefault()
    if (!belirtec || !onayEslesiyor) {
      return
    }
    setSiliniyor(true)
    setHata(null)
    try {
      await hesabimiSil(belirtec)
      cikisYap()
      void yonlendir('/giris', { replace: true })
    } catch (yakalanan) {
      if (yakalanan instanceof ApiHatasi) {
        setHata(yakalanan.ayrinti)
      } else {
        setHata('Hesap silinirken beklenmeyen bir hata oluştu.')
      }
      setSiliniyor(false)
    }
  }

  return (
    <section className="ozet-alani" aria-labelledby="profil-basligi">
      <header className="sayfa-basligi">
        <p className="kucuk-etiket">Hesap ve Güvenlik</p>
        <h1 id="profil-basligi">Profilim</h1>
        <p className="aciklama">
          Oturum bilgilerinizi görüntüleyebilir, MCP erişim anahtarlarınızı
          yönetebilir ve hesabınızı kalıcı olarak silebilirsiniz.
        </p>
      </header>

      <article className="kart">
        <h2>Kullanıcı bilgileri</h2>
        <dl className="bilgi-listesi">
          <div>
            <dt>Kullanıcı adı</dt>
            <dd>{kullanici.kullaniciAdi}</dd>
          </div>
          <div>
            <dt>Rol</dt>
            <dd>{kullanici.rol === 'yonetici' ? 'Yönetici' : 'Kullanıcı'}</dd>
          </div>
        </dl>
      </article>

      <McpAnahtarlariKarti />

      <article className="kart tehlike-alani">
        <h2>Tehlikeli alan</h2>
        <p className="aciklama">
          Hesabınızı sildiğinizde tüm hesaplarınız, işlemleriniz, banka dökümü
          kayıtlarınız, özel kategorileriniz, bütçeleriniz ve tekrarlayan işlem
          kurallarınız geri döndürülemez biçimde silinir.
        </p>

        {!onayAcik ? (
          <div className="form-dugmeler">
            <button
              type="button"
              className="dugme tehlike"
              onClick={() => {
                setOnayAcik(true)
                setOnayMetni('')
                setHata(null)
              }}
            >
              Hesabımı sil
            </button>
          </div>
        ) : (
          <form className="form" onSubmit={silmeyiGonder} noValidate>
            <div className="alan">
              <label htmlFor="profil-sil-onay">
                Onaylamak için kullanıcı adınızı yazın:{' '}
                <strong>{kullanici.kullaniciAdi}</strong>
              </label>
              <input
                id="profil-sil-onay"
                type="text"
                value={onayMetni}
                onChange={(olay) => setOnayMetni(olay.target.value)}
                disabled={siliniyor}
                autoComplete="off"
                required
              />
            </div>

            {hata && (
              <div className="hata-mesaji" role="alert">
                {hata}
              </div>
            )}

            <div className="form-dugmeler">
              <button
                type="submit"
                className="dugme tehlike"
                disabled={siliniyor || !onayEslesiyor}
              >
                {siliniyor ? 'Hesap siliniyor...' : 'Kalıcı olarak sil'}
              </button>
              <button
                type="button"
                className="dugme ikincil"
                onClick={() => {
                  setOnayAcik(false)
                  setOnayMetni('')
                  setHata(null)
                }}
                disabled={siliniyor}
              >
                Vazgeç
              </button>
            </div>
          </form>
        )}
      </article>
    </section>
  )
}
