# Budgie akademik teslim ve değerlendirme

Kaynak: WP (IST4017) Dönem Projeleri, 2026–2027 Güz, §7.1 ve §7.3–7.5 (basılı s. 33–35). Teslimin işlevsel kapsamı [ürün gereksinimlerinde](urun-gereksinimleri.md), uygulama koşulları [teknik gereksinimlerde](teknik-gereksinimler.md) yer alır.

## Ders süreci

- Ekip büyüklüğü ve teslim tarihi Microsoft Teams üzerinden duyurulur.
- Ders listesinin dışındaki bir proje, senaryo, roller, en az dört tablo ve uç nokta listesi içeren kısa bir öneriyle Teams’ten onay aldıktan sonra geliştirilebilir. Budgie’nin dayandığı Kişisel Bütçe Takibi, listedeki Proje 5’tir.
- Başkasının projesini veya internetten alınmış bir projeyi teslim etmek KTÜ mevzuatına göre işleme tabidir.

## Teslim içeriği

| Teslim | Beklenen içerik |
| --- | --- |
| GitHub deposu | Kökte `sunucu/` ve `istemci/` dizinleri. Düzenli, anlamlı mesajlara sahip commit geçmişi. Ekip üyeleri kendi hesaplarından commit atar. Özel depoda ders hocası okuyucu olarak eklenir. |
| Kök `README.md` | Proje adı ve kısa tanım. Kurulum için araç sürümleri, sanal ortam, `pip install`, `npm install` ve `.env` adımları. Çalıştırmak için `uvicorn app.main:app --reload`, `npm run dev`, tohum verisi ve test komutları. Her rol için deneme hesabı, uç nokta özeti ve bilinen eksikler. |
| PDF raporu, 4–8 sayfa | Giriş ve roller, mimari şema ve klasör yapısı, varlık-ilişki şeması, uç nokta tablosu ve yetki matrisi, gerekçeleriyle en az üç tasarım kararı, numaralı ekran görüntüleri, test özeti, “Kaynaklar ve YZ kullanımı” bölümü. Yöneticiye kullanıcı işlemlerini göstermeme kararının gizlilik gerekçesi yazılır. Ek kütüphanelerin kullanım gerekçeleri belirtilir. |
| Sesli demo videosu, 3–5 dakika | Tanıtım, kayıt, giriş, çıkış, sayfa yenilemede oturumun korunması, uçtan uca çekirdek akış, bir yetki denemesi (`401` veya `403`), bir hata durumu (`409` veya `422`) ve pytest çıktısı. Video bağlantısı teslim formuna yazılır. |

## Puanlama

| Ölçüt | Değerlendirilenler | Puan |
| --- | --- | ---: |
| Arka uç işlevselliği ve API tasarımı | Zorunlu uç noktalar, yollar, metotlar, durum kodları, doğrulama ve hata mesajları. | 20 |
| Veri modeli ve kalıcılık | Tablolar ve ilişkiler, veri tabanı düzeyi kısıtlar, çakışan işlemlerde transaction kullanımı. | 15 |
| Kimlik doğrulama ve yetkilendirme | JWT akışı, rol ve sahiplik denetimi, `401`/`403` ayrımı, şifre ve gizli anahtar hijyeni. | 15 |
| Önyüz işlevselliği | Sayfalar, yönlendirme, korumalı rotalar, formlar, Context, yükleme/hata/boş durumları, duyarlı tasarım ve erişilebilirlik. | 20 |
| Test ve kod kalitesi | En az 15 anlamlı test, yetki testleri, hatasız TypeScript denetimi, tutarlı adlandırma ve klasör yapısı. | 10 |
| Dokümantasyon ve teslim | README ile sıfırdan kurulum, rapor, video ve commit geçmişi. | 10 |
| Sözlü savunma | Kodun herhangi bir satırını ve tasarım kararlarını açıklayabilme. | 10 |
| **Toplam** | | **100** |

- E1–E5 maddeleri toplamda en çok 15 ek puan getirir. Proje notu 100’ü aşmaz. Ek puan için zorunlu kısım çalışmalı ve her aday genişletmenin nasıl deneneceği README’de yazılı olmalıdır.
- Teslimden sonra kısa bir sözlü soru-cevap oturumu yapılabilir. Açıklanamayan bölümler için ilgili değerlendirme satırından puan kesilir. Ekipte her üye projenin tamamından sorumludur.

## Geliştirme sırasında yapay zekâ kullanımı

- ChatGPT, Claude, Gemini, Copilot, Cursor ve benzeri YZ araçlarının kullanımı serbesttir ve teşvik edilir.
- Rapordaki “Kaynaklar ve YZ kullanımı” bölümünde hangi aracın ne amaçla kullanıldığı beyan edilir. Beyan edilmeyen kullanım puan kaybettirebilir. Beyan edilen kullanım puan kaybettirmez.
- Teslim edilen her kod satırı açıklanabilmelidir. Demo ve sözlü savunmada açıklanamayan kod, öğrencinin kendi kodu sayılmaz.
- `.env`, gerçek `SECRET_KEY` ve kişisel veriler YZ araçlarına yapıştırılmaz.

PDF’teki beyan tablosu örnekleri aşağıdadır. Teslim raporunda projenin fiilî kullanımı kaydedilir.

| Araç | Ne için? | Etkilenen dosyalar | Nasıl doğrulandı? |
| --- | --- | --- | --- |
| ChatGPT | Kısmi `UNIQUE` indeksinin yazımı, öneri uyarlandı. | `app/modeller.py` | `test_ayni_nusha_409` |
| Copilot | Sayfa bileşenlerinde otomatik tamamlama. | `src/sayfalar/*.tsx` | `tsc` ve elle deneme. |

- Bir YZ isteminde teknoloji yığını ve sürümleri, uyulacak mevcut kod, dar kapsamlı görev ve istenmeyenler belirtilir. PDF örneği FastAPI, SQLAlchemy 2 (`Mapped`, `select`) ve Pydantic 2 bağlamında, mevcut `Odunc` modeline aynı nüshanın tek aktif ödüncünü sağlayan kısmi `UNIQUE` indeksinin eklenmesini ister. İstem, `db.query()` kullanılmamasını ve her satırın açıklanmasını da belirtir.
- Üretilen kod kabul edilmeden önce başarılı akış ve `401`/`403`, `409`/`422` durumları test edilir.

| PDF’te uyarılan eski öneri | Projede kullanılacak araç veya API |
| --- | --- |
| `db.query(...).filter(...)` | SQLAlchemy 2 `select(...).where(...)` |
| Pydantic 1 `orm_mode` ve `from_orm` | Pydantic 2 `model_validate(..., from_attributes=True)` |
| `python-jose` ve `passlib` | PyJWT ve bcrypt |
| `react-router-dom` | `react-router` |
