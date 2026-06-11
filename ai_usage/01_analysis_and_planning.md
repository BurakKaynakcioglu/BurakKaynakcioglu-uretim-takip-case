# 01 — Analiz ve Planlama

## Amaç
Kodlamaya başlamadan önce case'i, veriyi ve hedef API'yi derinlemesine analiz etmek ve
implementasyon yol haritasını çıkarmak. Validasyon kurallarının **uydurma değil, gerçek
anomalilere dayalı** olmasını sağlamak.

## Analiz Süreci (AI ile)

### 1. Case & Gereksinimler
- PDF case study'si baştan sona okundu
- Ağırlıklı konular belirlenmiş: Validasyon (%25, en kritik), API Entegrasyonu (%15)
- PDF'de açık yazılanlar (5 sayfa, CSV import) vs. ima edilen detaylar (API'nin (tarih,vardiya) bazında agrega beklemesi) ayırt edildi ve önceliklendirildi

### 2. Veri Profili Çıkarımı
CSV dosyasının (`production_data.csv`) karakteristikleri incelendi:
- **Encoding:** Windows-1254; header bozuk — bazı Türkçe karakterler kaynakta `?` olmuş
- **Kolon eşleme:** isimle değil, pozisyona dayanacak (18 kolon sırası veri sözlüğüne uygun)
- **Tarih formatı:** `M/D/YYYY`, değişken genişlik (`11/5/2025` vs `11/16/2025`)
- **Gerçek anomali sayıları:** (stdlib `csv`, pozisyonel kolon erişim)
  - Negatif değerler: 9 kayıt
  - `hatali > uretilen`: 166 kayıt (fire, üretilen miktarı aştı)
  - Kalite (Q) out-of-range (>100): 4 kayıt
  - Performance imkânsız yüksek (>300%): 27 kayıt
  - Boş satırlar (tüm üretim metrikleri 0): 1 kayıt
  - Diğer kategoriler ve sistemik anomaliler validation rules.py'da raporlanır

Her anomali türü için **örnek record_id'ler ve sayılar** belgelendi.

### 3. Hedef API Sözleşmesi
Dokümanı inceleme; endpoint, auth, ve payload şeması anlaşıldı:
- `POST /api/v1/submit`
- Header: `X-Production-Key`
- Payload alanları: `oe_value`, `machine_count`, `shift`, `total_production_units`, `production_date`

### 4. Kritik Mimari Bulgusu
API payload alanları **satır bazlı değil**, gönderim **(production_date, shift) bazında agrege**
olmalı. Örnek: 2025-11-01 Vardiya 2 için tüm makinelerin o vardiyaya ait satırları bir birikte gönderilir.

**Agregasyon detayları:**
- `total_production_units` = o gün/vardiyada toplam üretilen miktar (Σ uretilen; reject içeren satırlar da dahil)
- `machine_count` = o gün/vardiyada **gerçekten üretim yapan** distinct istasyonlar sayısı (idle/boşta kalan makineler dışlanır)
  - Örnek: 5 makine var ama sadece 3'ü üretim yaptı → machine_count = 3
- `oe_value` = üretim miktarıyla ağırlıklandırılmış ortalama OEE, 0-100 aralığına sınırlandırılmış

**Gönderim birimi sayısı (54):** 18 gün çalışma × 3 vardiya = 54 birim.

## Çıktı: Yol Haritası

Teknoloji seçimleri ve tasarım kararları:
- **Backend:** FastAPI (async, Swagger) + SQLAlchemy ORM + SQLite
- **Frontend:** React/Vite + TypeScript + MUI DataGrid + Recharts
- **DB Şeması:** ProductionRecord, ValidationIssue, AuditLog, Submission (idempotency için UNIQUE)
- **Validasyon:** Kademeli (REJECT, WARN/FIXABLE, INFO) — false-positive'i minimize
- **API Entegrasyon:** 3-fazlı (plan → async HTTP + retry/backoff → DB commit)

Implementasyon önceliği: validasyon kuralları → API client → metrics/filters → frontend sayfaları.
