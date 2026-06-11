# MAGNA — Üretim Performans Takip Uygulaması

Enjeksiyon kalıplama hattının MES çıktısı olan üretim CSV'lerini **içe aktaran**,
**veri kalitesi sorunlarını tespit edip raporlayan ve düzelten**, OEE/üretim/fire/duruş
metriklerini **raporlayan**, ve yalnızca **doğrulanmış temiz veriyi** harici bir REST
API'ye **idempotent** şekilde **gönderen** tam-stack web uygulaması (MVP).

> Bu proje MAGNA mühendislik case study'si için geliştirilmiştir. Değerlendirmenin
> merkezi olan iki konu — **veri validasyonu** ve **API entegrasyonu** — öncelikli
> tasarlanmıştır. Tüm validasyon kuralları, sağlanan `production_data.csv` üzerindeki
> **gerçek anomali analizine** dayanır (uydurma değil; sayılar testlerle sabitlenmiştir).

---

## İçindekiler
- [Hızlı Kurulum](#hızlı-kurulum)
- [Hızlı Çalıştırma](#hızlı-çalıştırma)
- [Ekran Görüntüleri](#ekran-görüntüleri)
- [Tespit Edilen Hata Tipleri](#tespit-edilen-hata-tipleri-validasyon)
- [API Entegrasyon Akışı](#api-entegrasyon-akışı)
- [Mimari](#mimari)
- [Kullanılan Kütüphaneler ve Gerekçeleri](#kullanılan-kütüphaneler-ve-gerekçeleri)
- [Testler](#testler)
- [Yapamadıklarım / Vakit Yetmeyenler](#yapamadıklarım--vakit-yetmeyenler)
- [Daha Fazla Zaman Olsaydı](#daha-fazla-zaman-olsaydı)
- [AI Kullanım Şeffaflığı](#ai-kullanım-şeffaflığı)
- [API Verification Task Cevapları](#api-verification-task-cevapları)

---

## Hızlı Kurulum

Önkoşullar: **Python 3.12+**, **Node 18+**.

```bash
git clone https://github.com/<kullanici>/BurakKaynakcioglu-uretim-takip-case.git
cd BurakKaynakcioglu-uretim-takip-case
cp .env.example .env          # (1) ortam değişkenleri
```

## Hızlı Çalıştırma

İki terminal:

```bash
# (2) Backend — http://localhost:8000  (Swagger: /docs)
cd backend && pip install -r requirements.txt && uvicorn main:app --reload
```

```bash
# (3) Frontend — http://localhost:5173
cd frontend && npm install && npm run dev
```

Tarayıcı: **http://localhost:5173** → "İçe Aktar" sekmesinden `data/production_data.csv`
dosyasını yükleyin. (Frontend `/api/*` isteklerini Vite proxy ile backend'e yönlendirir;
ayrı CORS yapılandırması gerekmez.)

> Test verisi repoda: [`data/production_data.csv`](data/production_data.csv).

---

## Ekran Görüntüleri

> Ekran görüntüleri [`docs/screenshots/`](docs/screenshots) klasöründedir.

| Ekran | Görsel |
|---|---|
| Dashboard (KPI + 4 grafik) | `docs/screenshots/dashboard.png` |
| İçe Aktarma + Özet Rapor | `docs/screenshots/import.png` |
| Filtre & Sorgu | `docs/screenshots/filter.png` |
| Validasyon Raporu + Düzeltme | `docs/screenshots/validation.png` |
| API Gönderim | `docs/screenshots/submit.png` |

---

## Tespit Edilen Hata Tipleri (Validasyon)

> **Bu bölüm değerlendirmede en yüksek ağırlığa (%25) sahip.** Kurallar
> [`backend/app/validation/rules.py`](backend/app/validation/rules.py) içinde tek tek
> fonksiyon olarak, gerekçeleri docstring'lerinde yazılıdır. Aşağıdaki **adetler gerçek
> `production_data.csv` (2.117 satır) üzerinde ölçülmüştür** ve
> [`tests/test_validation.py`](backend/tests/test_validation.py) ile regresyona karşı sabitlenmiştir.

### Tasarım felsefesi: kademeli (tiered) + false-positive'den kaçınma
"Ne kadar çok hata tipi → o kadar yüksek puan; ancak **yanlış pozitif puan kaybettirir**"
ilkesine göre her bulgu 4 şiddet seviyesine ayrılır:

- **reject** — fiziksel/mantıksal imkânsız → otomatik reddedilir, **API'ye asla gitmez**.
- **warn** — şüpheli ama mümkün → kullanıcı onaylamadan API'ye gitmez.
- **fixable** — tutarsız ama matematiksel düzeltme önerilebilir (kullanıcı onayıyla).
- **info** — **hata değildir**; gözlem/lineage. Kayıt durumunu etkilemez (clean kalır).

### REJECT (imkânsız → reddet)
| Kod | Kural | Adet | Örnek record_id |
|---|---|---:|---|
| **R1** | Negatif değer (süre/miktar/yüzde) — kaynak sentinel `-10`/`-3` | 9 | 869 (çalışma=−10), 459 (üretilen=−10), 2064 (Q=−3) |
| **R2** | Hatalı > Üretilen (fire üretimi aşamaz) | **166** | 32 (üretilen=0, hatalı=3), 84 (79/94) |
| **R3** | Q (Kalite) ∉ [0,100] | 5 | 388 (Q=120), 527 (Q=110) |
| **R5** | P (Performans) imkânsız yüksek (>%300) | 27 | P=%348500, %116875 gibi bozuk satırlar |
| **R6** | Üretim>0 ama çalışma süresi 0 | 11 | 163 (üretilen=73, çalışma=0) |
| **R7** | Vardiya boş / {1,2,3} dışında (API'de zorunlu) | 10 | — |
| **R8** | İş istasyonu (makine) boş | 1 | — |

### WARN (şüpheli → incele)
| Kod | Kural | Adet | Not |
|---|---|---:|---|
| **W1** | P yüksek (150–300%) | 31 | Mümkün ama şüpheli; ideal cycle yanlış tanımlı olabilir |
| **W2** | Toplam duruş ≠ planlı + plansız | 8 | Sentinel `250` görülüyor (bozuk decomposition) |
| **X1** | Çakışan duplicate iş emri (aynı no, farklı veri) | 12 (6 çift) | 352↔1897, 415↔1576 … hangisi doğru belirsiz |

### FIXABLE (düzeltme önerilebilir)
| Kod | Kural | Adet | Öneri |
|---|---|---:|---|
| **F1** | OEE ≠ A·P·Q/10000 | 3 | Bileşenlerden yeniden hesapla |
| **F2** | Q ≠ (Üretilen−Hatalı)/Üretilen·100 | 4 | Üretim verisinden yeniden hesapla |

### INFO (hata DEĞİL — yargı/lineage)
| Kod | Kural | Adet | Neden hata değil |
|---|---|---:|---|
| **I1** | OEE > 100 | 543 | P>100'ün (ideal cycle üstü hız) matematiksel sonucu. Gönderimde 100'e clamp edilir. |
| **I2** | Tüm metrikler 0 (boşta/idle) | — | Makine çalışmamış; API agregasyonundan dışlanır |
| **I3** | Stok adı boş | 124 | API payload'ında kullanılmaz; veri tamlığı bilgisi |
| **I4** | İş emri no boş | 10 | API'de kullanılmaz; izlenebilirlik düşer |
| **I5** | **A ≠ Çalışma/(Çalışma+Plansız)** | **626 (~%30)** | **SİSTEMİK** — bkz. aşağı |

### Önemli mühendislik kararları
1. **Performans > %100 hata değildir.** Enjeksiyon makinesi ideal cycle'dan hızlı
   çalışabilir. Bu yüzden P 100–150 hiç işaretlenmez, 150–300 yalnızca *uyarı*, sadece
   >%300 *reddedilir*. (`I1`/`W1`/`R5` katmanlaması → yanlış pozitiften kaçınma.)
2. **Sistemik vs. tekil ayrımı (`I5`).** Kayıtların ~%30'unda raporlanan Kullanılırlık,
   `Çalışma/(Çalışma+Plansız)` formülüyle uyuşmuyor. Bu oran tek tek reddetmek için fazla
   yüksek → muhtemelen kaynak MES'in A tanımı referans formülden farklı. Bunu **sistemik
   bulgu** (info, `is_systemic=True`) olarak raporluyoruz, %30 veriyi çöpe atmıyoruz.
   Validasyon ekranında ayrı bir "Sistemik bulgu" uyarısı çıkar.
3. **Güvenilir fire verisi yok (kritik sistemik bulgu).** Normal bir kayıtta fire,
   üretilenden küçük veya eşit olmalıdır (`0 < Hatalı ≤ Üretilen`). Ancak bu datada
   `Hatalı > 0` olan **1.555 satırın tamamında** `Hatalı > Üretilen` — yani hepsi zaten
   R2 kuralıyla mantıksal imkânsız olarak reddediliyor. `0 < Hatalı ≤ Üretilen` koşulunu
   sağlayan, yani gerçek anlamda güvenilir sayılabilecek **tek bir fire kaydı bile yok**.
   Bunun anlamı: MES sistemi fire'ı ya hiç kaydetmiyor ya da tamamen yanlış kaydediyor.
   Dashboard'daki scrap rakamları bu nedenle anlamsız; **fabrika yönetimine ve MES
   ekibine bildirilmesi gereken bir veri kalitesi sorunudur.**
4. **Dashboard reddedilenleri hariç tutar.** Aksi halde bozuk OEE'ler (örn. binlerce %)
   ortalamayı çarpıtır. Reddedilenler yalnızca açıkça `status=rejected` filtresiyle görünür.

---

## API Entegrasyon Akışı

```
 Doğrulanmış kayıtlar (status: clean|fixed, ve aktif: çalışma>0 veya üretim>0)
        │  (suspect/rejected DIŞARIDA)
        ▼
 (üretim_tarihi, vardiya) bazında AGREGASYON         ← her gün 3 vardiya AYRI
        │   total_production_units = Σ üretilen (reject dahil)
        │   machine_count          = aktif distinct istasyon sayısı (boşta hariç)
        │   oe_value               = üretim-ağırlıklı ort. OEE, [0,100]'e clamp
        ▼
 POST https://89.252.189.91:8983/api/v1/submit   (X-Production-Key header)
        │   • client-side pydantic ön-validasyon (gereksiz 422'den kaçın)
        │   • idempotency: UNIQUE(date, shift) → başarılı birim tekrar gönderilmez
        │   • retry/backoff: 429→bekle, 5xx→exp.backoff, 413→gövde, 401→dur, 422→logla
        │   • bounded concurrency (rate-limit'i tetiklememek için)
        │   • circuit breaker: ardışık ağ/5xx eşiği aşılırsa durdur
        ▼
 Sonuç: başarılı/başarısız/atlanan sayıları + hata mesajları + gönderim geçmişi (UI)
```

**Kritik içgörü:** CSV satırı (iş emri/makine bazlı) ≠ API gönderimi (vardiya bazlı agrega).
API alanları `oe_value, machine_count, shift, total_production_units, production_date` satır
bazlı değildir; bu yüzden onaylı kayıtlar gün+vardiya bazında toplanıp gönderilir.

**Secret yönetimi:** Endpoint URL ve API key **yalnızca `.env`'den** okunur
([`backend/app/config.py`](backend/app/config.py)); kodda gömülü değil. Gerçek `.env`
`.gitignore`'dadır, repoda yalnızca [`.env.example`](.env.example) bulunur.

**Mock-first:** MAGNA tarafından atanmış key gelene kadar `API_BASE_URL`'i webhook.site/httpbin gibi bir
mock adrese işaret ettirip akış gösteribilir; gerçek key gelince **sadece `.env`
değişir, kod değişmez**.

İlgili kod: [`backend/app/api_client.py`](backend/app/api_client.py),
[`backend/app/routers/submit.py`](backend/app/routers/submit.py).

> Bu uygulama **gerçek** sözleşmeyi kullanır: `POST /api/v1/submit`,
> `X-Production-Key`, ve `machine_count / total_production_units / oe_value / shift /
> production_date` alanları.

---

## Mimari

```
backend/                      FastAPI (Python 3.12)
  main.py                     app + router'lar + CORS + startup(init_db)
  app/
    config.py                 .env → pydantic Settings (secret yönetimi)
    db.py / models.py         SQLAlchemy (SQLite): production_records, validation_issues,
                              audit_logs, submissions, import_batches
    importer.py               cp1254 + POZİSYONEL kolon eşleme, normalize, duplicate
    validation/rules.py       her kural bir fonksiyon (R/W/F/I + sistemik)
    validation/engine.py      kuralları çalıştır, durum belirle, satırlar-arası (X1)
    metrics.py                dashboard agregasyonları
    api_client.py             3-fazlı idempotent gönderim (auth/retry/backoff/breaker)
    routers/                  imports, records(filter+export), validation, metrics, submit
  tests/                      pytest (validasyon + API client)
frontend/                     React + Vite + TypeScript + MUI + Recharts + TanStack Query
  src/pages/                  Import, Dashboard, Filter, Validation, Submit
```

**DB şeması notları:** `production_records.row_hash` (içerik hash'i) satır-bazlı duplicate
tespiti; `import_batches.file_hash` aynı dosya tekrar yüklemesini engeller;
`submissions UNIQUE(production_date, shift)` idempotency'nin temeli; `audit_logs` her
manuel düzelt/reddet/onay için tam geçmiş (audit trail).

Kolonlar **isimle değil pozisyonla** eşlenir: sağlanan CSV'nin header'ı bozuk (cp1254 +
kaynakta bazı Türkçe karakterler literal `?` olmuş). Veri sözlüğündeki 18 kolonun sırası
sabit olduğundan pozisyonel eşleme sağlamdır.

---

## Kullanılan Kütüphaneler ve Gerekçeleri

| Katman | Seçim | Neden |
|---|---|---|
| Backend | **FastAPI** | Otomatik OpenAPI/Swagger (`/docs`), async background gönderim, pydantic entegrasyonu. Görevde önerilen. |
| ASGI | **Uvicorn** | Standart, `--reload` geliştirme. |
| DB/ORM | **SQLite + SQLAlchemy 2.0** | SQLite zorunlu; ORM ile net şema, ilişkiler, test edilebilirlik. |
| CSV | **pandas** | Toplu CSV okuma/normalize; pozisyonel kolon eşleme ve tip dönüşümleri. |
| Validasyon | **pydantic v2** | API payload tip+aralık kısıtları endpoint sözleşmesiyle birebir; client-side ön-validasyon. |
| Ayar | **pydantic-settings + python-dotenv** | `.env`'den tip-güvenli secret yönetimi. |
| HTTP client | **httpx** | Async, timeout, enjekte edilebilir transport (testte mock). |
| Test | **pytest** | Validasyon + API client birim/entegrasyon testleri (`httpx.MockTransport` ile, ek bağımlılık yok). |
| Frontend | **React + Vite + TypeScript** | Görevde tercih edilen; net frontend-backend ayrımı; tip güvenliği. |
| UI | **MUI (+ X DataGrid)** | Hazır, erişilebilir component lib (case kabul ediyor); güçlü tablo/grid. |
| Grafik | **Recharts** | Dashboard çizgi/bar grafikleri için sade API. |
| Sunucu-state | **TanStack Query** | Cache, invalidation, loading/err yönetimi; anlık filtreleme. |
| HTTP | **axios** | İstek/progress (upload yüzdesi) ve query-param serileştirme. |

---

## Testler

```bash
cd backend && python -m pytest -q      # 21 test
```

- **Validasyon:** her kural için birim testleri + **gerçek dataset entegrasyon testi**
  (anomali adetlerini sabitler: R2=166, R5=27, R7=10, I5=626 …) + duplicate-dosya testi.
- **API client:** agregasyon (vardiya bazlı, üretim-ağırlıklı OEE, idle dışlama, clamp),
  başarılı gönderim, **idempotency** (ikinci kez API çağrılmıyor), **429→retry→başarı**,
  **401→abort**, yalnızca clean kayıtların gönderilebilirliği.

---

## AI Kullanım Şeffaflığı

Bu projede AI (Claude) aktif kullanıldı. Tüm görüşme akışı, hangi adımda neyin nasıl
üretildiği ve alınan mühendislik kararları [`ai_usage/`](ai_usage) klasöründe belgelenmiştir.

---

## API Verification Task Cevapları

`…/docs-guide` sayfasındaki "Verification Task" 5 sorusu, **kendi kelimelerimle**:

1. **`machine_count` (machines active) neyi sayar, neyi dışlar?**
   O vardiyada **gerçekten üretim yapan/çalışan** distinct iş istasyonu (makine) sayısını
   sayar. Boşta duran / o vardiya çalışmamış makineler (üretim=0 ve çalışma süresi=0)
   dışlanır. Kodda: agregasyonda yalnızca `çalışma>0 veya üretilen>0` olan kayıtların
   istasyonları sayılır.

2. **`oe_value` (efficiency) hangi birimde, sınırları ne?**
   **Yüzde** birimindedir; **0.0–100.0** aralığında olmalıdır. Üretim>100 sınırı aşan değerler gönderim öncesi 100'e clamp edilir.

3. **Gece vardiyası hangi değer, neden sadece 3 değer geçerli?**
   Gece = **3**. Sadece **1/2/3** geçerlidir çünkü fabrika günü üç 8 saatlik vardiyaya
   bölünmüştür (1 Sabah, 2 Öğle, 3 Gece); başka bir vardiya kavramı yoktur.

4. **Tarihi yarına ayarlarsanız ne olur?**
   Reddedilir — `production_date` **gelecek tarih kabul etmez**, sunucu **HTTP 422**
   (validasyon hatası) döner. Biz de client-side pydantic validasyonunda gelecek tarihi
   engelleyerek bu isteği hiç göndermeyiz.

5. **Kimliğinizi her istekte hangi header taşır?**
   **`X-Production-Key`** header'ı. Değeri `.env`'den okunur.
