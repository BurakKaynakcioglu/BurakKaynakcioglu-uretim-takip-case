# 03 — API Entegrasyonu

## Amaç
Yalnızca doğrulanmış veriyi, idempotent ve dayanıklı (retry/backoff) şekilde hedef REST
API'ye göndermek. (%15)

## Kararlar (AI ile)
- **Agregasyon birimi = (üretim_tarihi, vardiya).** `total_production_units = Σ üretilen`
  (reject dahil), `machine_count = aktif distinct istasyon` (boşta hariç),
  `oe_value = üretim-ağırlıklı OEE`, [0,100]'e clamp. 54 birim üretiliyor.
- **Idempotency:** local `submissions` tablosunda `UNIQUE(production_date, shift)`. Başarılı
  birim yeniden gönderilmez (API idempotency-key dokümante etmediğinden en sağlam yol bu).
- **Retry/backoff:** 429→`Retry-After`/exp.backoff bekle, 5xx→exp.backoff retry, 413→gövde
  sınırı, 401→**AuthError ile tüm gönderimi durdur**, 422→`detail` logla (retry etme).
- **Circuit breaker:** ardışık ağ/5xx hatası eşiği aşılırsa kalan gönderimi durdur.
- **Eşzamanlılık doğruluğu:** Tek DB session'ı eşzamanlı coroutine'lerde paylaşmak
  SQLite/SQLAlchemy için riskli → **3 fazlı tasarım**: (1) senkron planlama, (2) **sadece
  HTTP** async (bounded concurrency, DB'ye dokunmaz), (3) senkron sonuç yazma.
- **Secret yönetimi:** URL + key yalnızca `.env`'den (`config.py`); `.env` gitignore'da,
  repoda `.env.example`. UI'da key maskelenir.
- **Mock-first:** `API_BASE_URL` swap edilebilir; gerçek key gelince kod değişmez.
- **Client-side ön-validasyon:** pydantic `SubmitPayload` ile gönderim öncesi kontrol →
  gereksiz 422'lerden kaçınma.

## Test edilebilirlik
Gerçek API çağrısı yapmadan test etmek için: `synchronize()` fonksiyonuna `transport` 
parametresi geçilerek **fake API yanıtları** verilir. Bu sayede:
- ✓ API başarısı (200 + success) testi
- ✓ Idempotency testi (aynı birim 2 kez gönderimi skip ediyor mu?)
- ✓ 429 (rate limit) retry testi
- ✓ 401 (auth hatası) gönderimi durdur testi

Tüm senaryolar `tests/test_api_client.py`'da mock transport ile test edildi, gerçek ağa 
hiç bağlanmadan.
