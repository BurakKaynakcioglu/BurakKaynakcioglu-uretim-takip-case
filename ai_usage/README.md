# AI Kullanım Şeffaflığı

Görev dokümanının 8. bölümü gereği, bu projede yapay zeka (AI) kullanımı burada şeffaf
biçimde belgelenmiştir.

## Kullanılan araç
- **Claude (Anthropic) — Claude Code (Opus, Sonnet, Haiku)**: analiz, mimari, kod üretimi ve testler için
  pair-programming asistanı olarak kullanıldı.

## Dosyalar (hangi adımda AI ne için kullanıldı)
- [`01_analysis_and_planning.md`](01_analysis_and_planning.md) — CSV/encoding analizi,
  validasyon kategorilerinin keşfi, plan.
- [`02_validation_rules.md`](02_validation_rules.md) — kuralların **gerçek dataya**
  kalibrasyonu, kademeli şiddet, sistemik vs. tekil ayrımı, false-positive kararları.
- [`03_api_integration.md`](03_api_integration.md) — vardiya-bazlı agregasyon, idempotency,
  retry/backoff, circuit breaker, secret yönetimi, 3-fazlı eşzamanlılık tasarımı.
- [`04_frontend_and_testing.md`](04_frontend_and_testing.md) — React/MUI sayfaları, test
  stratejisi (pytest + httpx.MockTransport), karşılaşılan bazı sorunlar ve çözümleri.