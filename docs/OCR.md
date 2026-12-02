# Fişten gider — PaddleOCR

OCR, kendi FastAPI sunucunda CPU üzerinde çalışır. Türkçe için PP-OCRv5 mobil metin tespiti ve Latin metin tanıma modeli kullanılır. Eğitim, GPU veya ücretli OCR API anahtarı gerekmez. Ön yüzde OCR paketi/modeli yoktur.

## Kurulum

Depo kökünde (Python 3.13, Windows x64):

```powershell
.venv\Scripts\python.exe -m pip install -r backend/requirements-ocr.txt
Set-Location backend
..\.venv\Scripts\python.exe -m budgie.ocr
..\.venv\Scripts\python.exe -m uvicorn budgie.app:app --host 127.0.0.1 --port 8000 --no-access-log
```

İlk hazırlamada resmi Paddle modelleri indirilir, sonraki açılışlarda önbellekten kullanılır. Windows'ta varsayılan model önbelleği depo kökündeki `.local/paddle-models` dizinidir. `PADDLE_PDX_CACHE_HOME` ile başka bir yazılabilir dizin seçilebilir. Varsayılan model kaynağı BOS'tur. Normal API testleri model indirmez; gerçek motor testi ayrıca çalıştırılır.

## Kullanım

1. Giriş yap, TL hesabını oluştur ve **Fişten gider** bölümünde JPEG/PNG/WebP seç (en fazla 8 MB).
2. Gerekirse kenarları kırp, yönü/ince açıyı düzelt. Küçük otomatik eğiklik düzeltmesi korunur.
3. **Fişi oku** ile hazırlanmış görüntü yetkili Budgie API'sine gönderilir. Belirsiz alanlarda kontrast artırılarak ikinci okuma yapılır.
4. İşletme, tarih, toplam ve kategoriyi fişle karşılaştır. Eksik veya çelişkili toplam sıfıra dönüştürülmez; düzeltmen için boş kalır.
5. **Mevcut giderlerle eşleştir** ile aynı hesap/tutar ve ±3 günlük adayları incele. Bankadan gelen aynı harcamaya fişi bağlayabilir veya yeni gider oluşturabilirsin.
6. Onay kutusunu işaretleyip kaydet. Gider ve fiş ancak bu adımda kalıcı kayda girer.

Kart borcu ödemeleri, yatırım ve transfer kayıtları alışveriş fişiyle eşleştirilmez. Kart alışverişi için doğru hesabı seç; toplu kart borcu ödemesine bağlama.

## Veri ve kaynak kullanımı

- `POST /ocr/recognize` oturum gerektirir. Okuma sırasında görüntü/metin veritabanına veya dosyaya kaydedilmez. Paddle modellerine fiş değil, yalnızca model indirme isteği gider. Görüntü işlem belleğinde çözülür.
- Ön işleme tarayıcıda yapılır; API 8 MB ve 6,5 MP sınırı uygular. Tarayıcı uygulama önbelleğine fiş veya finansal metin yazılmaz.
- Tek süreçte bir model ve aynı anda bir okuma vardır. Yoğunken 429 döner; kullanıcı başına 12 okuma/dakika sınırı vardır. İkinci geçiş de bir okumadır.
- İptal, tarayıcı isteğini ve sonuç kullanımını durdurur. Başlamış yerel CPU çıkarımı kesilmez; bitene kadar model meşgul olabilir. 180 saniyelik arayüz zaman aşımı vardır.
- Paddle puanı doğruluk yüzdesi değildir. OCR metni güvenilmeyen veri olarak escape edilir. İki okumanın aynı hatayı yapması mümkündür; kullanıcı onayı zorunludur.
- GitHub Pages yalnızca ön yüzü sunar. PaddleOCR için RAM/CPU sağlayan API sunucusu gerekir. Docker gerekli Linux kütüphanelerini ve OCR paketlerini kurar. Modeller ilk okumada indirilebilir; üretimde önceden hazırlamak önerilir.
- Render Free şablonunda `OCR_ENABLED=false` bırakılmıştır. Bu donanımda PaddleOCR başarımı doğrulanmadı. Uygun kaynaklı sunucuda ölçümden sonra `true` yap; varsayılan yerel geliştirmede etkindir. Model önbelleği geçici diskteyse yeniden kurulumda tekrar indirilir.

## Doğrulama

```powershell
.venv\Scripts\python.exe -m pytest backend/tests -q
npm.cmd test
.venv\Scripts\python.exe scripts/smoke_ocr.py
```

Son komut gerçek PaddleOCR CPU modelleriyle sentetik fiş okur ve mevcut JavaScript ayrıştırıcısında işletme/tarih/250,50 TL toplamını doğrular. Bu bir Türkçe gerçek fiş doğruluk kıyaslaması değildir. Hedef cihaz ve gerçek fiş örnekleri ayrıca ölçülmeli.

Resmi kaynak: [PaddleOCR kullanım ve çıktı alanları](https://www.paddleocr.ai/main/en/version3.x/pipeline_usage/OCR.html).
