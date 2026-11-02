# Fişten gider — Tesseract.js

## Kullanım

1. Giriş yap ve bir TL hesabı oluştur.
2. **Fişten gider** bölümünde JPEG/PNG/WebP fotoğraf seç, **Fişi oku** düğmesine bas.
3. İşletme, tarih, toplam ve kategori önerilerini fişle karşılaştır. Okunamayan veya çelişkili toplam boş bırakılır; sıfıra dönüştürülmez.
4. Ödeme hesabını seç ve **Mevcut giderlerle eşleştir** düğmesine bas. Aynı hesap/tutar ve ±3 gün içindeki gider veya sınıflandırılmamış hareketler önerilir. Bu basit aday araması, eşleşme kanıtı değildir.
5. Var olan gideri veya yeni gider oluşturmayı seç; alanları kontrol ettiğini işaretle ve onayla.
6. Gider listesi ve raporlar güncellenir. Görsel ve okunan metin işlem ayrıntısında bulunur.

Kart borcu ödemeleri, yatırım ve transfer kayıtları fiş alışverişi olarak eşleştirilmez. Bir kart alışverişi için doğru kart hesabını seçmek gerekir; toplu kart borcu ödemesine bağlama. Bu sürümde hesaplar TL cinsindedir.

## Kurulum / Pages

Depo kökünde bir kez:

```powershell
npm.cmd ci --ignore-scripts
npm.cmd run prepare:ocr
```

Linux/CI ortamında `npm ci --ignore-scripts` ve `npm run prepare:ocr` kullanılır. Tesseract.js 7.0.0 ve tur/eng veri paketleri kilit dosyasında sürümlüdür. Hazırlama scripti JS, Web Worker, WASM ve dil modellerini `frontend/vendor/ocr/` içine kopyalar. Bu dizin Git'e eklenmez; Pages CI'da yeniden üretilir. Lisans metinleri de pakete girer.

Dil modelleri ilk okumada yüklenir ve Tesseract'ın model önbelleğinde tutulabilir. Ağır modeller uygulama açılışında önceden indirilmez. Tesseract dosyaları aynı site kaynağından sunulur; dış OCR sağlayıcısına fotoğraf gönderilmez. Onaydan sonra fiş görseli ve metni normal Budgie API/veri deposuna gönderilir. Metin, finansal alanlar ve fotoğraf tarayıcıdaki kalıcı uygulama önbelleğine yazılmaz; sayfa yenileme veya çıkış kaydedilmemiş taslağı kaybettirir.

CSP yalnızca aynı kaynaktan Web Worker'a ve WebAssembly derlemesine izin verecek şekilde genişletildi; genel `unsafe-eval`/`unsafe-inline` kullanılmaz. Pages proje alt yolunda varlık adresleri `document.baseURI` üzerinden çözülür. Statik paketleyici OCR varlıklarını hash listesine göre doğrular ve yalnızca izinli dosyaları kopyalar.

## Veri ve tekrar koruması

OCR sonucunun mali etkisi onaydan önce yoktur. Yeni `/receipt-expenses` isteği, kayıt/fiş/metin bağını tek DB transaction'ında kurar. Görsel saklanamazsa gider de geri alınır. Görsel deposu ile veritabanı arasında dağıtık transaction yoktur; DB commit sonrası ağ kesintileri ve depolama temizliği yine işletim kontrolü gerektirir.

- İstek anahtarı ağ hatası sonrası aynı formdan tekrar denemeyi idempotent yapar.
- Aynı görsel baytlarının kullanıcı kapsamında tekrar kaydı reddedilir. Kırpılmış, yeniden çekilmiş veya yeniden kodlanmış fotoğraf farklı hash üretir; bu yöntem tüm mükerrer alışverişleri bulamaz.
- Mevcut işlem seçilirse hesap, tarih aralığı, negatif tutar ve işlem türü sunucuda yeniden kontrol edilir. Kart ödemesi reddedilir. Orijinal banka açıklaması korunur.
- OCR metni güvenilmeyen kullanıcı verisidir; HTML olarak çalıştırılmaz. Metnin doğru olduğunu yalnızca Tesseract güven puanı garanti etmez.
- Ürün satırları okunmuş metinde bulunabilir; otomatik ürün/kategori bölüştürmesi bu sürümde yoktur. Kategori yalnızca basit anahtar sözcük önerisidir.

Şema v2: `receipt_captures` ve `schema_migrations` tabloları açılışta idempotent olarak eklenir; mevcut kolonlar ve hareketler değiştirilmez. PostgreSQL'de yeni tablolar da özel şemada RLS ile kapalıdır. Canlı güncellemeden önce yedek al.

## Görüntü ve okuma kalitesi

**Görüntüyü düzelt** alanından yüzde bazlı kenar kırpma, 0/90/180/270° yön ve ±10° ince açı ayarlanır. Önizleme güncellenerek kontrol edilir. Okuma sırasında ±6° küçük eğiklik, satır izdüşümlerindeki iyileşmeye göre otomatik düzeltilebilir; bu sezgisel yöntem kapatılabilir. Perspektif veya kıvrılmış kağıt düzeltmesi uygulanmaz.

Görüntü OCR için en fazla 6 milyon piksele ölçeklenir; küçük kırpılmış alanlar en fazla 2 kat büyütülür ve beyaz kenarlık eklenir. İlk okuma renkli görüntüde tek blok düzeniyle çalışır. Alan eksikliği veya düşük puanda ikinci okuma uyarlanabilir eşiklenmiş görüntü ve otomatik sayfa düzeniyle denenir. **Zor fiş** iki okumayı zorunlu kılar. En fazla iki okuma ve tek worker kullanılır; model eğitimi veya ücretli API yoktur.

Alan seçiminde toplam etiketleri, satır/kelime kutuları ve alan puanları kullanılır. Sayısal bağlamdaki O/0 ve I/1 düzeltmeleri uyarılır. İki haneli yıl, geçerli gün/ay ve çelişen tarihler kontrol edilir. Adres/telefon/vergi/karşılama satırları işletme adayından çıkarılır. İki okuma farklı toplam veya tarih bulursa alan boş bırakılır. Düşük alan puanlarında otomatik doldurma kısıtlanır. Puanlar doğruluk olasılığı değildir; eşikler gerçek fişlerle kalibre edilmelidir.

Orijinal fotoğraf onaydan sonra saklanır; düzeltmeler OCR girdisine uygulanır. Tekrar kayıt kontrolü orijinal baytları temel alır. Yenileme kaydedilmemiş fotoğraf ve düzeltme ayarlarını kaybettirir.

## Kontroller

```powershell
npm.cmd test
node scripts/smoke_ocr.cjs
.\.venv\Scripts\python.exe -m pytest backend/tests -q
```

17 arka uç testi, 15 kalite/ayrıştırıcı testi ve gerçek Tesseract motoruyla sentetik fiş testi çalıştırılır. Browser testi: fotoğraf → gerçek WASM OCR → alanların dolması → eşleştirme → onay → gider listesi. Test görüntüsü sentetiktir; bulanık/katlanmış gerçek Türkçe fişlerde doğruluk iddiası oluşturmaz. Hedef Android cihazlarda performans ve gerçek fiş örnekleri ayrıca ölçülmeli.

Kaynak: [Tesseract.js API](https://github.com/naptha/tesseract.js/blob/master/docs/api.md).
