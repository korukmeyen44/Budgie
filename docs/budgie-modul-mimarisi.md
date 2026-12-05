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

## Modül işbirliği

Modüller birbirinin işlemlerini tanımlı uygulama arayüzleri üzerinden kullanır. Kalıcı kayıtları, ilgili verinin sahibi olan modül değiştirir. İçe Aktarma, hesap sahipliğini Hesaplar üzerinden doğrular ve kayıt için İşlemler’i çağırır. İşlemler, doğrudan kullanıcıdan gelen elle ekleme ve listeleme taleplerinde de Hesaplar’ın sahiplik kontrolünü kullanır. Kimlik, bu giriş noktalarına oturumdaki kullanıcıyı sağlar. Bütçeler, İşlemler’in toplama sorgusunu kullanır.

```mermaid
sequenceDiagram
    actor U as Kullanıcı
    participant I as İçe Aktarma
    participant H as Hesaplar
    participant T as İşlemler

    U->>I: Seçilen banka hesabına döküm yükle
    I->>H: Oturumdaki kullanıcı için sahipliği doğrula
    H-->>I: Sahiplik sonucu
    alt Hesap kullanıcıya ait
        I->>I: Dosyayı ve satırları doğrula, aday işlemleri dönüştür
        opt Doğrulama ve yükleme kuralları kayda izin veriyor
            I->>T: Aday işlemleri seçilen hesap için kaydet
            T-->>I: Kayıt sonucu
        end
        I-->>U: Yükleme sonucu ve varsa satır hataları
    else Hesap sahipliği doğrulanamadı
        I-->>U: Yüklemeyi reddet
    end
```

Akış, kullanıcı oturumu doğrulandıktan sonra başlar. Örneğin Excel’deki bir tarih hücresini ortak biçime İçe Aktarma dönüştürür. Dönüştürülen işlemin kayıt kurallarını ve ilgili hesaba yazılmasını İşlemler yönetir. Dosyadan gelen bir satır hatasını kullanıcıya İçe Aktarma bildirir.

## Karar bekleyen davranışlar

| Konu | Karar verilmesi gereken nokta |
| --- | --- |
| Aynı dosyanın yeniden yüklenmesi | Aynı hesap için tekrar yüklemenin nasıl tanınacağı ve kullanıcıya hangi sonucun gösterileceği. |
| Çakışan dökümler | Farklı dosyalarda aynı işlem bulunabileceğinde eşleştirme kanıtı, belirsiz eşleşmenin ele alınması ve kullanıcıya verilecek sonuç. |
| Karışık geçerlilikte satırlar | Geçerli ve hatalı satırlar birlikte geldiğinde yüklemenin bütünüyle reddedilmesi veya geçerli satırların kaydedilmesi. |
| Bütçe eşikleri | Kullanım oranı tam **%80** veya tam **%100** olduğunda uygulanacak davranış. Gereksinim dokümanındaki farklı tarifler için karar bekleniyor. |

## Değerlendirme ölçütleri

| Senaryo | Beklenen gözlemlenebilir sonuç |
| --- | --- |
| Aynı kullanıcı iki hesap profili oluşturur. | İki profil ayrı ayrı seçilebilir ve her birinin işlemleri kendi hesabında görüntülenir. |
| Kullanıcı hesabına geçerli CSV veya Excel dökümü yükler. | Desteklenen iki dosya türü için başarılı yüklemenin ardından işlemler seçilen hesapta görünür. |
| Kullanıcıya ait olmayan hesaba yükleme veya listeleme istenir. | Yükleme kayıt oluşturmaz ve listeleme diğer hesabın işlemlerini döndürmez. |
| Bir banka dökümünün sütun veya tarih biçimi değişir. | Uyarlama İçe Aktarma’da yapılabilir. İşlem kaydetme ve toplam sorgulama kuralları aynı biçimde çalışır. |
| Aylık özet ve bütçe harcamaları hesaplanır. | Her iki hesaplamanın veri kaynağı kaydedilmiş işlemlerdir. Bütçe eşiğini Bütçeler değerlendirir. |

[ER diyagramı](er-diyagrami.md) kalıcı veri kurallarını, [kabul ölçütleri](akislar-ve-kabul-olcutleri.md) uygulama sırasını tanımlar. Her akışın API sözleşmesi ilgili modül geliştirilirken netleştirilir.
