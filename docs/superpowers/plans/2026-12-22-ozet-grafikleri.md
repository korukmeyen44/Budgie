# Budgie Özet Ekranı Grafikleri — Uygulama Planı

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans or superpowers:subagent-driven-development to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Budgie özet ekranına gerçek veritabanı verileriyle çalışan 4 etkileşimli bütçe grafiği (kategori donut, bütçe vs gerçekleşen çubuk, son 6 ay gelir/gider/net trend, günlük kümülatif harcama) eklemek.

**Architecture:** Mevcut `GET /raporlar/aylik` sözleşmesine ve E3 tek-SQL kuralına dokunmadan `sunucu/app/raporlar.py` içine `GET /raporlar/grafikler?ay=YYYY-AA&aySayisi=6` uç noktası eklenir. İstemcide `recharts` ile 4 modüler bileşen (`istemci/src/bilesenler/grafikler/`) oluşturulup `OzetSayfasi.tsx` içine entegre edilir.

**Tech Stack:** FastAPI, SQLAlchemy 2, SQLite, pytest, React 19, TypeScript, Vite, Recharts.

**Spec:** `docs/superpowers/specs/2026-12-22-ozet-grafikleri-design.md`

## Global Constraints
- Tüm parasal hesaplamalar sunucuda tam sayı `*_kurus` üzerinden yapılır; `Islem.eslendi == False` kayıtları dahil edilir.
- Mevcut `GET /raporlar/aylik` JSON yapısı ve tek-SQL sorgu kuralı değiştirilmez.
- `GET /raporlar/grafikler` vadesi gelen tekrarlayan işlemleri üretir ve kullanıcı izolasyonu sağlar.
- Tüm yeni kod Budgie'nin Türkçe adlandırma kurallarına ve mevcut renk değişkenlerine uyar.

## Review Focus
- Yıl geçişinde (`2026-02` için geriye 6 ay: `2025-09`..`2026-02`) ay kaydırmanın doğru çalışması.
- Hiç işlemi veya gideri olmayan aylarda grafiklerin sıfır/boş durum mesajı göstermesi (NaN/çökme olmaması).
- `eslendi=True` işlemlerin trend ve günlük harcamalara karışmaması.
- 6'dan fazla gider kategorisinde donut grafiğinin ilk 6 + "Diğer" olarak okunabilir gruplanması.
- Dar/mobil ekranlarda grafik kartlarının taşmadan responsive daralması.

---

### Task 1: Backend `GET /raporlar/grafikler` uç noktası ve testleri

**Files:**
- Modify: `sunucu/app/raporlar.py`
- Test: `sunucu/tests/test_raporlar.py`

**Interfaces:**
- Produces:
  - `GET /raporlar/grafikler?ay=YYYY-AA&aySayisi=6` -> `GrafikRaporuCiktisi` (`ay`, `aySayisi`, `aylikTrend`, `gunlukHarcamalar`)
  - `RaporServisi.grafik_ozeti(self, ay: str, ay_sayisi: int = 6) -> GrafikRaporuCiktisi`

- [ ] **Step 1:** `sunucu/tests/test_raporlar.py` içine `GET /raporlar/grafikler` için birim/API testlerini ekle (6 aylık trend + yıl geçişi + boş aylar, günlük kümülatif gider, `eslendi=True` hariç tutma, kullanıcı izolasyonu, geçersiz `ay`/`aySayisi` 422).
- [ ] **Step 2:** `pytest tests/test_raporlar.py -k grafik -v` çalıştırıp yeni testlerin başarısız olduğunu doğrula.
- [ ] **Step 3:** `sunucu/app/raporlar.py` içinde `ay_kaydir`, Pydantic çıktı şemaları (`AylikTrendNoktasiCiktisi`, `GunlukHarcamaNoktasiCiktisi`, `GrafikRaporuCiktisi`), `RaporServisi.grafik_ozeti` ve `@router.get("/grafikler")` uç noktasını uygula.
- [ ] **Step 4:** `pytest tests/test_raporlar.py -v` çalıştırıp hem yeni hem mevcut tüm rapor testlerinin (E3 `tek_sql` dahil) geçtiğini doğrula.

