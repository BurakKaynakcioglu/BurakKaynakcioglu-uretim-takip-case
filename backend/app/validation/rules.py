"""Veri kalitesi kuralları — her kural tek bir fonksiyon, gerekçesi docstring'de.

Tasarım ilkeleri:
  * Kademeli (tiered) şiddet: reject / warn / fixable / info.
  * False-positive puan kaybettirir → "doğal outlier"lar (örn. P>100) açıkça
    HATA DEĞİL olarak (info) veya hiç işaretlenmez; eşikler gerçek dataya kalibre.
  * Her kural, gözlenen değeri ve (varsa) önerilen düzeltmeyi raporlar (data lineage).

Bir `rec` dict'i normalize edilmiş tipli değerleri (float/int/str/None),
`raw` dict'i ise orijinal string değerleri taşır (format kontrolü için).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from app.constants import NUMERIC_FIELDS, VALID_SHIFTS

# ── Şiddet (severity) ──
REJECT = "reject"     # fiziksel/mantıksal imkânsız → API'ye gitmez
WARN = "warn"         # şüpheli, kullanıcı incelemeli → API'ye gitmez (onaylanana dek)
FIXABLE = "fixable"   # tutarsız ama önerilen düzeltme var → suspect
INFO = "info"         # hata DEĞİL, gözlem/lineage → durumu etkilemez (clean kalır)

# ── Önerilen aksiyon (PDF 5.4: reddet / uyar / düzelt) ──
ACT_REJECT = "reddet"
ACT_WARN = "uyar"
ACT_FIX = "düzelt"
ACT_INFO = "bilgi"


@dataclass
class Issue:
    rule_code: str
    severity: str
    category: str
    fields: list[str]
    message: str
    suggested_action: str
    observed_value: str | None = None
    suggested_value: str | None = None
    is_systemic: bool = False
    extra: dict = field(default_factory=dict)


# Toleranslar (gerçek dataya göre seçildi)
TOL_OEE = 1.0          # OEE = A*P*Q/10000 sapması
TOL_QUALITY = 1.0      # Q = (uretilen-hatali)/uretilen sapması
TOL_DOWNTIME = 0.5     # durus = planli + plansiz sapması (dk)
TOL_AVAILABILITY = 1.0 # A = calisma/(calisma+plansiz) sapması
PERF_OVERSHOOT_OK = 150.0   # P bu değere kadar normal kabul (ideal cycle üstü hız)
PERF_IMPOSSIBLE = 300.0     # P bu değerin üstü fiziksel olarak imkânsız


def _f(rec, k):
    v = rec.get(k)
    return v if isinstance(v, (int, float)) else None


# ─────────────────────────────────────────────────────────────────────────────
# REJECT — fiziksel/mantıksal imkânsız
# ─────────────────────────────────────────────────────────────────────────────
def r1_negative_value(rec, raw) -> list[Issue]:
    """Negatif sayısal değer. Süre/miktar/yüzde alanları negatif olamaz.
    Datada tekrarlayan -10 / -3 değerleri kaynak sistemin sentinel/hata kodu."""
    out = []
    for fld in NUMERIC_FIELDS:
        v = _f(rec, fld)
        if v is not None and v < 0:
            out.append(Issue("R1", REJECT, "Negatif değer", [fld],
                             f"{fld} negatif ({v}); süre/miktar/yüzde alanı negatif olamaz "
                             f"(kaynak sentinel hata kodu olabilir).",
                             ACT_REJECT, observed_value=str(v)))
    return out


def r2_scrap_exceeds_output(rec, raw) -> list[Issue]:
    """Hatalı (fire) > Üretilen. Fire, üretimin alt kümesidir; aşamaz.
    uretilen=0 iken hatali>0 da bu kurala girer (yokken fire imkânsız)."""
    u, h = _f(rec, "uretilen"), _f(rec, "hatali")
    if u is not None and h is not None and h > u:
        return [Issue("R2", REJECT, "Tutarsız fire-üretim", ["uretilen", "hatali"],
                      f"Hatalı miktar ({h}) üretilen miktarı ({u}) aşıyor; fire üretimin "
                      f"alt kümesidir.", ACT_REJECT, observed_value=f"uretilen={u}, hatali={h}")]
    return []


def r3_quality_out_of_range(rec, raw) -> list[Issue]:
    """Q (Kalite) yüzdesi 0–100 dışında. Kalite oranı bu sınırların dışına çıkamaz."""
    q = _f(rec, "quality")
    if q is not None and not (0 <= q <= 100):
        return [Issue("R3", REJECT, "Aralık dışı yüzde", ["quality"],
                      f"Kalite (Q) {q}; 0–100 aralığı dışında.", ACT_REJECT,
                      observed_value=str(q))]
    return []


def r4_availability_out_of_range(rec, raw) -> list[Issue]:
    """A (Kullanılırlık) yüzdesi 0–100 dışında. (Performans'ın aksine A sınırlıdır.)"""
    a = _f(rec, "availability")
    if a is not None and not (0 <= a <= 100):
        return [Issue("R4", REJECT, "Aralık dışı yüzde", ["availability"],
                      f"Kullanılırlık (A) {a}; 0–100 aralığı dışında.", ACT_REJECT,
                      observed_value=str(a))]
    return []


def r5_performance_impossible(rec, raw) -> list[Issue]:
    """P (Performans) fiziksel olarak imkânsız derecede yüksek (>%300).
    Not: P'nin 100'ü aşması NORMAL olabilir (ideal cycle'dan hızlı); bu yüzden
    sadece aşırı değerleri reddediyoruz (örn. %348500 gibi bozuk kayıtlar)."""
    p = _f(rec, "performance")
    if p is not None and p > PERF_IMPOSSIBLE:
        return [Issue("R5", REJECT, "İmkânsız performans", ["performance"],
                      f"Performans (P) {p}%; fiziksel üst sınırın (>{PERF_IMPOSSIBLE:.0f}%) "
                      f"çok üstünde, bozuk kayıt.", ACT_REJECT, observed_value=str(p))]
    return []


def r6_output_without_runtime(rec, raw) -> list[Issue]:
    """Üretim var ama çalışma süresi sıfır. Sıfır çalışmada üretim imkânsız."""
    u, cs = _f(rec, "uretilen"), _f(rec, "calisma_sure")
    if u is not None and cs is not None and u > 0 and cs == 0:
        return [Issue("R6", REJECT, "Çalışmasız üretim", ["uretilen", "calisma_sure"],
                      f"Üretilen={u} fakat çalışma süresi 0; sıfır çalışmada üretim olamaz.",
                      ACT_REJECT, observed_value=f"uretilen={u}, calisma=0")]
    return []


def r7_missing_shift(rec, raw) -> list[Issue]:
    """Vardiya eksik veya {1,2,3} dışında. API gönderimi vardiya bazlı olduğundan
    vardiyasız kayıt hedef sisteme aktarılamaz (zorunlu alan)."""
    v = rec.get("vardiya")
    if v is None or v not in VALID_SHIFTS:
        return [Issue("R7", REJECT, "Eksik/geçersiz vardiya", ["vardiya"],
                      f"Vardiya '{raw.get('vardiya', '')}' eksik/geçersiz; "
                      f"1/2/3 olmalı (API zorunlu alanı).", ACT_REJECT,
                      observed_value=raw.get("vardiya") or "(boş)")]
    return []


def r8_missing_station(rec, raw) -> list[Issue]:
    """İş istasyonu (makine) eksik. machine_count ve istasyon raporları için zorunlu."""
    if not (rec.get("is_istasyon_adi") or "").strip():
        return [Issue("R8", REJECT, "Eksik istasyon", ["is_istasyon_adi"],
                      "İş istasyonu (makine kodu) boş; üretim bir makineye atanmalı.",
                      ACT_REJECT, observed_value="(boş)")]
    return []


# ─────────────────────────────────────────────────────────────────────────────
# WARN — şüpheli, kullanıcı incelemeli (onaylanmadan API'ye gitmez)
# ─────────────────────────────────────────────────────────────────────────────
def w1_performance_high(rec, raw) -> list[Issue]:
    """P yüksek (150–300%). Mümkün ama şüpheli; ideal cycle yanlış tanımlı olabilir."""
    p = _f(rec, "performance")
    if p is not None and PERF_OVERSHOOT_OK < p <= PERF_IMPOSSIBLE:
        return [Issue("W1", WARN, "Yüksek performans", ["performance"],
                      f"Performans (P) {p}%; alışılmadık derecede yüksek (incelenmeli).",
                      ACT_WARN, observed_value=str(p))]
    return []


def w2_downtime_decomposition(rec, raw) -> list[Issue]:
    """Toplam duruş ≠ planlı + plansız. Süre bileşenleri toplamı tutmuyor.
    Datada toplam=250 sabit sentinel görülüyor (bozuk decomposition)."""
    ds, pl, ps = _f(rec, "durus_sure"), _f(rec, "planli_durus"), _f(rec, "plansiz_durus")
    if None not in (ds, pl, ps) and abs((pl + ps) - ds) > TOL_DOWNTIME:
        return [Issue("W2", WARN, "Tutarsız duruş süresi", ["durus_sure", "planli_durus", "plansiz_durus"],
                      f"Toplam duruş ({ds}) ≠ planlı+plansız ({pl}+{ps}={pl + ps}).",
                      ACT_WARN, observed_value=f"durus={ds}, planli={pl}, plansiz={ps}",
                      suggested_value=f"{pl + ps:.2f}")]
    return []


# ─────────────────────────────────────────────────────────────────────────────
# FIXABLE — tutarsız ama matematiksel düzeltme önerilebilir
# ─────────────────────────────────────────────────────────────────────────────
def f1_oee_recompute(rec, raw) -> list[Issue]:
    """OEE ≠ A·P·Q/10000. Bileşenlerden yeniden hesaplanabilir."""
    a, p, q, o = _f(rec, "availability"), _f(rec, "performance"), _f(rec, "quality"), _f(rec, "oee")
    if None not in (a, p, q, o):
        calc = a * p * q / 10000
        if abs(calc - o) > TOL_OEE:
            return [Issue("F1", FIXABLE, "OEE bileşen tutarsızlığı", ["oee"],
                          f"OEE ({o}) ≠ A·P·Q/10000 ({calc:.2f}).", ACT_FIX,
                          observed_value=str(o), suggested_value=f"{calc:.2f}")]
    return []


def f2_quality_recompute(rec, raw) -> list[Issue]:
    """Q ≠ (Üretilen−Hatalı)/Üretilen·100. (hatali>uretilen ise bu R2'ye girer.)"""
    q, u, h = _f(rec, "quality"), _f(rec, "uretilen"), _f(rec, "hatali")
    if None not in (q, u, h) and u > 0 and h <= u:
        calc = (u - h) / u * 100
        if abs(calc - q) > TOL_QUALITY:
            return [Issue("F2", FIXABLE, "Kalite hesap tutarsızlığı", ["quality"],
                          f"Q ({q}) ≠ (uretilen−hatali)/uretilen·100 ({calc:.2f}).",
                          ACT_FIX, observed_value=str(q), suggested_value=f"{calc:.2f}")]
    return []


# ─────────────────────────────────────────────────────────────────────────────
# INFO — hata DEĞİL; gözlem / data lineage (kayıt durumunu etkilemez)
# ─────────────────────────────────────────────────────────────────────────────
def i1_oee_above_100(rec, raw) -> list[Issue]:
    """OEE>100. P>100'ün (ideal cycle üstü hız) matematiksel sonucu; HATA DEĞİL.
    Gönderimde oe_value 0–100'e clamp edilir. (Yanlış pozitiften kaçınma kararı.)"""
    o = _f(rec, "oee")
    if o is not None and o > 100:
        return [Issue("I1", INFO, "OEE>100 (normal overshoot)", ["oee"],
                      f"OEE {o}>100; performans>100'den kaynaklanır, hata değildir. "
                      f"Gönderimde 100'e clamp edilir.", ACT_INFO,
                      observed_value=str(o), suggested_value="100.00")]
    return []


def i2_idle_no_production(rec, raw) -> list[Issue]:
    """Tüm metrikler ve üretim sıfır → makine boşta/çalışmamış. Hata değil ama
    API agregasyonuna dahil edilmez (aktif makine sayılmaz)."""
    keys = ["availability", "performance", "quality", "oee",
            "calisma_sure", "durus_sure", "uretilen", "hatali"]
    vals = [_f(rec, k) for k in keys]
    if all(v is not None and v == 0 for v in vals):
        return [Issue("I2", INFO, "Boşta/üretimsiz kayıt", keys,
                      "Tüm metrikler ve üretim 0; makine boşta. API agregasyonuna dahil "
                      "edilmez.", ACT_INFO, observed_value="hepsi 0")]
    return []


def i3_missing_product(rec, raw) -> list[Issue]:
    """Stok adı (ürün) boş. API payload'ında kullanılmaz; veri tamlığı bilgisidir."""
    if not (rec.get("stok_adi") or "").strip():
        return [Issue("I3", INFO, "Eksik ürün adı", ["stok_adi"],
                      "Stok adı (ürün) boş; gönderim için zorunlu değil, raporlamada eksik.",
                      ACT_INFO, observed_value="(boş)")]
    return []


def i4_missing_order_no(rec, raw) -> list[Issue]:
    """İş emri no boş. API'de kullanılmaz; izlenebilirlik/duplicate tespiti için önemli."""
    s = (rec.get("is_emri_no") or "").strip()
    if not s:
        return [Issue("I4", INFO, "Eksik iş emri no", ["is_emri_no"],
                      "İş emri no boş; izlenebilirlik düşer (API için zorunlu değil).",
                      ACT_INFO, observed_value="(boş)")]
    return []


def i5_availability_formula_systemic(rec, raw) -> list[Issue]:
    """A ≠ Çalışma/(Çalışma+Plansız Duruş). Datada ~%30 kayıtta görülür → SİSTEMİK.
    Tek tek reddetmek yerine sistemik anomali olarak işaretlenir (MES'in A tanımı
    referans formülden farklı olabilir). Kayıt durumunu etkilemez; raporda toplulanır."""
    a, cs, ps = _f(rec, "availability"), _f(rec, "calisma_sure"), _f(rec, "plansiz_durus")
    if None not in (a, cs, ps) and (cs + ps) > 0:
        calc = cs / (cs + ps) * 100
        if abs(calc - a) > TOL_AVAILABILITY:
            return [Issue("I5", INFO, "Kullanılırlık formül sapması (sistemik)",
                          ["availability", "calisma_sure", "plansiz_durus"],
                          f"A ({a}) ≠ Çalışma/(Çalışma+Plansız)·100 ({calc:.2f}); "
                          f"sistemik tutarsızlık (toplu raporlanır).", ACT_INFO,
                          observed_value=str(a), suggested_value=f"{calc:.2f}",
                          is_systemic=True)]
    return []


# Kuralların çalıştırma sırası (rapor okunabilirliği için şiddet sırasında)
PER_RECORD_RULES = [
    r1_negative_value, r2_scrap_exceeds_output, r3_quality_out_of_range,
    r4_availability_out_of_range, r5_performance_impossible, r6_output_without_runtime,
    r7_missing_shift, r8_missing_station,
    w1_performance_high, w2_downtime_decomposition,
    f1_oee_recompute, f2_quality_recompute,
    i1_oee_above_100, i2_idle_no_production, i3_missing_product, i4_missing_order_no,
    i5_availability_formula_systemic,
]
