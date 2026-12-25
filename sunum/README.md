# Budgie — Teknik Mimari Sunumu

Bu klasör, **sıfır dış bağımlılıklı (çevrimdışı / zero-CDN)**, 15 slaytlık web tabanlı teknik sunumu ve özel vektörel SVG diyagramlarını içerir.

## Dosya Yapısı

- `index.html` — 15 slaytlık ana sunum ve konuşmacı notları
- `styles.css` — Budgie arayüz paletiyle uyumlu stil ve yatay PDF yazdırma kuralları
- `app.js` — Klavye/dokunmatik gezinme, slayt haritası, not paneli ve diyagram büyütme
- `assets/uctan-uca-akis.svg` — Banka dökümü → analiz → AI/MCP uçtan uca akışı
- `assets/sistem-mimarisi.svg` — 5 katmanlı sistem mimarisi ve dağıtım topolojisi
- `assets/er-diyagrami.svg` — 10 tablo + izole `budgie_asistan_checkpoint.db` ER diyagramı
- `assets/langgraph-akis.svg` — Adaptive Supervisor (Gemini Hydrogen & Gemini Helium) ve HITL akışı
- `assets/mcp-mimarisi.svg` — Salt-okunur `/mcp` katmanı ve paylaşılan `FinansalAracServisi`

## Açma

- **Doğrudan:** `sunum/index.html` dosyasını Chrome, Edge veya Firefox ile çift tıklayarak açabilirsiniz.
- **Yerel HTTP sunucusuyla (opsiyonel):**
  ```powershell
  Set-Location sunum
  python -m http.server 4173
  ```
  Ardından `http://localhost:4173` adresine gidin.

## Klavye Kısayolları

| Tuş | İşlev |
| --- | --- |
| `→` / `↓` / `Space` / `PageDown` | Sonraki slayt |
| `←` / `↑` / `PageUp` | Önceki slayt |
| `Home` / `End` | İlk / son slayt |
| `N` | Konuşmacı notlarını aç / kapat |
| `G` | 15 slaytlık genel görünüm haritasını aç / kapat |
| `F` | Tam ekran aç / kapat |
| `Esc` | Açık modalı veya not panelini kapat |
| *Diyagrama tıklama* | SVG diyagramını tam boyutta büyüt |

## PDF Çıktısı Alma

Tarayıcıda `Ctrl + P` ile yazdırma penceresini açıp **Hedef: PDF olarak kaydet**, **Düzen: Yatay (Landscape)** ve **Arka plan grafikleri: Açık** ayarlarını seçerek her slaytı ayrı sayfa olarak dışa aktarabilirsiniz.
