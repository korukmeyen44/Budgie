# Budgie modül mimarisi

| Alan | Değer |
| --- | --- |
| Proje | Budgie · `school-project` |
| Mimari karar | Modüler monolit |
| Karar durumu | Modül sorumlulukları onaylandı |
| İlk geliştirme kontrolü | Kayıt → giriş → hesap oluşturma → elle işlem ekleme → işlemi listede görme |
| İlk banka aktarımı kontrolü | Giriş → banka hesabı profili oluşturma → CSV veya Excel dökümü yükleme → hesaba ait işlemleri görme |

## Mimari karar ve gerekçe

Budgie ilk sürümde tek backend olarak dağıtılır ve ortak bir ilişkisel veritabanı kullanır. İş kuralları modüllere göre ayrılır. Böylece küçük bir ekip tek uygulamayı geliştirip çalıştırırken dosya biçimi, işlem kaydı ve bütçe kuralları ayrı yerlerde değişebilir. Veritabanının paylaşılması, her modülün kendi verisindeki değişiklikleri yönetmesiyle uyumludur.

Bir kullanıcı birden fazla banka hesabı profili oluşturabilir. Bankadan aldığı dökümü seçtiği profile yükler. Dökümün hangi hesaba işleneceği bu seçimden ve Banka Hesapları modülünün yaptığı sahiplik kontrolünden belirlenir.

## Modül sorumlulukları

| Modül | Sorumluluğu ve yönettiği bilgi | Kararın gerekçesi |
| --- | --- | --- |
| **Kimlik** | Kullanıcı kaydı, giriş ve oturum yönetimi. Diğer modüllere oturumdaki kullanıcının kimliğini sağlar. | Giriş ve oturum yönetimi değiştiğinde finans akışları aynı kullanıcı kimliğiyle çalışabilir. |
| **Hesaplar** | Nakit, banka ve kredi hesaplarını ve sahiplik ilişkisini yönetir. Banka hesabı profili, banka türündeki hesaptır. | Döküm yükleme, elle işlem ekleme ve işlem listeleme aynı sahiplik kuralına dayanır. |
| **Kategoriler** | Kişisel ve varsayılan kategorileri yönetir. İşlemler ve Bütçeler, kategorinin erişilebilirliğini ve türünü buradan doğrular. | Kullanıcılar kendi kategorilerini, yöneticiler varsayılan kategorileri yönetir. |
| **İçe Aktarma** | Döküm dosyasını okur, dosyayı ve satırları doğrular, satırları ortak işlem biçimine dönüştürür. Yükleme sonucunu ve varsa satır hatalarını yönetir. | Bir bankanın sütunları, tarih veya tutar biçimi değiştiğinde uyarlama dosyayı yorumlayan modülde kalır. |
| **İşlemler** | Dökümden gelen ve elle girilen gelir ve gider kayıtlarını aynı iş kurallarıyla doğrular, ilgili hesaba kaydeder ve listeler. İlk sürümde aylık gelir ve gider toplamlarını sorgu olarak sunar. | Kayıt kurallarının tek sahibi olur. Aylık özet ve bütçeler aynı kaydedilmiş işlem verisine dayanır. |
| **Bütçeler** | Kullanıcıya ait bütçe limitlerini ve eşik kurallarını yönetir. Eşikleri değerlendirmek için İşlemler’den ilgili harcama toplamını alır. | Bütçe politikası değiştiğinde işlem kayıtlarına veya harcama toplamını üreten kurallara müdahale gerekmez. |
| **Tekrarlayan İşlemler** | Kira, abonelik veya maaş gibi aylık tekrarlayan kuralları yönetir, kesişen dönemli mükerrer kuralları `409` ile engeller ve `uq_islemler_tekrarlayan_ay` + savepoint ile eşzamanlı çift üretim olmadan işlemleri oluşturur. | Dönemsel üretim ve çakışma kuralları tek yerde toplanır. |
| **Yönetim** | Yalnızca `yonetici` rolü için ortak varsayılan kategorileri (`islemSayisi`, `butceSayisi`, `tekrarlayanSayisi` sayaçlarıyla) ve anonim sistem özetini sunar. | Kişisel işlem ve bakiye verilerine dokunmadan sistem düzeyinde bakım sağlar. |

## Modül işbirliği

Modüller birbirinin işlemlerini tanımlı uygulama arayüzleri üzerinden kullanır. Kalıcı kayıtları, ilgili verinin sahibi olan modül değiştirir. İçe Aktarma, hesap sahipliğini Hesaplar üzerinden doğrular ve kayıt için İşlemler’i çağırır. İşlemler, doğrudan kullanıcıdan gelen elle ekleme ve listeleme taleplerinde de Hesaplar’ın sahiplik kontrolünü kullanır. Kimlik, bu giriş noktalarına oturumdaki kullanıcıyı sağlar. Bütçeler, İşlemler’in toplama sorgusunu kullanır.

