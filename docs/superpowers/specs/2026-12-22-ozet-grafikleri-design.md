# Budgie Özet Ekranı Grafikleri — Tasarım Dokümanı

**Tarih:** 2026-12-22  
**Durum:** Onaylandı (Yaklaşım A)

## Amaç ve Kapsam
Budgie'nin **Özet** ekranını (`istemci/src/sayfalar/OzetSayfasi.tsx`) kullanıcının bütçe durumunu tek bakışta okuyabileceği 4 etkileşimli, gerçek veriye dayalı (mock'suz) görsel grafikle güçlendirmek.

### Hedefler
1. **Kategori Bazlı Harcama Dağılımı (Donut / Halka Grafik):** Mevcut `GET /raporlar/aylik` (`kategoriHarcamalari`, `toplamGiderKurus`) verisiyle seçili ayın gider dağılımını gösterir; merkezde toplam gideri yazar, 6'dan fazla kategori varsa kalanları "Diğer" altında toplar ve dilime/lejanta tıklayınca ilgili kategorinin filtrelenmiş işlem listesine yönlendirir.
2. **Bütçe vs. Gerçekleşen Harcama (Yatay Karşılaştırmalı Çubuk Grafik):** Mevcut `GET /raporlar/aylik` (`butceDurumlari`) verisiyle tanımlı bütçe sınırlarını ve fiili harcamaları (normal/uyarı/aşım renkleriyle) yan yana karşılaştırır.
3. **Son 6 Ay Gelir, Gider ve Net Akış (Gruplu Çubuk + Net Çizgi Grafik):** Yeni `GET /raporlar/grafikler?ay=YYYY-AA&aySayisi=6` uç noktasından gelen gerçek aylık toplamlarla son 6 ayın gelir, gider ve net tutar eğilimini gösterir.
4. **Seçili Ay Günlük Harcama Temposu (Alan / Çizgi Grafik):** Aynı `GET /raporlar/grafikler` yanıtındaki `gunlukHarcamalar` ile ayın 1'inden son gününe kadar günlük harcama ve kümülatif gider akışını gösterir; seçili ayda tanımlı bütçe varsa toplam bütçe sınırını kesikli referans çizgisiyle belirtir.

### Kapsam Dışı (Non-Goals)
- Mevcut `GET /raporlar/aylik` JSON sözleşmesini veya E3 tek-SQL sorgusu garantisini değiştirmek.
- Harici/mock veri kullanmak veya yeni veritabanı tablosu/migrasyonu açmak.
- Özet ekranı dışındaki sayfalara grafik eklemek.

## Kısıtlar
- Tüm parasal hesaplamalar sunucuda tam sayı kuruş (`*_kurus`) üzerinden yapılır; `Islem.eslendi == False` olan kayıtlar dahil edilir.
- `GET /raporlar/grafikler` çağrısında da vadesi gelmiş tekrarlayan işlemler (`vadesi_gelenleri_uret()`) üretilir ve kullanıcı izolasyonu (`mevcut_kullanici`) zorunludur.
- İstemcide `npm run typecheck`, `npm run lint`, `npm run build` ve sunucuda `pytest -v` eksiksiz geçmelidir.

## Yaklaşımlar
- **Yaklaşım A — `recharts` + Yeni `GET /raporlar/grafikler` Uç Noktası (Seçilen):** React 19 uyumlu declarative SVG grafik kütüphanesi (`recharts`), responsive konteyner ve hazır etkileşimli tooltip'ler sağlar; mevcut `/raporlar/aylik` testlerini ve E3 tek-SQL kuralını korur.
- **Yaklaşım B — Sıfır Bağımlılık Özel SVG Bileşenleri + Yeni `GET /raporlar/grafikler`:** Ek paket eklemez ancak eksen ölçekleme, çoklu seri (çubuk+çizgi) ve responsive tooltip yerleşimi elle yazıldığı için bakım maliyeti yüksektir.

## Teknik Tasarım Özeti
- **Backend (`sunucu/app/raporlar.py`):**
  - `GET /raporlar/grafikler?ay=YYYY-AA&aySayisi=6` (`aySayisi`: 2..12, varsayılan 6).
  - `aylik_trend`: Seçili ayı bitiş alarak geriye `aySayisi` ay boyunca SQL `GROUP BY` ile toplanan `ay`, `toplamGelirKurus`, `toplamGiderKurus`, `netKurus` listesi (işlemsiz aylar 0 ile doldurulur).
  - `gunluk_harcamalar`: Seçili ayın ilk gününden son gününe kadar SQL `GROUP BY Islem.tarih` ile toplanan `tarih`, `gun`, `giderKurus`, `kumulatifGiderKurus` listesi.
- **Frontend (`istemci/`):**
  - `recharts` paketi kurulur.
  - `istemci/src/tipler/rapor.ts` ve `istemci/src/api/raporlar.ts` içine `GrafikRaporu` tipleri ve `grafikRaporuGetir` fonksiyonu eklenir.
  - `istemci/src/bilesenler/grafikler/` altında 4 odaklı, erişilebilir ve boş-durum destekli grafik bileşeni oluşturulur:
    - `KategoriDagilimGrafigi.tsx`
    - `ButceKarsilastirmaGrafigi.tsx`
    - `AylikTrendGrafigi.tsx`
    - `GunlukHarcamaGrafigi.tsx`
  - `OzetSayfasi.tsx` seçili ay değiştiğinde `aylikRaporGetir` ve `grafikRaporuGetir` çağrılarını yapar; grafikler Budgie'nin mevcut yeşil/beyaz tema paletiyle (`index.css`) bütünleşik yerleşir.
