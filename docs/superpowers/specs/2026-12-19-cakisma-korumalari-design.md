# Budgie Çakışma Korumaları ve Döküm ↔ Tekrarlayan İşlem Eşleştirme Tasarımı

**Tarih:** 2026-12-19  
**Durum:** Onaylandı  
**Kapsam:** Arka uç (FastAPI + SQLAlchemy + SQLite), ön yüz (React + TypeScript), testler ve mimari/ER belgeleri.

---

## 1. Amaç ve Gerekçe

Kullanıcı bir tekrarlayan işlem tanımladığında (ör. `30.000 TL` veya `40.000 TL` kira getirisi) ve ardından banka hesap dökümünü yüklediğinde, aynı finansal hareketin hem tekrarlayan kural tarafından üretilen işlemden hem de banka dökümünden iki kez hesaplamalara katılmasını önlemek gerekir. Buna ek olarak uygulamadaki diğer mükerrer kayıt ve eşzamanlılık açıkları (çift tekrarlayan kural, paralel isteklerde çift otomatik üretim, aynı ad+tür özel kategori ve yönetim panelinde tekrarlayan kullanım sayımı) kapatılır.

## 2. Hedefler, Kapsam Dışı ve Kaçınılacaklar

### Hedefler
- Banka dökümü veritabanına yazılmadan önce tekrarlayan işlem kurallarıyla olası çakışmaları (aynı yön + **birebir tutar eşleşmesi** *veya* **açıklama/kategori anahtar kelime örtüşmesi**) tespit edip kullanıcıyı uyarmak.
- Açıklaması tamamen boş olsa bile tutarı aynı olan döküm satırını (ör. açıklamasız `40.000 TL` gelir ↔ `40.000 TL` kira getirisi) eşleştirme adayı olarak göstermek.
- Kullanıcının seçtiği döküm satırlarını `"Eşlendi"` olarak kaydetmek; bu satırları **İşlemler** ekranında görünür tutmak ancak **hesap bakiyesi, aylık rapor, bütçe doluluğu, özet ve aktarım toplamlarına sayısal olarak katmamak**.
- Kullanıcının eşleştirme kararını sonradan **İşlemler** sayfasından değiştirebilmesi (eşleşmeyi kaldırma veya sonradan bir tekrarlayan kuralla eşleştirme).
- Tekrarlayan kural çift tanımlama (`409`), eşzamanlı üretim çift kaydı (veritabanı tekilliği + savepoint), özel kategori tekrarı (`409`) ve yönetim panelinde `TekrarlayanIslem` kullanım sayımı eksiklerini kapatmak.
- ER diyagramı, modül mimarisi, akışlar/kabul ölçütleri ve `README.md` belgelerini güncellemek.

### Kapsam Dışı (Non-goals)
- Elle girilen aynı gün/tutarlı olağan harcamaları (ör. iki ayrı kahve) engellemek.
- Kullanıcı onayı olmadan otomatik/sessiz eşleştirme yapmak.

### Kaçınılacaklar (Anti-goals)
- Eşlenmiş döküm satırının bağlı olduğu tekrarlayan kural sonradan silindiğinde satırın sessizce tekrar hesaplamalara girmesi.
- Önizleme yapmadan doğrudan “İşlemleri aktar” denildiğinde çakışma adaylarının kullanıcıya sorulmadan veritabanına yazılması.
- Aylık raporun (E3) tek SQL sorgusu özelliğinin bozulması.

## 3. Değerlendirilen Yaklaşımlar

