# Budgie veri modeli

Budgie, ana uygulama veritabanı (`budgie.db`) üzerinde beş çekirdek tablo ile başlar; banka dökümü aktarımı için `ice_aktarmalar`, yapay zekâ asistan sohbet geçmişi ve HITL taslakları için `asistan_oturumlari` ve `asistan_mesajlari`, salt-okunur MCP kişisel erişim anahtarları için `mcp_anahtarlari` tablolarını barındırır. LangGraph graf checkpoint durumları ise ayrı bir SQLite dosyasında (`budgie_asistan_checkpoint.db`) tutulur. Bu belge veritabanı tasarımını ve SQLAlchemy modellerine karşılık gelen kısıtları tanımlar.

## Çekirdek ER diyagramı

```mermaid
erDiagram
    direction TB
    KULLANICILAR ||..o{ HESAPLAR : "sahip olur"
    KULLANICILAR o|..o{ KATEGORILER : "oluşturur"
    KULLANICILAR ||..o{ ISLEMLER : "sahip olur"
    KULLANICILAR ||..o{ BUTCELER : "tanımlar"
    KULLANICILAR ||..o{ TEKRARLAYAN_ISLEMLER : "tanımlar"
    HESAPLAR ||..o{ ISLEMLER : "hareketleri içerir"
    HESAPLAR ||..o{ TEKRARLAYAN_ISLEMLER : "bağlı kurallar"
    KATEGORILER ||..o{ ISLEMLER : "sınıflandırır"
    KATEGORILER ||..o{ BUTCELER : "kapsamı belirler"
    KATEGORILER ||..o{ TEKRARLAYAN_ISLEMLER : "sınıflandırır"
    TEKRARLAYAN_ISLEMLER o|..o{ ISLEMLER : "otomatik üretir"
    TEKRARLAYAN_ISLEMLER o|..o{ ISLEMLER : "eşlenir (eslesen_tekrarlayan_id)"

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
        integer ice_aktarma_id FK "NULL ise elle/otomatik"
        integer tekrarlayan_islem_id FK "NULL ise otomatik değil"
        string tekrarlayan_ay "YYYY-AA, NULL ise otomatik değil"
        boolean eslendi "1 ise hesaplamaya dahil değil"
        integer eslesen_tekrarlayan_id FK "ON DELETE SET NULL"
        string satir_parmak_izi "döküm satır SHA-256"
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
    TEKRARLAYAN_ISLEMLER {
        integer id PK
        integer kullanici_id FK
        integer hesap_id FK
        integer kategori_id FK
        integer tutar_kurus
        string aciklama
        integer gun "1-31"
        string baslangic_ayi "YYYY-AA"
        string bitis_ayi "YYYY-AA veya NULL"
        string son_uretilen_ay "YYYY-AA veya NULL"
        boolean etkin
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
| Silme | Hesap silindiğinde ilgili işlemler, aktarımlar ve tekrarlayan kurallar silinir. İşlem, bütçe veya tekrarlayan kural tarafından kullanılan kategoriye yönelik silme isteği (`ON DELETE RESTRICT`) ve tür değişikliği `409` ile engellenir. Tekrarlayan kural silindiğinde ürettiği veya eşlendiği işlemlerdeki yabancı anahtar `ON DELETE SET NULL` ile boşalır; geçmiş işlemlerin `eslendi` bayrağı korunur. |
| Tekrarlayan işlemler ve eşleştirme | `islemler` üzerindeki `(tekrarlayan_islem_id, tekrarlayan_ay)` bileşik tekillik kısıtı (`uq_islemler_tekrarlayan_ay`) paralel isteklerde çift otomatik üretimi veritabanı düzeyinde engeller. Otomatik üretilen işlem `eslendi=1` yapılamaz (`ck_islemler_otomatik_eslenemez`). Aynı hesap/kategori/gün/tutar/normalleştirilmiş açıklama ve kesişen döneme sahip ikinci tekrarlayan kural `409` döndürür. `eslendi=1` olan döküm veya elle işlemler `hesaplar` bakiye sorgusu ile `raporlar` tek-SQL özet sorgusundan (`Islem.eslendi.is_(False)`) hariç tutulur; sonradan `PATCH /islemler/{id}/eslesme` ile değiştirilebilir. |
| Kategori tekilliği | Aynı türde ve büyük/küçük harf duyarsız (`casefold`) adla erişilebilir kategori (varsayılan veya kullanıcının kendi özel kategorisi) zaten varsa yeni özel kategori `409` döndürür. Yönetim tarafında aynı kural ortak varsayılan kategoriler için geçerlidir. |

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
- `dosya_sha256` aynı banka hesabı profilinde aynı dosyanın yeniden yüklenmesini `409` ile engeller. `satir_parmak_izi` ise farklı dosyalardaki yinelenen satırları önizlemede **Mükerrer (atlanacak)** olarak işaretler.
- Tekrarlayan kurallarla çakışma denetimi, mükerrer olmayan her satırı aynı yöndeki (`gelir`/`gider`) tekrarlayan kurallarla **birebir tutar** (açıklama boş olsa bile) veya **açıklama/kategori anahtar kelime örtüşmesi** üzerinden karşılaştırır. Aday varsa kullanıcı onayı olmadan aktarım `409` ile durdurulur; kullanıcının seçtiği satırlar `eslendi=1` olarak kaydedilir ve bakiye/rapor hesaplamalarına katılmaz.

## Asistan oturumları, mesajları ve checkpoint depolaması

```mermaid
erDiagram
    direction TB
    KULLANICILAR ||..o{ ASISTAN_OTURUMLARI : "açar"
    ASISTAN_OTURUMLARI ||..o{ ASISTAN_MESAJLARI : "içerir"
    KULLANICILAR ||..o{ ASISTAN_MESAJLARI : "sahip olur"

    ASISTAN_OTURUMLARI {
        string id PK "UUID (36), LangGraph thread_id"
        integer kullanici_id FK "ON DELETE CASCADE"
        string baslik "Varsayılan: Yeni Sohbet (max 160)"
        datetime olusturulma_zamani "UTC"
        datetime guncellenme_zamani "UTC"
    }
    ASISTAN_MESAJLARI {
        integer id PK
        string oturum_id FK "ON DELETE CASCADE"
        integer kullanici_id FK "ON DELETE CASCADE"
        string rol "kullanici veya asistan"
        text icerik
        text iz_ozeti_json "nullable"
        text eylem_taslagi_json "nullable"
        string eylem_durumu "yok, onay_bekliyor, onaylandi, reddedildi, hata"
        datetime olusturulma_zamani "UTC"
    }
```

| Konu | Uygulanan kural |
| --- | --- |
| Cascade ve sahiplik | `asistan_oturumlari.kullanici_id` (`kullanicilar.id`), `asistan_mesajlari.oturum_id` (`asistan_oturumlari.id`) ve `asistan_mesajlari.kullanici_id` (`kullanicilar.id`) yabancı anahtarları `ON DELETE CASCADE` ile tanımlıdır. Kullanıcıya ait tüm sorgular `kullanici_id` ile süzülür. |
| `CHECK` kısıtları | `ck_asistan_mesajlari_rol`: `rol IN ('kullanici', 'asistan')`. `ck_asistan_mesajlari_eylem_durumu`: `eylem_durumu IN ('yok', 'onay_bekliyor', 'onaylandi', 'reddedildi', 'hata')`. |
| İndeksler | Oturum listesi sıralaması için `ix_asistan_oturumlari_kullanici_guncellenme (kullanici_id, guncellenme_zamani)`; mesaj geçmişi için `ix_asistan_mesajlari_oturum_id (oturum_id, id)` ve `ix_asistan_mesajlari_kullanici_id (kullanici_id)` tanımlıdır. |
| Ayrı checkpoint dosyası (`budgie_asistan_checkpoint.db`) | LangGraph `SqliteSaver` (`CheckpointYoneticisi`) iç `checkpoints` ve `writes` tablolarını ana `budgie.db` dosyası yerine `ASISTAN_CHECKPOINT_DB_YOLU` (varsayılan `sunucu/budgie_asistan_checkpoint.db`; Docker Compose'da `/app/veri/budgie_asistan_checkpoint.db`) üzerinde tutar. Böylece LangGraph iç şeması çekirdek finansal tablolardan ayrılır ve eşzamanlı SQLite yazma kilidi çakışmaları azaltılır. |
| Checkpoint temizliği | `DELETE /asistan/oturumlar/{oturum_id}` ve `DELETE /auth/ben` çağrılarında ilgili `thread_id` (`asistan_oturumlari.id`) kayıtları `CheckpointYoneticisi` üzerinden de silinir. |

## MCP erişim anahtarları (`mcp_anahtarlari`)

```mermaid
erDiagram
    direction TB
    KULLANICILAR ||--o{ MCP_ANAHTARLARI : "üretir"

    MCP_ANAHTARLARI {
        integer id PK
        integer kullanici_id FK "ON DELETE CASCADE"
        string ad "String(80), 1-80 karakter"
        string anahtar_oneki "String(20), ilk 14 karakter"
        string anahtar_ozeti UK "String(64), SHA-256 hex"
        datetime olusturulma_zamani "UTC"
        datetime son_kullanilma_zamani "UTC, nullable"
        datetime son_gecerlilik_zamani "UTC, nullable"
    }
```

| Konu | Uygulanan kural |
| --- | --- |
| İlişki ve silme (`1-N`) | `KULLANICILAR ||--o{ MCP_ANAHTARLARI`: `mcp_anahtarlari.kullanici_id` (`kullanicilar.id`) yabancı anahtarı `ON DELETE CASCADE` (`passive_deletes=True`) ile tanımlıdır. Ayrıca `DELETE /auth/ben` tek transaction içinde `McpAnahtari` satırlarını da siler. |
| Tekillik ve indeksler | `anahtar_ozeti` üzerinde `uq_mcp_anahtarlari_anahtar_ozeti` (`UniqueConstraint`), `kullanici_id` üzerinde `ix_mcp_anahtarlari_kullanici_id` indeksi tanımlıdır. |
| Ham anahtar saklamama | `bg_mcp_` + `secrets.token_urlsafe(32)` ham belirteç veritabanına yazılmaz; yalnızca `POST /auth/mcp-anahtarlari` (`201`) yanıtında 1 kez döndürülür. Veritabanında yalnızca küçük harf SHA-256 hex özeti (`anahtar_ozeti`) ve ayırt edici ilk 14 karakter (`anahtar_oneki`) saklanır. |
| Kota ve son kullanım güncellemesi | Kullanıcı başına en fazla `10` anahtar (`MAKS_KULLANICI_ANAHTARI`, aşılırsa `409`) oluşturulabilir. `son_kullanilma_zamani`, başarılı `/mcp` doğrulamalarında `60` saniyelik kısıtla (`SON_KULLANILMA_ARALIGI_SANIYE`) en-iyi-çaba güncellenir. |

Operasyon logları ayrı tutulur. Çoklu ajan asistanı finansal verilere `FinansalAracServisi` üzerinden (`kullanici_id` sunucu tarafından enjekte edilerek ve `Islem.eslendi=False` koşuluna uyarak) erişir; veritabanına yazma yalnızca kullanıcının HITL onayından sonra gerçekleşir.
