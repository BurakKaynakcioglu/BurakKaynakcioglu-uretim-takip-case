# 02 — Validasyon Kuralları

## Amaç
Değerlendirmenin en yüksek ağırlıklı bölümü (%25). Mümkün olduğunca çok hata tipini
**yanlış pozitif üretmeden** yakalamak ve her birini gerekçe + örnekle belgelemek.

## Tasarım kararları (AI ile tartışıldı, gerekçeli)
- **Kademeli şiddet:** `reject` (imkânsız) / `warn` (şüpheli) / `fixable` (düzeltilebilir) /
  `info` (hata değil). API'ye yalnızca `clean`+`fixed` gider.
- **Eşikler gerçek dataya kalibre edildi.** Örn. Performans dağılımına bakıldı: 100–150
  yaygın (normal overshoot), 150–300 az (şüpheli), >300 birkaç bozuk satır (örn. %348500).
  Buna göre P: ≤150 işaretsiz, 150–300 `warn`, >300 `reject`.
- **False-positive'den kaçınma açıkça uygulandı:**
  - P>100 ve OEE>100 *hata sayılmadı* (ideal cycle üstü hız mümkündür). OEE>100 yalnızca
    `info` + gönderimde clamp.
  - Eksik ürün/iş emri no, API payload'ında kullanılmadığı için `reject` değil `info`.
- **Sistemik vs. tekil ayrımı (bonus):** Kullanılırlık formül sapması ~%30 kayıtta →
  tek tek reddetmek yanlış; `is_systemic=True` info olarak toplu raporlandı.
- **Satırlar-arası kural (X1):** Aynı iş emri no'nun farklı içerikle tekrarı (çakışan
  duplicate) importer sonrası tespit edilir; tam-aynı satırlar zaten `row_hash` ile elenir.

## Uygulama
- `backend/app/validation/rules.py`: her kural tek fonksiyon, docstring'inde gerekçe.
- `backend/app/validation/engine.py`: kuralları çalıştırma, durum belirleme, kural kataloğu.
- **Testlerle sabitlendi:** `tests/test_validation.py` gerçek dataset üzerinde adetleri
  doğrular (R2=166, R5=27, R7=10, R8=1, R6=11, W1=31, I3=124, I5=626) → regresyon koruması
  ve README'deki tablonun kanıtı.

## Doğrulanan gerçek adetler (production_data.csv, 2117 satır)
reject: 223 satır · suspect: 49 · clean: 1845. Hata tipi sayısı: 16.
