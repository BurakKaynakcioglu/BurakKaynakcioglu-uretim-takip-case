"""Validasyon motoru — kuralları çalıştırır, kaydın durumunu belirler,
satırlar-arası (duplicate iş emri) kontrolleri yapar, kural kataloğunu sunar."""
from __future__ import annotations

from app.constants import (
    STATUS_CLEAN,
    STATUS_REJECTED,
    STATUS_SUSPECT,
)
from app.validation.rules import (
    FIXABLE,
    INFO,
    REJECT,
    WARN,
    ACT_WARN,
    Issue,
    PER_RECORD_RULES,
)


def status_from_issues(issues: list[Issue]) -> str:
    """En şiddetli sorun kaydın durumunu belirler. info durumu etkilemez."""
    sevs = {i.severity for i in issues}
    if REJECT in sevs:
        return STATUS_REJECTED
    if WARN in sevs or FIXABLE in sevs:
        return STATUS_SUSPECT
    return STATUS_CLEAN


def validate_record(rec: dict, raw: dict) -> tuple[list[Issue], str]:
    """Tek bir normalize edilmiş kaydı tüm per-record kurallardan geçirir."""
    issues: list[Issue] = []
    for rule in PER_RECORD_RULES:
        issues.extend(rule(rec, raw))
    return issues, status_from_issues(issues)


def _content_signature(rec: dict) -> tuple:
    """Bir kaydın iş-emri-dışı içerik imzası (çelişki tespiti için)."""
    keys = ["tarih", "is_istasyon_adi", "vardiya", "availability", "performance",
            "quality", "oee", "calisma_sure", "durus_sure", "uretilen", "hatali"]
    return tuple(rec.get(k) for k in keys)


def detect_cross_row_issues(records: list[dict]) -> dict[int, list[Issue]]:
    """Satırlar-arası kurallar.

    X1 — Duplicate iş emri no: aynı iş emri birden fazla kayıtta ve içerikleri
    FARKLI ise (çelişki) her ikisi de işaretlenir. (Tam-aynı satırlar importer'da
    row_hash ile zaten elenir; buradaki durum aynı kimlik + farklı veri.)

    `records`: her biri {"index": i, "is_emri_no": str|None, "rec": dict} olan liste.
    Dönüş: {index -> [Issue]}
    """
    by_order: dict[str, list[dict]] = {}
    for item in records:
        order = (item["is_emri_no"] or "").strip()
        if order:
            by_order.setdefault(order, []).append(item)

    result: dict[int, list[Issue]] = {}
    for order, group in by_order.items():
        if len(group) < 2:
            continue
        sigs = {_content_signature(g["rec"]) for g in group}
        if len(sigs) > 1:  # aynı iş emri, farklı içerik → çelişki
            other_ids = [g["index"] for g in group]
            for g in group:
                peers = [str(x) for x in other_ids if x != g["index"]]
                result.setdefault(g["index"], []).append(
                    Issue("X1", WARN, "Çakışan duplicate iş emri", ["is_emri_no"],
                          f"İş emri {order} birden fazla kayıtta farklı verilerle var "
                          f"(satırlar: {', '.join(str(i) for i in other_ids)}); "
                          f"hangisi doğru belirsiz.", ACT_WARN,
                          observed_value=order, extra={"peers": peers}))
    return result


# ─────────────────────────────────────────────────────────────────────────────
# Kural kataloğu — UI/README dokümantasyonu için (PDF: "validasyon kurallarının
# açıklaması" ve bonus: "UI'dan düzenlenebilir kurallar" temeli).
# ─────────────────────────────────────────────────────────────────────────────
ISSUE_CATALOG = [
    {"code": "R1", "severity": REJECT, "category": "Negatif değer",
     "action": "reddet", "description": "Süre/miktar/yüzde alanında negatif değer (sentinel -10/-3)."},
    {"code": "R2", "severity": REJECT, "category": "Tutarsız fire-üretim",
     "action": "reddet", "description": "Hatalı miktar üretilen miktarı aşıyor (fire alt kümedir)."},
    {"code": "R3", "severity": REJECT, "category": "Aralık dışı kalite",
     "action": "reddet", "description": "Kalite (Q) 0–100 dışında."},
    {"code": "R4", "severity": REJECT, "category": "Aralık dışı kullanılırlık",
     "action": "reddet", "description": "Kullanılırlık (A) 0–100 dışında."},
    {"code": "R5", "severity": REJECT, "category": "İmkânsız performans",
     "action": "reddet", "description": "Performans (P) >%300; bozuk kayıt."},
    {"code": "R6", "severity": REJECT, "category": "Çalışmasız üretim",
     "action": "reddet", "description": "Üretim>0 fakat çalışma süresi 0."},
    {"code": "R7", "severity": REJECT, "category": "Eksik/geçersiz vardiya",
     "action": "reddet", "description": "Vardiya boş veya {1,2,3} dışında (API zorunlu)."},
    {"code": "R8", "severity": REJECT, "category": "Eksik istasyon",
     "action": "reddet", "description": "İş istasyonu (makine) boş."},
    {"code": "W1", "severity": WARN, "category": "Yüksek performans",
     "action": "uyar", "description": "P 150–300%; mümkün ama şüpheli."},
    {"code": "W2", "severity": WARN, "category": "Tutarsız duruş süresi",
     "action": "uyar", "description": "Toplam duruş ≠ planlı+plansız (sentinel 250)."},
    {"code": "X1", "severity": WARN, "category": "Çakışan duplicate iş emri",
     "action": "uyar", "description": "Aynı iş emri no, farklı içerikli birden fazla kayıt."},
    {"code": "F1", "severity": FIXABLE, "category": "OEE bileşen tutarsızlığı",
     "action": "düzelt", "description": "OEE ≠ A·P·Q/10000; bileşenlerden düzeltilebilir."},
    {"code": "F2", "severity": FIXABLE, "category": "Kalite hesap tutarsızlığı",
     "action": "düzelt", "description": "Q ≠ (üretilen−hatalı)/üretilen; düzeltilebilir."},
    {"code": "I1", "severity": INFO, "category": "OEE>100 (normal overshoot)",
     "action": "bilgi", "description": "OEE>100, P>100'ün sonucu; hata değil, gönderimde clamp."},
    {"code": "I2", "severity": INFO, "category": "Boşta/üretimsiz kayıt",
     "action": "bilgi", "description": "Tüm metrikler 0; API agregasyonundan dışlanır."},
    {"code": "I3", "severity": INFO, "category": "Eksik ürün adı",
     "action": "bilgi", "description": "Stok adı boş (gönderim için zorunlu değil)."},
    {"code": "I4", "severity": INFO, "category": "Eksik iş emri no",
     "action": "bilgi", "description": "İş emri no boş (izlenebilirlik düşer)."},
    {"code": "I5", "severity": INFO, "category": "Kullanılırlık formül sapması (sistemik)",
     "action": "bilgi", "description": "A ≠ Çalışma/(Çalışma+Plansız); ~%30 → sistemik bulgu."},
]
