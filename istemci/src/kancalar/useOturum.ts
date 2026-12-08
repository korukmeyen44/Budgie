import { useContext } from 'react'
import { OturumBaglami, type OturumDegeri } from '../baglam/oturumBaglami'

export function useOturum(): OturumDegeri {
  const deger = useContext(OturumBaglami)
  if (deger === null) {
    throw new Error('useOturum kancası yalnızca OturumSaglayici içinde kullanılabilir.')
  }
  return deger
}