| Yaklaşım | Özet | Ödünleşim | Karar |
| --- | --- | --- | --- |
| **Yaklaşım A** | `islemler` tablosuna `tekrarlayan_islem_id`, `tekrarlayan_ay`, `eslendi`, `eslesen_tekrarlayan_id` alanları + tüm çakışma korumaları | Şemada `islemler` tablosu güncellenir (gerçek üretim verisi olmadığı için güvenle yeniden oluşturulabilir); E3 tek-SQL rapor ve bakiye sorguları sade kalır (`Islem.eslendi.is_(False)`). | **Seçildi** |
| **Yaklaşım B** | Yalnızca tekrarlayan + döküm eşleştirme (kategori ve yönetim hariç) | Daha dar değişiklik; ancak kategori/yönetim çakışma eksikleri açık kalır. | Elendi |
| **Yaklaşım C** | Ayrı `islem_eslesmeleri` ve `tekrarlayan_uretimleri` tabloları | `islemler` değişmez; ancak E3 tek-SQL rapor ve bakiye sorguları `NOT EXISTS`/ekstra join ile karmaşıklaşır. | Elendi |

## 4. Veritabanı Tasarımı (`sunucu/app/modeller.py`)

`islemler` tablosuna eklenen sütun ve kısıtlar:

- `tekrarlayan_islem_id` (`INTEGER NULL`, `FK -> tekrarlayan_islemler.id ON DELETE SET NULL`): Otomatik üretilen işlemin kaynak kuralı.
- `tekrarlayan_ay` (`VARCHAR(7) NULL`, `YYYY-AA` `CHECK` kısıtı): Otomatik üretimin ait olduğu takvim ayı.
- `UniqueConstraint("tekrarlayan_islem_id", "tekrarlayan_ay", name="uq_islemler_tekrarlayan_ay")`: SQLite'da `(NULL, NULL)` çoklu kayda izin verirken aynı kuralın aynı ay için paralel isteklerde ikinci kez üretilmesini engeller.
- `eslendi` (`BOOLEAN NOT NULL DEFAULT 0`): `True` ise kayıt listede **"Eşlendi"** olarak görünür ve tüm sayısal hesaplamalardan hariç tutulur.
- `eslesen_tekrarlayan_id` (`INTEGER NULL`, `FK -> tekrarlayan_islemler.id ON DELETE SET NULL`): Döküm/elle işlemin eşleştirildiği tekrarlayan kural. Kural silinse dahi `eslendi=True` korunur.
- `CheckConstraint("NOT (tekrarlayan_islem_id IS NOT NULL AND eslendi = 1)", name="ck_islemler_otomatik_eslenemez")`: Otomatik üretilmiş işlemin kendisinin eşlendi işaretlenmesini engeller.
- İndeksler: `ix_islemler_kullanici_eslendi_tarih (kullanici_id, eslendi, tarih)` ve `ix_islemler_eslesen_tekrarlayan_id (eslesen_tekrarlayan_id)`.

> **Not:** `Islem` üzerinde `tekrarlayan_islemler.id` sütununa iki ayrı FK olduğu için SQLAlchemy `relationship()` tanımlanmaz; gerektiğinde sorgular açık `outerjoin` ile bağlanır.

## 5. Banka Dökümü ↔ Tekrarlayan Eşleştirme Akışı

1. **Aday tespiti (`sunucu/app/ice_aktarma.py`):**
   - Mükerrer (`mukerrer == True`) olmayan her satır, kullanıcının aynı yöndeki (`gelir`/`gider`) etkin (veya daha önce üretilmiş) tekrarlayan kurallarıyla karşılaştırılır.
   - **Tutar eşleşmesi (`tutar`):** `satir.tutar_kurus == kural.tutar_kurus` (açıklama boş olsa bile tetiklenir).
   - **Açıklama eşleşmesi (`aciklama`):** Türkçe normalleştirme sonrası kuralın açıklama ve kategori adındaki anlamlı kelimeler (3+ karakter, genel banka sözcükleri hariç) satır açıklamasında geçiyorsa tetiklenir.
   - İkisi birden tutuyorsa `tutar_ve_aciklama` önceliklendirilir.
2. **Önizleme (`POST /hesaplar/{id}/dokumler/onizle`):**
   - Her satırda `tekrarlayanAdaylari` listesi ve yanıtta `tekrarlayanUyariSayisi` döner.
