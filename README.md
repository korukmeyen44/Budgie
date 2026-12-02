<img width="200" height="200" alt="budgie-icon" src="https://github.com/user-attachments/assets/590b9627-4fda-4717-ab61-38a97d39d1a3" />

# Budgie

Yakın çevreyle kullanım için Türkçe kişisel finans PWA'sı. Statik ön yüz GitHub Pages'te, FastAPI Render'da, kalıcı veriler Supabase PostgreSQL ve private Storage'da çalışacak şekilde hazırlanmıştır.

## Çalışan kapsam

- Tek kullanımlık davetle kayıt, Argon2 parola saklama, süreli ve iptal edilebilir oturumlar.
- Kişiye özel TL hesapları, başlangıç bakiyesi, manuel işlem ve sınıflandırma.
- Gelirler ekranında maaş, kira ve diğer düzenli kaynaklar için aylık TL tutarı, düzenleme ve aylık toplam. Bu tutarlar, gerçekleşen işlemlerden ayrı izlenir ve ZIP dışa aktarımına dahildir.
- Gelirler ekranında seçilen aya ait banka ödemesi önerilir veya elle seçilir. Eşleştirme mevcut banka hareketini gelir olarak işaretler ve yeni işlem oluşturmaz. Bağlantıyı kaldırmak hareketin gelir sınıflandırmasını değiştirmez.
- VakıfBank hesap hareketleri `.xlsx` ve ortak şablonda `.csv` aktarımı.
- Kaydetmeden önizleme; hatalı satırlarda aktarımı durdurma; tekrar yüklemede kayıt kontrolü; aktarımı geri alma.
- Nakit giriş/çıkış raporu, aylık net değişim, tür dağılımı ve sınıflandırılmış gelir/gider.
- Brüt gider/iade/net mutabakatı, kategori ve zaman grafikleri, fiş kapsamı ve seçili döneme ait varsayımsal azaltım senaryoları. Hesaplama sınırları ve testler: [görselleştirme incelemesi](docs/ANALYTICS_REVIEW.md).
- Mevcut işleme fiş görseli bağlama, görüntüleme ve silme. Fiş ikinci bir gider oluşturmaz.
- Kullanıcı verisi ve fişlerini ZIP dışa aktarma; parola doğrulamalı hesap silme.
- Mobil arayüz, PWA manifesti; yalnızca herkese açık uygulama dosyalarını önbelleğe alan service worker.

**PaddleOCR ile fişten gider aktarımı eklendi. Ürün satırı ayrıştırma, AI, bütçe/taksit planlama, canlı yatırım fiyatı ve ZIP geri yükleme henüz uygulanmadı.** Yatırım hareketleri dökümdeki nakit hareketlerinden izlenir; bu ekran toplam portföy veya yatırım kârı değildir.

## Yerelde başlatma (PowerShell)

