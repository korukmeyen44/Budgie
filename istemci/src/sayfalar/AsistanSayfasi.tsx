import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type FormEvent,
  type KeyboardEvent,
} from 'react'
import ReactMarkdown, { type Components } from 'react-markdown'
import remarkGfm from 'remark-gfm'
import {
  eylemKarariGonder,
  mesajGonderSSE,
  oturumDetayGetir,
  oturumlariGetir,
  oturumOlustur,
  oturumSil,
} from '../api/asistan'
import { ApiHatasi } from '../api/istemci'
import { AnalizIziPaneli } from '../bilesenler/AnalizIziPaneli'
import { EylemOnayKarti } from '../bilesenler/EylemOnayKarti'
import { McpAnahtarlariKarti } from '../bilesenler/McpAnahtarlariKarti'
import { useOturum } from '../kancalar/useOturum'
import { mcpSunucuAdresiOlustur } from '../yardimcilar/mcp'
import type {
  AsistanMesaji,
  EylemTaslagi,
  OturumOzeti,
  SseOlayi,
} from '../tipler/asistan'

const ONERI_CIPLERI = [
  'Bu ayki bütçe durumum nedir?',
  'Son 3 ayın harcama trendini analiz et',
  'Bu ay sonu gider tahminim ne?',
  'Market bütçemi 7.500 TL yap',
] as const

const MAKS_MESAJ_UZUNLUGU = 2000
const ASISTAN_MODU_ANAHTARI = 'budgie_asistan_modu'

type AsistanModu = 'uygulama_ai' | 'mcp'

const MCP_ARACLARI = [
  { ad: 'hesap_bakiyelerini_getir', aciklama: 'Hesaplar ve güncel kuruş bakiyeleri' },
  { ad: 'kategorileri_listele', aciklama: 'Varsayılan ve özel gelir/gider kategorileri' },
  { ad: 'aylik_ozet_getir', aciklama: 'Seçili ayın gelir, gider ve bütçe özeti' },
  { ad: 'donem_karsilastir', aciklama: 'En fazla 12 aylık trend ve kategori değişimi' },
  { ad: 'islem_ara', aciklama: 'Süzgeçli ve güvenli etiketlenmiş işlem araması' },
  { ad: 'tekrarlayan_islemleri_getir', aciklama: 'Sabit gelir/gider kuralları özeti' },
  { ad: 'ay_sonu_projeksiyonu', aciklama: 'Ay sonu gider ve bütçe risk tahmini' },
  { ad: 'tasarruf_simulasyonu', aciklama: 'Birikim hedefi için kesinti simülasyonu' },
] as const

const MCP_PROMPTLARI = [
  { ad: 'aylik-durum-ozeti', aciklama: 'Hesaplar, aylık özet ve sabit gider tablosu' },
  { ad: 'harcama-trendi-ve-anomali', aciklama: 'Dönem karşılaştırması ve harcama sapmaları' },
  { ad: 'ay-sonu-butce-riski', aciklama: 'Ay sonu tahmini ve bütçe aşım riski' },
  { ad: 'tasarruf-hedefi-plani', aciklama: 'Hedef tutara göre kesinti senaryosu' },
] as const

function kayitliAsistanModuOku(): AsistanModu {
  try {
    const deger = window.localStorage.getItem(ASISTAN_MODU_ANAHTARI)
    return deger === 'mcp' ? 'mcp' : 'uygulama_ai'
  } catch {
    return 'uygulama_ai'
  }
}

const ZAMAN_BICIMLEYICI = new Intl.DateTimeFormat('tr-TR', {
  day: '2-digit',
  month: 'short',
  hour: '2-digit',
  minute: '2-digit',
})

function zamanBicimle(iso: string): string {
  const saatDilimli = /(?:Z|[+-]\d{2}:\d{2})$/i.test(iso) ? iso : `${iso}Z`
  const tarih = new Date(saatDilimli)
  if (Number.isNaN(tarih.getTime())) {
    return ''
  }
  return ZAMAN_BICIMLEYICI.format(tarih)
}

function aracDurumuEtiketi(olay: Extract<SseOlayi, { tur: 'arac' }>['veri']): string {
  if (olay.durum === 'basladi') {
    return `Araç çalışıyor: ${olay.aracAdi}`
  }
  if (typeof olay.sureMs === 'number') {
    return `Araç tamamlandı: ${olay.aracAdi} (${olay.sureMs} ms)`
  }
  return `Araç tamamlandı: ${olay.aracAdi}`
}

const DISALLOWED_MARKDOWN_OGELERI = ['img']

const MARKDOWN_BILESENLERI: Components = {
  table: ({ children }) => (
    <div className="tablo-sarici">
      <table>{children}</table>
    </div>
  ),
  a: ({ href, children }) => {
    if (!href) {
      return <span>{children}</span>
    }
    return (
      <a href={href} target="_blank" rel="noopener noreferrer">
        {children}
      </a>
    )
  },
}

