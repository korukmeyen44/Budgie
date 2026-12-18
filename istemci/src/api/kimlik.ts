import type { KayitIstegi, Kullanici, TokenYaniti } from '../tipler/kimlik'
import { istekGonder } from './istemci'

export function kayitOl(veri: KayitIstegi): Promise<Kullanici> {
  return istekGonder<Kullanici>('/auth/kayit', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(veri),
  })
}

export function girisYap(kullaniciAdi: string, sifre: string): Promise<TokenYaniti> {
  const form = new URLSearchParams({
    username: kullaniciAdi,
    password: sifre,
  })

  return istekGonder<TokenYaniti>('/auth/token', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/x-www-form-urlencoded',
    },
    body: form.toString(),
  })
}

export function mevcutKullaniciGetir(belirtec: string): Promise<Kullanici> {
  return istekGonder<Kullanici>('/auth/ben', {
    method: 'GET',
    belirtec,
  })
}

export function hesabimiSil(belirtec: string): Promise<void> {
  return istekGonder<void>('/auth/ben', {
    method: 'DELETE',
    belirtec,
  })
}