```mermaid
sequenceDiagram
    actor U as Kullanıcı
    participant I as İçe Aktarma
    participant H as Hesaplar
    participant R as Tekrarlayan İşlemler
    participant T as İşlemler

    U->>I: Seçilen banka hesabına döküm önizle/yükle
    I->>H: Oturumdaki kullanıcı için sahipliği ve banka türünü doğrula
    H-->>I: Sahiplik sonucu
    alt Hesap kullanıcıya ait
        I->>I: Dosya SHA-256 ve satır parmak izi denetimi
        I->>R: Aynı yöndeki kurallarla tutar veya kelime çakışmasını ara
        R-->>I: Tekrarlayan aday listesi (eslesmeNedeni)
        alt Çakışma adayı var ve onay yok
            I-->>U: 409 / Önizleme uyarısı ve eşleştirme seçimi göster
            U->>I: Eşleşmeleri seç ve uyarilariOnayla=true gönder
        end
        I->>T: Normal ve eslendi=true satırlarını kaydet (toplamlara eşlenen katılmaz)
        T-->>I: Kayıt sonucu (eklenen, eşlenen, atlanan)
        I-->>U: Aktarım özeti (sonradan İşlemler'de eşleşme değiştirilebilir)
    else Hesap sahipliği doğrulanamadı
        I-->>U: Yüklemeyi reddet (404)
    end
```

Akış, kullanıcı oturumu doğrulandıktan sonra başlar. Örneğin Excel’deki bir tarih hücresini ortak biçime İçe Aktarma dönüştürür. Dönüştürülen işlemin kayıt kurallarını ve ilgili hesaba yazılmasını İşlemler yönetir. Dosyadan gelen bir satır hatasını kullanıcıya İçe Aktarma bildirir.

## Karara bağlanan davranışlar

| Konu | Uygulanan karar |
| --- | --- |
| Aynı dosyanın yeniden yüklenmesi | Aynı hesap için aynı `dosya_sha256` özetli dosya ikinci kez yüklendiğinde `409 Conflict` döndürülür. |
| Çakışan döküm satırları | Önceki döküm satırlarıyla `satir_parmak_izi` eşleşenler önizlemede **Mükerrer (atlanacak)** olarak işaretlenir ve aktarımda atlanır. |
| Döküm ↔ tekrarlayan çakışması | Aynı yönde birebir tutar (açıklama boş olsa bile) veya açıklama/kategori kelime örtüşmesi varsa aktarım öncesi uyarı verilir (`uyarilariOnayla=false` iken `409`). Eşlenen satırlar `eslendi=true` kaydedilir, bakiye/rapor/özet/aktarım toplamlarına katılmaz ve `PATCH /islemler/{id}/eslesme` ile sonradan değiştirilebilir. |
| Yinelenen tekrarlayan kural ve kategori | Kesişen dönemli aynı tekrarlayan kural ve aynı ad (`casefold`)+türde özel/varsayılan kategori oluşturma `409 Conflict` döndürür. |
| Karışık geçerlilikte satırlar | Hatalı satır bulunduğunda yükleme atomik olarak reddedilir (`422`), hiçbir satır yazılmaz. |
| Bütçe eşikleri | Tam **%80** turuncu (`uyari`), tam **%100** kırmızı (`asim`) olacak biçimde `>=` kuralı uygulanır. |

## Değerlendirme ölçütleri

| Senaryo | Beklenen gözlemlenebilir sonuç |
| --- | --- |
| Aynı kullanıcı iki hesap profili oluşturur. | İki profil ayrı ayrı seçilebilir ve her birinin işlemleri kendi hesabında görüntülenir. |
| Kullanıcı hesabına geçerli CSV veya Excel dökümü yükler. | Desteklenen iki dosya türü için başarılı yüklemenin ardından işlemler seçilen hesapta görünür. |
| Kullanıcıya ait olmayan hesaba yükleme veya listeleme istenir. | Yükleme kayıt oluşturmaz ve listeleme diğer hesabın işlemlerini döndürmez. |
| Bir banka dökümünün sütun veya tarih biçimi değişir. | Uyarlama İçe Aktarma’da yapılabilir. İşlem kaydetme ve toplam sorgulama kuralları aynı biçimde çalışır. |
| Aylık özet ve bütçe harcamaları hesaplanır. | Her iki hesaplamanın veri kaynağı kaydedilmiş işlemlerdir. Bütçe eşiğini Bütçeler değerlendirir. |

[ER diyagramı](er-diyagrami.md) kalıcı veri kurallarını, [kabul ölçütleri](akislar-ve-kabul-olcutleri.md) uygulama sırasını tanımlar. Her akışın API sözleşmesi ilgili modül geliştirilirken netleştirilir.
