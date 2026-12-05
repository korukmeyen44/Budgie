# Budgie veri modeli

Budgie, SQLite üzerinde beş çekirdek tablo kullanacak. Banka dökümü özelliği geliştirildiğinde `ice_aktarmalar` tablosu ve işlemlerin aktarım bağlantısı eklenecek. Bu belge veritabanı tasarımını tanımlar. Tablolar sonraki geliştirme adımında SQLAlchemy modellerine ve şema değişikliklerine dönüştürülecek.

## Çekirdek ER diyagramı

```mermaid
erDiagram
    direction TB
    KULLANICILAR ||..o{ HESAPLAR : "sahip olur"
    KULLANICILAR o|..o{ KATEGORILER : "oluşturur"
    KULLANICILAR ||..o{ ISLEMLER : "sahip olur"
    KULLANICILAR ||..o{ BUTCELER : "tanımlar"
    HESAPLAR ||..o{ ISLEMLER : "hareketleri içerir"
    KATEGORILER ||..o{ ISLEMLER : "sınıflandırır"
    KATEGORILER ||..o{ BUTCELER : "kapsamı belirler"

    KULLANICILAR {
        integer id PK
        string kullanici_adi UK
        string sifre_ozeti
        string rol "kullanici veya yonetici"
    }
    HESAPLAR {
        integer id PK
        integer kullanici_id FK
        string ad
        string tur "nakit, banka veya kredi"
        integer acilis_kurus
    }
    KATEGORILER {
        integer id PK
        integer kullanici_id FK "NULL ise varsayılan"
        string ad
        string tur "gelir veya gider"
    }
    ISLEMLER {
        integer id PK
        integer kullanici_id FK
        integer hesap_id FK
        integer kategori_id FK
        integer tutar_kurus
        date tarih
        string aciklama
    }
    BUTCELER {
        integer id PK
        integer kullanici_id FK
        integer kategori_id FK
        string ay "YYYY-AA"
        integer sinir_kurus
    }
```

## Çekirdek veri kuralları

| Konu | Uygulanacak kural |
| --- | --- |
| Kimlik ve sahiplik | `kullanicilar.kullanici_adi` benzersizdir. Hesap ve bütçelerin kullanıcısı zorunludur. İşlemin `(hesap_id, kullanici_id)` yabancı anahtarı, hesabın benzersiz `(id, kullanici_id)` çiftine bağlanır. Böylece bir işlemin sahibi hesabın sahibiyle aynı olur. Kişisel sorgular ayrıca oturumdaki kullanıcıya göre süzülür. |
| Kategori erişimi | `kategoriler.kullanici_id` boşsa kategori varsayılandır ve yönetici tarafından yönetilir. Özel kategoriyi yalnız sahibi kullanabilir. İşlemler ve Bütçeler, kategori erişimini Kategoriler modülü üzerinden denetler. Bu koşul, varsayılan kategorinin ortak kullanımı nedeniyle kategori yabancı anahtarına ek olarak uygulama servisinde kontrol edilir. |
| İşlem tutarı ve bakiye | Parasal alanlar tam sayı kuruş olarak tutulur. `tutar_kurus > 0` şartı API ve veritabanında doğrulanır. İşlemin yönü kategori türünden gelir. İşlem veya bütçede kullanılan bir kategorinin türü sabit kalır. Güncel bakiye sunucuda açılış bakiyesi ve kaydedilmiş hareketlerden hesaplanır. Açılış bakiyesi sıfır veya negatif olabilir. |
| Aylık bütçe | Bütçe bir gider kategorisi ve bir takvim ayı için tanımlanır. `sinir_kurus > 0` şartı API ve veritabanında doğrulanır. `(kullanici_id, kategori_id, ay)` benzersizdir. Uygulama eklemeden önce kontrol eder ve eşzamanlı istekte benzersizlik ihlalini de `409` yanıtına dönüştürür. |
| Tarih ve sorgu | İşlem tarihi takvim tarihi olarak tutulur. Aylık rapor, ayın ilk günü ile sonraki ayın ilk günü arasındaki kayıtları toplar ve bitiş sınırını hariç tutar. İşlem listesi ve aylık rapor için `(kullanici_id, tarih, id)` ve hesap hareketleri için `(hesap_id, tarih, id)` indeksleri planlanır. |
| Silme | Hesap silindiğinde ilgili işlemler de silinir. İşlem veya bütçe tarafından kullanılan kategoriye yönelik silme isteği, kategori referansları çözülene kadar engellenir. |

## Banka dökümü ilişkileri

```mermaid
erDiagram
    direction TB
    HESAPLAR ||..o{ ICE_AKTARMALAR : "dökümleri alır"
    HESAPLAR ||..o{ ISLEMLER : "hareketleri içerir"
    ICE_AKTARMALAR o|..o{ ISLEMLER : "hareketleri üretir"

    ICE_AKTARMALAR {
        integer id PK
        integer hesap_id FK
        integer kullanici_id FK
        string dosya_sha256
        string bicim
        string durum
        datetime olusturulma_zamani "UTC"
    }
    ISLEMLER {
        integer id PK
        integer ice_aktarma_id FK "NULL ise elle girildi"
    }
```

- Her aktarım tek bir banka hesabı profiline aittir. İçe Aktarma hedef hesabın sahipliğini ve `banka` türünde olduğunu denetler. Aktarımın `(hesap_id, kullanici_id)` yabancı anahtarı hesap sahipliğini veritabanında da korur.
- Aktarılan işlem, `(ice_aktarma_id, hesap_id, kullanici_id)` bileşik yabancı anahtarıyla aktarımın benzersiz `(id, hesap_id, kullanici_id)` üçlüsüne bağlanır. Elle girilen işlemde `ice_aktarma_id` boştur. Hesap silindiğinde aktarımlar da silinir. Bağlı işlemleri olan bir aktarımın tek başına silinmesi engellenir.
- `dosya_sha256` aynı dosya içeriğini tanımaya yardımcı olur. Aynı dosyanın yeniden yüklenmesi, farklı dosyalardaki ortak hareketlerin eşleştirilmesi ve kısmi aktarım davranışları uygulama başlamadan önce kararlaştırılacak. Açılış bakiyesinin referans tarihi, ilk desteklenecek dosya biçimleri ve aktarımda kategori ataması da bu kararlara dahildir.

Operasyon logları ayrı tutulur. Karar destek ajanı geliştirildiğinde, oturumdaki kullanıcıya göre süzülen raporlama sorgularına salt okunur erişir.