Depo kökünde:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
Set-Location backend
..\.venv\Scripts\python.exe -m budgie.cli invite
..\.venv\Scripts\python.exe -m uvicorn budgie.app:app --host 127.0.0.1 --port 8000 --no-access-log
```

İlk komutun ürettiği davet kodunu giriş ekranında **Davetle katıl** bölümünde kullan. En az 12 karakterli bir parola seç. Yeni kullanıcı için yeni davet üret. Kod 7 gün geçerli ve tek kullanımlıktır. Davet kodlarını depoya veya herkese açık kayıtlara koyma.

Ayrı terminalde, depo kökünde:

```powershell
python -m http.server 5173 --bind 127.0.0.1 --directory frontend
```

Ön yüz: <http://localhost:5173>. Yerel API: <http://127.0.0.1:8000/docs>.

Yerelde `DATABASE_URL` yoksa SQLite ve `backend/data/` kullanılır. Bu geliştirme içindir. Üretim ortamı kalıcı PostgreSQL ve özel dosya deposu yapılandırılmadan açılmaz. `.env.example` belge niteliğindedir; `.env` kendiliğinden yüklenmez. Değişkenleri süreç ortamına tanımla; gerçek `.env` dosyasını commit etme.

## OCR ile fişten gider

Depo kökünde `.venv\Scripts\python.exe -m pip install -r backend/requirements-ocr.txt` çalıştır. `backend` dizininde `..\.venv\Scripts\python.exe -m budgie.ocr` ile modelleri bir kez hazırla. Ardından **Fişten gider** bölümünden fotoğrafı okut; işletme, tarih, toplam ve kategori önerisini kontrol edip kaydet. OCR kendi FastAPI sunucunda CPU üzerinde çalışır; ücretli OCR API anahtarı gerekmez. Fotoğraf okuma sırasında API’ye gönderilir. Ayrıntılar: [docs/OCR.md](docs/OCR.md).

## İlk aktarım

1. **Hesaplar** ekranında TL hesabını oluştur. İlk dosyada bakiye sütunu varsa başlangıcı şimdilik 0 bırakabilirsin.
2. **Dosya aktarımı** bölümünde doğru hedef hesabı ve dosyayı seç.
3. Önizlemede tarih, adet, tutar ve hata uyarılarını incele.
4. Boş hesapta **başlangıç bakiyesini dökümden al** seçeneğini kontrol et ve onayla.
5. **Genel bakış** toplamlarını kontrol et; **İşlemler** ekranında belirsiz kayıtları sınıflandır.

CSV ortak başlıkları: `Tarih;Tutar;Açıklama`. Türkçe ondalık sayı için `;` ayraç kullan. Şablon: [frontend/sample.csv](frontend/sample.csv). Para çıkışı negatif, giriş pozitif olmalı. `.xls`, PDF ve rastgele bankaya özgü tüm biçimler desteklenmez. Aynı hesapta en eski dökümü önce yükle. İlk sürümde TL dışındaki dosyaları yükleme.

Dosyanın tamamı en fazla 8 MB ve 10.000 işlem olabilir. Ham banka dosyası saklanmaz. Önizleme 30 dakika geçerlidir; sonraki önizleme veya uygulama açılışı süresi dolan kayıtları temizler. Önizleme okunmuş açıklamaları geçici olarak veritabanında içerir. Hatalı satır veya dosya içi bakiye uyuşmazlığı varsa onay işlemi hiçbir satır yazmaz.

## Finansal anlam

- Giriş/çıkış, muhasebesel gelir/gider ile aynı değildir.
- Giden FAST, açıklamadaki amaca göre gider olarak kategorilendirilir. Örneğin kira payı `Konut & Kira`, yemek payı `Yeme içme`, kişisel borç ödemesi `Bireysel Borç Ödemesi` olur. Açıklama yetersizse işlem `Kategorisiz` olarak incelemeye kalır. **Otomatik doldur** seçildiğinde bu çıkışlar kategorisiz gider olarak kaydedilir. Gelen FAST, EFT ve havale için işlem türü ayrıca doğrulanır.
- Kart borcu ödemesi tüketim harcamasına tekrar eklenmez. Alışveriş ayrıntısı için kart ekstresi veya kullanıcı girişi gerekir. Bu sürümde otomatik kart ekstresi ayrıştırıcısı yoktur.
- Kullanıcının `İade` olarak doğruladığı pozitif hareket gelir sayılmaz; seçilen kategorinin giderinden düşülür. Seçili dönemde yalnızca iade varsa net gider negatif görünebilir.
- Yatırım alımı, hesaplar arası transfer ve ATM çekimi ayrı türlerdir.
- Tutarlar tamsayı kuruş olarak tutulur. Yerel banka tarihleri `Europe/Istanbul` kabul edilir.
- İlk ve son ay kısmi dönem olabilir. Son bilinen hesap bakiyesi, güncel banka bakiyesinin otomatik doğrulanması değildir.
- Farklı dökümler arasındaki eksik dönemler ve elle eklenen aynı harcama otomatik uzlaştırılmaz. Manuel kaydı banka kaydıyla tekrar eklememeye dikkat et.
- Tekrar kayıt kontrolü yalnızca banka işlem numarasına dayanmaz. Aynı numara, alım ve vergi gibi farklı hareketlerde bulunabilir. Tamamen aynı görünen gerçek hareketler korunabilsin diye dosya içi tekrar sırası da kullanılır. Kısmi/yeniden biçimlendirilmiş dosyalardaki belirsiz eşleşmeleri kullanıcı kontrol etmelidir.

## Test ve dağıtım

```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests -q
node --check frontend/app.js
node --check frontend/sw.js
```

PostgreSQL testleri için boş, yalnızca test amaçlı veritabanını `TEST_DATABASE_URL` olarak ver. Testler ilgili Budgie test tablolarını temizler; üretim bağlantısı kullanma. GitHub Actions hem SQLite hem PostgreSQL 17 üzerinde test çalıştırır.

Canlı kurulum: [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).
Fazlar ve sürüm kapsamı: [docs/ROADMAP.md](docs/ROADMAP.md).

## Oturum ve dosyalar

Oturum token'ı tarayıcı belleğinde tutulur; localStorage/cookie/URL'ye yazılmaz. Sayfa yenilemek yeniden giriş gerektirir. Çıkış, sunucudaki token'ı iptal eder. Parola unutma işlemi bu pilotta yönetici tarafından yapılır:

```powershell
python -m budgie.cli reset-password --email kullanici@example.com
```

Bu komut yeni parolayı etkileşimli sorar ve tüm oturumları kapatır. Parolayı terminal argümanına yazma. Giriş ve kayıt denemeleri hız sınırına tabidir. Sınırlandırmada bağlantının IP adresi kullanılır; güvenilmeyen `X-Forwarded-For` başlıkları işlenmez. Aynı proxy arkasındaki kullanıcılar sınırı paylaşabilir.

Fişler JPEG, PNG veya WebP olarak alınır; boyut kontrolü ve yeniden JPEG kodlaması uygulanır, EXIF bilgisi kopyalanmaz. Kullanıcı başına 100, işlem başına 5 fiş sınırı vardır. Dosyalar yalnızca yetkili API üzerinden okunur; Supabase bucket herkese açık yapılmamalı. Fiş bağlı aktarımı geri almak için önce fişi kaldırmak gerekir.