### Task 2: `recharts` kurulumu, istemci tipleri, API ve yardımcılar

**Files:**
- Modify: `istemci/package.json` (`npm install recharts`)
- Modify: `istemci/src/tipler/rapor.ts`
- Modify: `istemci/src/api/raporlar.ts`
- Modify: `istemci/src/yardimcilar/para.ts`
- Modify: `istemci/src/yardimcilar/tarih.ts`

**Interfaces:**
- Produces:
  - `AylikTrendNoktasi`, `GunlukHarcamaNoktasi`, `GrafikRaporu` (`istemci/src/tipler/rapor.ts`)
  - `grafikRaporuGetir(belirtec: string, ay: string, aySayisi?: number): Promise<GrafikRaporu>` (`istemci/src/api/raporlar.ts`)
  - `kurustanKisaTlBicimle(kurus: number): string` (`istemci/src/yardimcilar/para.ts`)
  - `kisaAyEtiketiBicimle(ay: string): string` (`istemci/src/yardimcilar/tarih.ts`)

- [ ] **Step 1:** `istemci/` dizininde `npm install recharts` çalıştır.
- [ ] **Step 2:** Tip, API ve kısa biçimlendirici yardımcı fonksiyonları ekle.
- [ ] **Step 3:** `npm run typecheck` ile tip doğruluğunu kontrol et.

### Task 3: Dört etkileşimli grafik bileşeni

**Files:**
- Create: `istemci/src/bilesenler/grafikler/KategoriDagilimGrafigi.tsx`
- Create: `istemci/src/bilesenler/grafikler/ButceKarsilastirmaGrafigi.tsx`
- Create: `istemci/src/bilesenler/grafikler/AylikTrendGrafigi.tsx`
- Create: `istemci/src/bilesenler/grafikler/GunlukHarcamaGrafigi.tsx`

- [ ] **Step 1:** `KategoriDagilimGrafigi.tsx` (Donut + merkez toplam gider + ilk 6 & Diğer + işlem bağlantısı) bileşenini yaz.
- [ ] **Step 2:** `ButceKarsilastirmaGrafigi.tsx` (Yatay çift çubuk: bütçe sınırı vs harcanan, durum renkli) bileşenini yaz.
- [ ] **Step 3:** `AylikTrendGrafigi.tsx` (Son 6 ay Gelir/Gider çubuk + Net çizgi `ComposedChart`) bileşenini yaz.
- [ ] **Step 4:** `GunlukHarcamaGrafigi.tsx` (Günlük harcama çubuk + kümülatif alan/çizgi + opsiyonel toplam bütçe referans çizgisi) bileşenini yaz.

### Task 4: `OzetSayfasi.tsx` entegrasyonu ve stil

**Files:**
- Modify: `istemci/src/sayfalar/OzetSayfasi.tsx`
- Modify: `istemci/src/index.css`

- [ ] **Step 1:** `OzetSayfasi.tsx` içinde `grafikRaporuGetir(belirtec, aktifAy, 6)` çağrısını, yükleme/hata/yenileme durumlarını ve 4 grafik bileşenini yerleştir.
- [ ] **Step 2:** `istemci/src/index.css` içine `.grafik-izgara`, `.grafik-karti`, `.grafik-kapsayici`, `.donut-yerlesim`, `.donut-lejant`, `.grafik-ipucu` ve mobil media query stillerini ekle.

### Task 5: Tam doğrulama

- [ ] **Step 1:** `sunucu/` altında `.\.venv\Scripts\python.exe -m pytest -v` çalıştır.
- [ ] **Step 2:** `istemci/` altında `npm run typecheck`, `npm run lint`, `npm run build` çalıştır.