3. **Aktarım (`POST /hesaplar/{id}/dokumler`):**
   - İsteğe bağlı form alanları: `eslesmeler` (JSON `{"<satirNo>": <tekrarlayanId>}`) ve `uyarilariOnayla` (`bool`, varsayılan `false`).
   - Aday uyarısı varsa ve `uyarilariOnayla=false` ise veritabanına yazmadan `409 Conflict` döner.
   - Eşlenen satırlar `eslendi=True, eslesen_tekrarlayan_id=<id>` ile kaydedilir; `toplamGelirKurus`/`toplamGiderKurus` dışındadır; yanıtta `eslenenSayisi` döner.
4. **Arayüz (`DokumYuklemeSayfasi.tsx`):**
   - Doğrudan “İşlemleri aktar”a basıldığında önce önizleme kontrol edilir; uyarı varsa aktarım durdurulup eşleştirme seçimi açılır.
   - Önerilenleri tek tıkla eşleştirme/temizleme, satır bazlı eşleşme nedeni rozeti ve canlı toplam özeti sunulur.

## 6. Sonradan Eşlenme Durumunu Değiştirme

- `PATCH /islemler/{islem_id}/eslesme`: `{"eslendi": bool, "tekrarlayanIslemId": number | null}`.
  - Yalnızca işlemin sahibi (`404`).
  - Otomatik üretilen tekrarlayan işlem eşlenemez (`422`).
  - Verilen `tekrarlayanIslemId` kullanıcıya ait (`404`) ve işlemle aynı türde (`422`) olmalıdır.
  - `eslendi=false` yapıldığında `eslesen_tekrarlayan_id=None` olur ve işlem hesaplamalara hemen geri dahil olur.
- `GET /islemler` ve `GET /islemler/disa-aktar`: `eslendi` süzgeci desteklenir; CSV çıktısına `durum` (`normal`/`eslendi`) sütunu eklenir.
- `IslemlerSayfasi.tsx`: **Durum** süzgeci, `"Eşlendi"` rozeti + bağlı kural adı + `"Hesaplamaya dahil değil"` notu, `"Eşleşmeyi kaldır"` ve `"Eşleştir"` satır içi işlemleri.

## 7. Sayısal Hesaplamalardan Hariç Tutma

- `HesapServisi._bakiye_sorgusu` (`hesaplar.py`): `Islem.eslendi.is_(False)` filtresi.
- `RaporServisi.aylik_ozet` (`raporlar.py`): Tek SQL `outerjoin(Islem, ...)` koşuluna `Islem.eslendi.is_(False)` filtresi (E3 tek-SQL özelliği korunur).
- `OzetSayfasi.tsx`: Bu iki uç noktadan beslendiği için doğrudan tutarlı çalışır.

## 8. Ek Çakışma Korumaları

1. **Eşzamanlı tekrarlayan üretim (`tekrarlayan.py`):** `begin_nested()` savepoint + `IntegrityError` yakalama ve `uq_islemler_tekrarlayan_ay` tekilliği.
2. **Yinelenen tekrarlayan kural (`tekrarlayan.py`):** Aynı kullanıcı/hesap/kategori/gün/tutar/normalleştirilmiş açıklama ve kesişen `[baslangic_ayi, bitis_ayi]` için `409 Conflict`.
3. **Yinelenen özel kategori (`kategoriler.py`):** Aynı tür ve `casefold()` adla erişilebilir kategori (varsayılan veya kullanıcının kendi özel kategorisi) varsa `409 Conflict`.
4. **Yönetim kategori kullanım sayımı (`yonetim.py`):** `TekrarlayanIslem` kayıt sayısı da hesaplanır (`tekrarlayanSayisi`), tür değişikliği ve silmede `409` ile tutarlı biçimde engellenir.

## 9. Güncellenecek Belgeler ve Diyagramlar

- `docs/er-diyagrami.md`
- `docs/budgie-modul-mimarisi.md`
- `docs/akislar-ve-kabul-olcutleri.md`
- `README.md`
