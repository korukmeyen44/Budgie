import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import {
  girisYap as apiGirisYap,
  kayitOl as apiKayitOl,
  mevcutKullaniciGetir,
} from '../api/kimlik'
import type { Kullanici } from '../tipler/kimlik'
import { OTURUM_ANAHTARI, OturumBaglami } from './oturumBaglami'

interface OturumSaglayiciOzellikleri {
  children: ReactNode
}

export function OturumSaglayici({ children }: OturumSaglayiciOzellikleri) {
  const [belirtec, setBelirtec] = useState<string | null>(() =>
    localStorage.getItem(OTURUM_ANAHTARI),
  )
  const [kullanici, setKullanici] = useState<Kullanici | null>(null)
  const [yukleniyor, setYukleniyor] = useState<boolean>(() =>
    Boolean(localStorage.getItem(OTURUM_ANAHTARI)),
  )

  useEffect(() => {
    const kayitliBelirtec = localStorage.getItem(OTURUM_ANAHTARI)
    if (!kayitliBelirtec) {
      return
    }

    let iptal = false
    mevcutKullaniciGetir(kayitliBelirtec)
      .then((dogrulananKullanici) => {
        if (iptal) {
          return
        }
        setBelirtec(kayitliBelirtec)
        setKullanici(dogrulananKullanici)
      })
      .catch(() => {
        if (iptal) {
          return
        }
        localStorage.removeItem(OTURUM_ANAHTARI)
        setBelirtec(null)
        setKullanici(null)
      })
      .finally(() => {
        if (!iptal) {
          setYukleniyor(false)
        }
      })

    return () => {
      iptal = true
    }
  }, [])

  const girisYap = useCallback(async (kullaniciAdi: string, sifre: string) => {
    const tokenYaniti = await apiGirisYap(kullaniciAdi, sifre)
    const yeniBelirtec = tokenYaniti.access_token
    const dogrulananKullanici = await mevcutKullaniciGetir(yeniBelirtec)
    localStorage.setItem(OTURUM_ANAHTARI, yeniBelirtec)
    setBelirtec(yeniBelirtec)
    setKullanici(dogrulananKullanici)
  }, [])

  const kayitOlVeGirisYap = useCallback(
    async (kullaniciAdi: string, sifre: string) => {
      await apiKayitOl({ kullaniciAdi, sifre })
      await girisYap(kullaniciAdi, sifre)
    },
    [girisYap],
  )

  const cikisYap = useCallback(() => {
    localStorage.removeItem(OTURUM_ANAHTARI)
    setBelirtec(null)
    setKullanici(null)
  }, [])

  const deger = useMemo(
    () => ({
      kullanici,
      belirtec,
      yukleniyor,
      girisYap,
      kayitOlVeGirisYap,
      cikisYap,
    }),
    [kullanici, belirtec, yukleniyor, girisYap, kayitOlVeGirisYap, cikisYap],
  )

  return <OturumBaglami.Provider value={deger}>{children}</OturumBaglami.Provider>
}