function AsistanMarkdown({ icerik }: { icerik: string }) {
  return (
    <div className="asistan-markdown">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        disallowedElements={DISALLOWED_MARKDOWN_OGELERI}
        unwrapDisallowed
        components={MARKDOWN_BILESENLERI}
      >
        {icerik}
      </ReactMarkdown>
    </div>
  )
}

interface HataBilgisi {
  durum: number | null
  mesaj: string
}

export function AsistanSayfasi() {
  const { belirtec } = useOturum()

  const [oturumlar, setOturumlar] = useState<OturumOzeti[]>([])
  const [oturumlarYuklendiAnahtari, setOturumlarYuklendiAnahtari] = useState('')
  const [listeYenileSayaci, setListeYenileSayaci] = useState(0)
  const [listeHatasi, setListeHatasi] = useState<string | null>(null)

  const [seciliOturumId, setSeciliOturumId] = useState<string | null>(null)
  const [mesajlar, setMesajlar] = useState<AsistanMesaji[]>([])
  const [detayYuklendiAnahtari, setDetayYuklendiAnahtari] = useState('')
  const [detayHatasi, setDetayHatasi] = useState<string | null>(null)
  const [detayYenileSayaci, setDetayYenileSayaci] = useState(0)

  const [oturumOlusturuluyor, setOturumOlusturuluyor] = useState(false)
  const [silmeOnayiId, setSilmeOnayiId] = useState<string | null>(null)
  const [siliniyorId, setSiliniyorId] = useState<string | null>(null)

  const [girdiMetni, setGirdiMetni] = useState('')
  const [gonderiliyor, setGonderiliyor] = useState(false)
  const [canliDurum, setCanliDurum] = useState<string | null>(null)
  const [canliArac, setCanliArac] = useState<string | null>(null)
  const [canliMetin, setCanliMetin] = useState('')
  const [sohbetHatasi, setSohbetHatasi] = useState<HataBilgisi | null>(null)
  const [kararGonderiliyorId, setKararGonderiliyorId] = useState<number | null>(null)

  const [mobilPanelAcik, setMobilPanelAcik] = useState(false)
  const [asistanModu, setAsistanModu] = useState<AsistanModu>(() =>
    kayitliAsistanModuOku(),
  )
  const [adresKopyalandi, setAdresKopyalandi] = useState(false)
  const [adresKopyaHatasi, setAdresKopyaHatasi] = useState<string | null>(null)
  const adresKopyaZamanlayiciRef = useRef<number | null>(null)

  const abortRef = useRef<AbortController | null>(null)
  const mesajListesiRef = useRef<HTMLDivElement | null>(null)
  const mesajKutusuRef = useRef<HTMLTextAreaElement | null>(null)
  const otomatikDetayAtlaIdRef = useRef<string | null>(null)
  const seciliOturumIdRef = useRef<string | null>(null)
  const secimNesliRef = useRef(0)
  const geciciIdRef = useRef(-1)

  const listeAnahtari = belirtec ? `${belirtec}:${listeYenileSayaci}` : ''
  const detayAnahtari =
    belirtec && seciliOturumId
      ? `${belirtec}:${seciliOturumId}:${detayYenileSayaci}`
      : ''

  const listeYukleniyor =
    Boolean(belirtec) && oturumlarYuklendiAnahtari !== listeAnahtari
  const detayYukleniyor =
    Boolean(belirtec && seciliOturumId) &&
    detayYuklendiAnahtari !== detayAnahtari

  const seciliOturum = useMemo(
    () => oturumlar.find((o) => o.id === seciliOturumId) ?? null,
    [oturumlar, seciliOturumId],
  )

  const bekleyenOnayVar = useMemo(
    () => mesajlar.some((m) => m.eylemDurumu === 'onay_bekliyor'),
    [mesajlar],
  )

  const listeyiSessizceYenile = useCallback(async () => {
    if (!belirtec) {
      return
    }
    try {
      const guncel = await oturumlariGetir(belirtec)
      setOturumlar(guncel)
    } catch {
      // Arka plan yenileme hatası mevcut sohbet akışını kesmez.
    }
  }, [belirtec])

  useEffect(() => {
    seciliOturumIdRef.current = seciliOturumId
  }, [seciliOturumId])

  useEffect(() => {
    return () => {
      abortRef.current?.abort()
      if (adresKopyaZamanlayiciRef.current !== null) {
        window.clearTimeout(adresKopyaZamanlayiciRef.current)
      }
    }
  }, [])

  function modDegistir(yeniMod: AsistanModu) {
    if (yeniMod === asistanModu) {
      return
    }
    if (yeniMod === 'mcp' && gonderiliyor) {
      abortRef.current?.abort()
      abortRef.current = null
      setGonderiliyor(false)
      setCanliDurum(null)
      setCanliArac(null)
      setCanliMetin('')
    }
    setAsistanModu(yeniMod)
    try {
      window.localStorage.setItem(ASISTAN_MODU_ANAHTARI, yeniMod)
    } catch {
      // Depolama erişilemezse seçim yalnızca geçerli oturumda korunur.
    }
  }

  async function mcpAdresiniKopyala() {
    setAdresKopyaHatasi(null)
    if (!navigator.clipboard?.writeText) {
      setAdresKopyalandi(false)
      setAdresKopyaHatasi(
        'Tarayıcınız otomatik kopyalamayı desteklemiyor. Adresi seçip elle kopyalayabilirsiniz.',
      )
      return
    }
    try {
      await navigator.clipboard.writeText(mcpSunucuAdresiOlustur())
      setAdresKopyalandi(true)
      if (adresKopyaZamanlayiciRef.current !== null) {
        window.clearTimeout(adresKopyaZamanlayiciRef.current)
      }
      adresKopyaZamanlayiciRef.current = window.setTimeout(() => {
        setAdresKopyalandi(false)
        adresKopyaZamanlayiciRef.current = null
      }, 2000)
    } catch {
      setAdresKopyalandi(false)
      setAdresKopyaHatasi(
        'Pano erişimi reddedildi veya bu bağlantıda kullanılamıyor. Adresi seçip elle kopyalayabilirsiniz.',
      )
    }
  }

  useEffect(() => {
    if (!belirtec) {
      return
    }

    let iptal = false
    oturumlariGetir(belirtec)
      .then((liste) => {
        if (iptal) {
          return
        }
        setOturumlar(liste)
        setListeHatasi(null)
        setSeciliOturumId((onceki) => {
          if (onceki && liste.some((o) => o.id === onceki)) {
            return onceki
          }
          return liste[0]?.id ?? null
        })
        setOturumlarYuklendiAnahtari(listeAnahtari)
      })
      .catch((yakalanan) => {
        if (iptal) {
          return
        }
        setListeHatasi(
          yakalanan instanceof ApiHatasi
            ? yakalanan.ayrinti
            : 'Sohbet oturumları yüklenirken beklenmeyen bir hata oluştu.',
        )
        setOturumlarYuklendiAnahtari(listeAnahtari)
      })

    return () => {
      iptal = true
    }
  }, [belirtec, listeAnahtari])

  useEffect(() => {
    if (!belirtec || !seciliOturumId) {
      return
    }
    if (otomatikDetayAtlaIdRef.current === seciliOturumId) {
      otomatikDetayAtlaIdRef.current = null
      return
    }

    let iptal = false
    oturumDetayGetir(belirtec, seciliOturumId)
      .then((detay) => {
        if (iptal) {
          return
        }
        setMesajlar(detay.mesajlar)
        setDetayHatasi(null)
        setDetayYuklendiAnahtari(detayAnahtari)
      })
      .catch((yakalanan) => {
        if (iptal) {
          return
        }
        setMesajlar([])
        setDetayHatasi(
          yakalanan instanceof ApiHatasi
            ? yakalanan.ayrinti
            : 'Sohbet geçmişi yüklenirken beklenmeyen bir hata oluştu.',
        )
        setDetayYuklendiAnahtari(detayAnahtari)
      })

    return () => {
      iptal = true
    }
  }, [belirtec, seciliOturumId, detayAnahtari])

  useEffect(() => {
    const kap = mesajListesiRef.current
    if (!kap) {
      return
    }
    kap.scrollTop = kap.scrollHeight
  }, [mesajlar, canliMetin, canliDurum, canliArac])

  function aktifAkisiIptalEt() {
    if (abortRef.current) {
      abortRef.current.abort()
      abortRef.current = null
    }
    setGonderiliyor(false)
    setCanliDurum(null)
    setCanliArac(null)
    setCanliMetin('')
  }

  function oturumSec(oturumId: string) {
    if (oturumId === seciliOturumId) {
      setMobilPanelAcik(false)
      return
    }
    aktifAkisiIptalEt()
    secimNesliRef.current += 1
    seciliOturumIdRef.current = oturumId
    setSohbetHatasi(null)
    setDetayHatasi(null)
    setMesajlar([])
    setSilmeOnayiId(null)
    setSeciliOturumId(oturumId)
    setMobilPanelAcik(false)
  }

  async function yeniOturumOlustur() {
    if (!belirtec || oturumOlusturuluyor) {
      return
    }
    aktifAkisiIptalEt()
    setOturumOlusturuluyor(true)
    setSohbetHatasi(null)
    setListeHatasi(null)
    setDetayHatasi(null)

    try {
      const yeni = await oturumOlustur(belirtec)
      secimNesliRef.current += 1
      seciliOturumIdRef.current = yeni.id
      otomatikDetayAtlaIdRef.current = yeni.id
      setOturumlar((onceki) => [yeni, ...onceki])
      setSeciliOturumId(yeni.id)
      setMesajlar([])
      setDetayYuklendiAnahtari(`${belirtec}:${yeni.id}:${detayYenileSayaci}`)
      setMobilPanelAcik(false)
      mesajKutusuRef.current?.focus()
    } catch (yakalanan) {
      setListeHatasi(
        yakalanan instanceof ApiHatasi
          ? yakalanan.ayrinti
          : 'Yeni sohbet oturumu oluşturulamadı.',
      )
    } finally {
      setOturumOlusturuluyor(false)
    }
  }

  async function oturumSilmeyiOnayla(oturumId: string) {
    if (!belirtec || siliniyorId) {
      return
    }
    setSiliniyorId(oturumId)
    setListeHatasi(null)
    setSohbetHatasi(null)

    try {
      if (seciliOturumId === oturumId) {
        aktifAkisiIptalEt()
      }
      await oturumSil(belirtec, oturumId)
      const kalanlar = oturumlar.filter((o) => o.id !== oturumId)
      setOturumlar(kalanlar)
      setSilmeOnayiId(null)
      if (seciliOturumId === oturumId) {
        const sonrakiId = kalanlar[0]?.id ?? null
        secimNesliRef.current += 1
        seciliOturumIdRef.current = sonrakiId
        setMesajlar([])
        setDetayHatasi(null)
        setSeciliOturumId(sonrakiId)
      }
    } catch (yakalanan) {
      setListeHatasi(
        yakalanan instanceof ApiHatasi
          ? yakalanan.ayrinti
          : 'Oturum silinirken beklenmeyen bir hata oluştu.',
      )
    } finally {
      setSiliniyorId(null)
    }
  }

  async function mesajGonder(hamMetin: string) {
    const metin = hamMetin.trim()
    if (!belirtec || !metin || gonderiliyor || bekleyenOnayVar) {
      return
    }
    if (metin.length > MAKS_MESAJ_UZUNLUGU) {
      setSohbetHatasi({
        durum: 422,
        mesaj: `Mesaj en fazla ${MAKS_MESAJ_UZUNLUGU} karakter olabilir.`,
      })
      return
    }

    setSohbetHatasi(null)
    setDetayHatasi(null)
    setGonderiliyor(true)
    setGirdiMetni('')
    setCanliDurum('Asistan hazırlanıyor...')
    setCanliArac(null)
    setCanliMetin('')

    const controller = new AbortController()
    abortRef.current = controller
    const baslangicNesli = secimNesliRef.current

    let hedefOturumId = seciliOturumId
    if (!hedefOturumId) {
      try {
        const yeni = await oturumOlustur(belirtec)
        setOturumlar((onceki) => [yeni, ...onceki])
        if (
          controller.signal.aborted ||
          abortRef.current !== controller ||
          secimNesliRef.current !== baslangicNesli
        ) {
          return
        }
        hedefOturumId = yeni.id
        seciliOturumIdRef.current = yeni.id
        otomatikDetayAtlaIdRef.current = yeni.id
        setSeciliOturumId(yeni.id)
        setDetayYuklendiAnahtari(`${belirtec}:${yeni.id}:${detayYenileSayaci}`)
      } catch (yakalanan) {
        if (controller.signal.aborted || abortRef.current !== controller) {
          return
        }
        abortRef.current = null
        setGirdiMetni(metin)
        setGonderiliyor(false)
        setCanliDurum(null)
        setSohbetHatasi({
          durum: yakalanan instanceof ApiHatasi ? yakalanan.durum : null,
          mesaj:
            yakalanan instanceof ApiHatasi
              ? yakalanan.ayrinti
              : 'Yeni sohbet oturumu başlatılamadı.',
        })
        return
      }
    }

    const geciciId = geciciIdRef.current
    geciciIdRef.current -= 1
    const kullaniciMesaji: AsistanMesaji = {
      id: geciciId,
      rol: 'kullanici',
      icerik: metin,
      izOzeti: null,
      eylemTaslagi: null,
      eylemDurumu: 'yok',
      olusturulmaZamani: new Date().toISOString(),
    }
    setMesajlar((onceki) => [...onceki, kullaniciMesaji])

    let gelenTaslak: EylemTaslagi | null = null
    let birikenMetin = ''
    let tamamlandiGeldi = false
    let akisHatasiGeldi = false
    let akisBasladi = false

    try {
      await mesajGonderSSE(
        belirtec,
        hedefOturumId,
        metin,
        (olay) => {
          if (controller.signal.aborted || abortRef.current !== controller) {
            return
          }

          if (olay.tur === 'durum') {
            setCanliDurum(olay.veri.aciklama)
            return
          }

          if (olay.tur === 'arac') {
            setCanliArac(aracDurumuEtiketi(olay.veri))
            return
          }

          if (olay.tur === 'metin') {
            birikenMetin += olay.veri.parca
            setCanliMetin(birikenMetin)
            return
          }

          if (olay.tur === 'eylem_onayi') {
            gelenTaslak = olay.veri.eylemTaslagi
            return
          }

          if (olay.tur === 'tamamlandi') {
            tamamlandiGeldi = true
            const nihaiIcerik =
              birikenMetin ||
              (gelenTaslak
                ? 'Aşağıdaki işlem taslağı onayınızı bekliyor.'
                : '')
            const asistanMesaji: AsistanMesaji = {
              id: olay.veri.mesajId,
              rol: 'asistan',
              icerik: nihaiIcerik,
              izOzeti: olay.veri.izOzeti,
              eylemTaslagi: gelenTaslak,
              eylemDurumu: olay.veri.eylemDurumu,
              olusturulmaZamani: new Date().toISOString(),
            }
            setMesajlar((onceki) => [...onceki, asistanMesaji])
            setCanliDurum(null)
            setCanliArac(null)
            setCanliMetin('')
            void listeyiSessizceYenile()
            return
          }

          if (olay.tur === 'hata') {
            akisHatasiGeldi = true
            setSohbetHatasi({
              durum: null,
              mesaj: olay.veri.mesaj,
            })
            setCanliDurum(null)
            setCanliArac(null)
            setCanliMetin('')
          }
        },
        controller.signal,
        () => {
          akisBasladi = true
        },
      )

      if (controller.signal.aborted || abortRef.current !== controller) {
        return
      }

      if (!tamamlandiGeldi && !akisHatasiGeldi) {
        setSohbetHatasi({
          durum: null,
          mesaj:
            'Yanıt akışı beklenmedik şekilde kesildi. Sohbet geçmişi yenileniyor.',
        })
        setDetayYenileSayaci((s) => s + 1)
        void listeyiSessizceYenile()
      } else if (akisHatasiGeldi) {
        void listeyiSessizceYenile()
      }
    } catch (yakalanan) {
      if (
        controller.signal.aborted ||
        abortRef.current !== controller ||
        (yakalanan instanceof DOMException && yakalanan.name === 'AbortError')
      ) {
        return
      }
      // Yalnızca akış başlamadan önce hata alındıysa mesaj sunucuya kaydedilmemiştir.
      if (!akisBasladi) {
        setMesajlar((onceki) => onceki.filter((m) => m.id !== geciciId))
        setGirdiMetni(metin)
      }
      setSohbetHatasi({
        durum: yakalanan instanceof ApiHatasi ? yakalanan.durum : null,
        mesaj:
          yakalanan instanceof ApiHatasi
            ? yakalanan.ayrinti
            : 'Asistan yanıtı alınırken beklenmeyen bir hata oluştu.',
      })
    } finally {
      if (abortRef.current === controller) {
        abortRef.current = null
        setGonderiliyor(false)
        setCanliDurum(null)
        setCanliArac(null)
        setCanliMetin('')
      }
    }
  }

  async function eylemKarariniIsle(mesajId: number, karar: 'onayla' | 'reddet') {
    const hedefOturumId = seciliOturumId
    if (!belirtec || !hedefOturumId || kararGonderiliyorId !== null) {
      return
    }
    setKararGonderiliyorId(mesajId)
    setSohbetHatasi(null)

    try {
      const yanit = await eylemKarariGonder(belirtec, hedefOturumId, karar)
      if (seciliOturumIdRef.current === hedefOturumId) {
        setMesajlar((onceki) => {
          const guncellenen = onceki.map((m) =>
            m.id === yanit.guncellenenTaslakMesaji.id
              ? yanit.guncellenenTaslakMesaji
              : m,
          )
          return [...guncellenen, yanit.sonucMesaji]
        })
      }
      void listeyiSessizceYenile()
    } catch (yakalanan) {
      const durum = yakalanan instanceof ApiHatasi ? yakalanan.durum : null
      if (seciliOturumIdRef.current === hedefOturumId) {
        setSohbetHatasi({
          durum,
          mesaj:
            yakalanan instanceof ApiHatasi
              ? yakalanan.ayrinti
              : 'Eylem kararı gönderilirken beklenmeyen bir hata oluştu.',
        })
        if (durum === 409) {
          setDetayYenileSayaci((s) => s + 1)
        }
      }
      if (durum === 409) {
        void listeyiSessizceYenile()
      }
    } finally {
      setKararGonderiliyorId((onceki) => (onceki === mesajId ? null : onceki))
    }
  }

  function formGonder(olay: FormEvent<HTMLFormElement>) {
    olay.preventDefault()
    void mesajGonder(girdiMetni)
  }

  function tusBasildi(olay: KeyboardEvent<HTMLTextAreaElement>) {
    if (olay.key === 'Enter' && !olay.shiftKey) {
      olay.preventDefault()
      void mesajGonder(girdiMetni)
    }
  }

  const bosDurumGoster =
    !detayYukleniyor &&
    !detayHatasi &&
    mesajlar.length === 0 &&
    !gonderiliyor

  const mcpSunucuAdresi = mcpSunucuAdresiOlustur()

  return (
    <section
      className="asistan-sayfasi"
      aria-labelledby={
        asistanModu === 'uygulama_ai' ? 'asistan-basligi' : 'asistan-mcp-basligi'
      }
    >
      <div
        className="asistan-mod-cubugu"
        role="tablist"
        aria-label="Asistan bağlantı modu"
      >
        <button
          id="asistan-mod-ai"
          type="button"
          role="tab"
          aria-selected={asistanModu === 'uygulama_ai'}
          aria-controls="asistan-panel-ai"
          className={
            asistanModu === 'uygulama_ai'
              ? 'asistan-mod-sekme etkin'
              : 'asistan-mod-sekme'
          }
          onClick={() => modDegistir('uygulama_ai')}
        >
          <strong>Uygulama İçi AI</strong>
          <span>Sunucu Gemini API · Sohbet ve Onaylı Yazma</span>
        </button>

        <button
          id="asistan-mod-mcp"
          type="button"
          role="tab"
          aria-selected={asistanModu === 'mcp'}
          aria-controls="asistan-panel-mcp"
          className={
            asistanModu === 'mcp'
              ? 'asistan-mod-sekme etkin'
              : 'asistan-mod-sekme'
          }
          onClick={() => modDegistir('mcp')}
        >
          <strong>MCP (Antigravity / Gemini)</strong>
          <span>API anahtarı gerektirmez · Salt-Okunur</span>
        </button>
      </div>

      {asistanModu === 'uygulama_ai' ? (
      <div
        id="asistan-panel-ai"
        role="tabpanel"
        aria-labelledby="asistan-mod-ai"
        className="asistan-yerlesim"
      >
        <aside className="asistan-kenar" aria-label="Sohbet oturumları">
          <div className="asistan-kenar-ust">
            <button
              type="button"
              className="dugme birincil asistan-yeni-dugme"
              onClick={() => void yeniOturumOlustur()}
              disabled={oturumOlusturuluyor}
            >
              {oturumOlusturuluyor ? 'Oluşturuluyor...' : '+ Yeni Sohbet'}
            </button>

            <button
              type="button"
              className="dugme ikincil kucuk asistan-mobil-tetik"
              onClick={() => setMobilPanelAcik((acik) => !acik)}
              aria-expanded={mobilPanelAcik}
              aria-controls="asistan-oturum-listesi-panel"
            >
              Oturumlar ({oturumlar.length})
            </button>
          </div>

          <div
            id="asistan-oturum-listesi-panel"
            className={
              mobilPanelAcik
                ? 'asistan-oturum-panel acik'
                : 'asistan-oturum-panel'
            }
          >
            {listeHatasi && (
              <div className="hata-mesaji asistan-kenar-hata" role="alert">
                <p>{listeHatasi}</p>
                <button
                  type="button"
                  className="dugme ikincil kucuk"
                  onClick={() => setListeYenileSayaci((s) => s + 1)}
                >
                  Tekrar dene
                </button>
              </div>
            )}

            {listeYukleniyor ? (
              <p className="asistan-kenar-bilgi" role="status" aria-live="polite">
                Oturumlar yükleniyor...
              </p>
            ) : oturumlar.length === 0 ? (
              <p className="asistan-kenar-bilgi">
                Henüz sohbet oturumunuz yok. Yeni bir soru sorarak başlayın.
              </p>
            ) : (
              <ul className="asistan-oturum-listesi">
                {oturumlar.map((oturum) => {
                  const secili = oturum.id === seciliOturumId
                  const onayBekliyorSil = silmeOnayiId === oturum.id
                  const siliniyor = siliniyorId === oturum.id

                  return (
                    <li
                      key={oturum.id}
                      className={
                        secili
                          ? 'asistan-oturum-oge secili'
                          : 'asistan-oturum-oge'
                      }
                    >
                      <div className="asistan-oturum-satir">
                        <button
                          type="button"
                          className="asistan-oturum-sec"
                          onClick={() => oturumSec(oturum.id)}
                          aria-current={secili ? 'true' : undefined}
                        >
                          <span className="asistan-oturum-baslik-satir">
                            <span className="asistan-oturum-baslik">
                              {oturum.baslik}
                            </span>
                            {oturum.bekleyenOnayVarMi && (
                              <span
                                className="asistan-bekleyen-rozet"
                                title="Bekleyen eylem onayı var"
                                aria-label="Bekleyen eylem onayı var"
                              >
                                !
                              </span>
                            )}
                          </span>
                          {oturum.sonMesajOzeti && (
                            <span className="asistan-oturum-ozet">
                              {oturum.sonMesajOzeti}
                            </span>
                          )}
                          <span className="asistan-oturum-zaman">
                            {zamanBicimle(oturum.guncellenmeZamani)}
                          </span>
                        </button>

                        {!onayBekliyorSil && (
                          <button
                            type="button"
                            className="asistan-oturum-sil"
                            onClick={() => setSilmeOnayiId(oturum.id)}
                            disabled={siliniyor}
                            aria-label={`"${oturum.baslik}" oturumunu sil`}
                            title="Oturumu sil"
                          >
                            ×
                          </button>
                        )}
                      </div>

                      {onayBekliyorSil && (
                        <div className="asistan-silme-onay">
                          <span>Bu sohbet silinsin mi?</span>
                          <div className="asistan-silme-onay-dugmeler">
                            <button
                              type="button"
                              className="dugme tehlike kucuk"
                              onClick={() => void oturumSilmeyiOnayla(oturum.id)}
                              disabled={siliniyor}
                            >
                              {siliniyor ? 'Siliniyor...' : 'Silmeyi onayla'}
                            </button>
                            <button
                              type="button"
                              className="dugme ikincil kucuk"
                              onClick={() => setSilmeOnayiId(null)}
                              disabled={siliniyor}
                            >
                              Vazgeç
                            </button>
                          </div>
                        </div>
                      )}
                    </li>
                  )
                })}
              </ul>
            )}
          </div>
        </aside>

        <div className="asistan-ana-panel">
          <header className="asistan-ust-baslik">
            <div>
              <p className="kucuk-etiket">Yapay Zekâ Finansal Asistan</p>
              <h1 id="asistan-basligi">
                {seciliOturum ? seciliOturum.baslik : 'Budgie Asistan'}
              </h1>
            </div>
            {bekleyenOnayVar && (
              <span className="asistan-durum-rozeti durum-bekliyor">
                Onay bekleniyor
              </span>
            )}
          </header>

          {gonderiliyor && (canliDurum || canliArac) && (
            <div className="asistan-sse-seridi" role="status" aria-live="polite">
              <span className="asistan-nabiz" aria-hidden="true" />
              <div className="asistan-sse-metinler">
                {canliDurum && <strong>{canliDurum}</strong>}
                {canliArac && <span>{canliArac}</span>}
              </div>
            </div>
          )}

          <div
            ref={mesajListesiRef}
            className="asistan-mesaj-alani"
            role="log"
            aria-live="polite"
            aria-label="Sohbet mesajları"
          >
            {detayYukleniyor ? (
              <div className="asistan-durum-kutusu" role="status">
                Sohbet geçmişi yükleniyor...
              </div>
            ) : detayHatasi ? (
              <div className="hata-kutu" role="alert">
                <h2>Sohbet geçmişi yüklenemedi</h2>
                <p>{detayHatasi}</p>
                <div className="form-dugmeler">
                  <button
                    type="button"
                    className="dugme ikincil kucuk"
                    onClick={() => setDetayYenileSayaci((s) => s + 1)}
                  >
                    Tekrar dene
                  </button>
                </div>
              </div>
            ) : bosDurumGoster ? (
              <div className="asistan-bos-durum">
                <h2>Finansal verilerinize dair ne sormak istersiniz?</h2>
                <p className="aciklama">
                  Hesap bakiyelerinizi, aylık özetlerinizi ve harcama trendlerinizi
                  sorgulayabilir; onayınızla işlem, bütçe veya tekrarlayan kural
                  ekleyebilirsiniz.
                </p>
                <div className="asistan-oneri-listesi">
                  {ONERI_CIPLERI.map((oneri) => (
                    <button
                      key={oneri}
                      type="button"
                      className="asistan-oneri-cipi"
                      onClick={() => void mesajGonder(oneri)}
                      disabled={gonderiliyor}
                    >
                      {oneri}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              <>
                {mesajlar.map((mesaj) => (
                  <article
                    key={mesaj.id}
                    className={
                      mesaj.rol === 'kullanici'
                        ? 'asistan-mesaj mesaj-kullanici'
                        : 'asistan-mesaj mesaj-asistan'
                    }
                  >
                    <div className="asistan-mesaj-balon">
                      {mesaj.rol === 'kullanici' ? (
                        <p className="asistan-duz-metin">{mesaj.icerik}</p>
                      ) : (
                        mesaj.icerik && <AsistanMarkdown icerik={mesaj.icerik} />
                      )}
                    </div>

                    {mesaj.eylemTaslagi && (
                      <EylemOnayKarti
                        eylemTaslagi={mesaj.eylemTaslagi}
                        eylemDurumu={mesaj.eylemDurumu}
                        gonderiliyor={kararGonderiliyorId === mesaj.id}
                        onKarar={
                          mesaj.eylemDurumu === 'onay_bekliyor'
                            ? (karar) => void eylemKarariniIsle(mesaj.id, karar)
                            : undefined
                        }
                      />
                    )}

                    {mesaj.izOzeti && <AnalizIziPaneli izOzeti={mesaj.izOzeti} />}
                  </article>
                ))}

                {gonderiliyor && canliMetin && (
                  <article className="asistan-mesaj mesaj-asistan">
                    <div className="asistan-mesaj-balon">
                      <AsistanMarkdown icerik={canliMetin} />
                    </div>
                  </article>
                )}
              </>
            )}
          </div>

          <div className="asistan-alt-bolum">
            {sohbetHatasi && (
              <div
                className={
                  sohbetHatasi.durum === 503
                    ? 'uyari-kutu asistan-uyari-kutu'
                    : 'hata-mesaji asistan-sohbet-hata'
                }
                role="alert"
              >
                <div>
                  {sohbetHatasi.durum === 503 && (
                    <strong>Asistan şu anda kullanılamıyor: </strong>
                  )}
                  {sohbetHatasi.mesaj}
                </div>
                {sohbetHatasi.durum === 503 && (
                  <button
                    type="button"
                    className="dugme ikincil kucuk"
                    onClick={() => modDegistir('mcp')}
                  >
                    MCP moduna geç
                  </button>
                )}
              </div>
            )}

            {bekleyenOnayVar && (
              <div className="asistan-kilit-uyari" role="status">
                Devam etmek için bekleyen eylemi onaylayın veya reddedin.
              </div>
            )}

            <form className="asistan-form" onSubmit={formGonder}>
              <label className="gizli-etiket" htmlFor="asistan-mesaj-kutusu">
                Asistana sorunuzu yazın
              </label>
              <textarea
                ref={mesajKutusuRef}
                id="asistan-mesaj-kutusu"
                rows={2}
                maxLength={MAKS_MESAJ_UZUNLUGU}
                placeholder="Sorunu yaz… (Enter: gönder, Shift+Enter: yeni satır)"
                value={girdiMetni}
                onChange={(olay) => setGirdiMetni(olay.target.value)}
                onKeyDown={tusBasildi}
                disabled={gonderiliyor || bekleyenOnayVar}
              />
              <div className="asistan-form-eylemler">
                <span className="asistan-karakter-sayac">
                  {girdiMetni.length}/{MAKS_MESAJ_UZUNLUGU}
                </span>
                <button
                  type="submit"
                  className="dugme birincil"
                  disabled={
                    gonderiliyor || bekleyenOnayVar || !girdiMetni.trim()
                  }
                >
                  {gonderiliyor ? 'Gönderiliyor...' : 'Gönder'}
                </button>
              </div>
            </form>

            <p className="asistan-dipnot">
              Budgie Asistan yatırım/vergi tavsiyesi vermez.
            </p>
          </div>
        </div>
      </div>
      ) : (
      <div
        id="asistan-panel-mcp"
        role="tabpanel"
        aria-labelledby="asistan-mod-mcp"
        className="asistan-mcp-alani"
      >
        <article className="kart" aria-labelledby="asistan-mcp-basligi">
          <p className="kucuk-etiket">Harici Yapay Zekâ Bağlantısı</p>
          <h1 id="asistan-mcp-basligi" className="asistan-mcp-baslik">
            MCP Bağlantı Özeti
          </h1>
          <p className="aciklama">
            Kendi Gemini / Antigravity ortamınızdan Budgie sunucusuna{' '}
            <strong>%100 salt-okunur</strong> bağlanın. Sunucu tarafında Gemini
            API anahtarı gerekmez; hesap, işlem, bütçe ve tekrarlayan kurallar
            üzerinde hiçbir ekleme, değiştirme veya silme yapılmaz.
          </p>

          <div className="mcp-alt-kutu asistan-mcp-adres-kutu">
            <div className="mcp-bolum-etiket">
              <span>MCP sunucu adresi (Streamable HTTP)</span>
              <button
                type="button"
                className="dugme ikincil kucuk"
                onClick={() => void mcpAdresiniKopyala()}
              >
                {adresKopyalandi ? 'Kopyalandı' : 'Adresi kopyala'}
              </button>
            </div>
            <code className="mcp-kod-satir">{mcpSunucuAdresi}</code>
            {adresKopyaHatasi && (
              <div className="hata-mesaji" role="alert">
                {adresKopyaHatasi}
              </div>
            )}
          </div>

          <ol className="asistan-mcp-adimlar">
            <li>Aşağıdaki karttan yeni bir salt-okunur erişim anahtarı oluşturun.</li>
            <li>
              Hazır JSON bloğunu <code>~/.gemini/config/mcp_config.json</code>{' '}
              dosyasına yapıştırıp Antigravity&apos;de MCP sunucularını yenileyin.
            </li>
            <li>
              Antigravity veya Gemini üzerinden bakiyelerinizi, bütçelerinizi ve
              harcama trendlerinizi doğrudan sorgulayın.
            </li>
          </ol>
        </article>

        <McpAnahtarlariKarti />

        <article className="kart" aria-labelledby="mcp-araclar-basligi">
          <h2 id="mcp-araclar-basligi">
            Kullanılabilir Araçlar ({MCP_ARACLARI.length}) ve Hazır Prompt&apos;lar ({MCP_PROMPTLARI.length})
          </h2>
          <p className="aciklama">
            Tüm araçlar <code>readOnlyHint: true</code> olarak işaretlidir ve
            yalnızca anahtar sahibi kullanıcının kendi verilerine erişir.
          </p>

          <div className="asistan-mcp-arac-izgara">
            <div className="mcp-alt-kutu">
              <h3 className="mcp-liste-baslik">Salt-okunur araçlar</h3>
              <ul className="asistan-mcp-referans-liste">
                {MCP_ARACLARI.map((arac) => (
                  <li key={arac.ad}>
                    <code>{arac.ad}</code>
                    <span>{arac.aciklama}</span>
                  </li>
                ))}
              </ul>
            </div>

            <div className="mcp-alt-kutu">
              <h3 className="mcp-liste-baslik">Hazır prompt şablonları</h3>
              <ul className="asistan-mcp-referans-liste">
                {MCP_PROMPTLARI.map((prompt) => (
                  <li key={prompt.ad}>
                    <code>{prompt.ad}</code>
                    <span>{prompt.aciklama}</span>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </article>
      </div>
      )}
    </section>
  )
}
