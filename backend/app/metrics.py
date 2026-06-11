"""Dashboard metrik agregasyonları (5.3). Filtrelenmiş kayıt listesi üzerinde çalışır."""
from __future__ import annotations

from collections import defaultdict

from app.models import ProductionRecord


def _wavg_oee(recs: list[ProductionRecord]) -> float:
    """Üretim-ağırlıklı ortalama OEE (üretim yoksa basit ortalama)."""
    num = sum((r.oee or 0) * (r.uretilen or 0) for r in recs)
    w = sum((r.uretilen or 0) for r in recs)
    if w:
        return round(num / w, 2)
    vals = [r.oee for r in recs if r.oee is not None]
    return round(sum(vals) / len(vals), 2) if vals else 0.0


def compute_dashboard(recs: list[ProductionRecord]) -> dict:
    total_production = sum(int(r.uretilen or 0) for r in recs)
    total_scrap = sum(int(r.hatali or 0) for r in recs)
    total_downtime = round(sum(float(r.durus_sure or 0) for r in recs), 1)

    # KPI kartları
    kpis = {
        "avg_oee": _wavg_oee(recs),
        "total_production": total_production,
        "total_scrap": total_scrap,
        "total_downtime": total_downtime,
        "scrap_rate": round(total_scrap / total_production * 100, 2) if total_production else 0.0,
        "record_count": len(recs),
    }

    # OEE trendi (günlük)
    by_date: dict[str, list[ProductionRecord]] = defaultdict(list)
    for r in recs:
        if r.tarih:
            by_date[r.tarih].append(r)
    oee_trend = [
        {"date": d, "oee": _wavg_oee(rs), "production": sum(int(x.uretilen or 0) for x in rs)}
        for d, rs in sorted(by_date.items())
    ]

    # Vardiya bazlı karşılaştırma
    by_shift: dict[int, list[ProductionRecord]] = defaultdict(list)
    for r in recs:
        if r.vardiya is not None:
            by_shift[r.vardiya].append(r)
    shift_compare = [
        {"shift": s, "oee": _wavg_oee(rs), "production": sum(int(x.uretilen or 0) for x in rs),
         "scrap": sum(int(x.hatali or 0) for x in rs)}
        for s, rs in sorted(by_shift.items())
    ]

    # İş istasyonu bazlı OEE sıralaması
    by_station: dict[str, list[ProductionRecord]] = defaultdict(list)
    for r in recs:
        if r.is_istasyon_adi:
            by_station[r.is_istasyon_adi].append(r)
    station_rank = sorted(
        [{"station": st, "oee": _wavg_oee(rs),
          "production": sum(int(x.uretilen or 0) for x in rs)}
         for st, rs in by_station.items()],
        key=lambda x: x["oee"], reverse=True,
    )

    # Kalite (Quality) dağılımı — histogram (10'luk kovalar)
    buckets = defaultdict(int)
    for r in recs:
        if r.quality is not None:
            b = min(int(r.quality // 10) * 10, 100)
            buckets[b] += 1
    quality_dist = [{"bucket": f"{b}-{b + 10}", "count": buckets.get(b, 0)}
                    for b in range(0, 100, 10)]
    quality_dist.append({"bucket": "100", "count": buckets.get(100, 0)})

    return {
        "kpis": kpis,
        "oee_trend": oee_trend,
        "shift_compare": shift_compare,
        "station_rank": station_rank,
        "quality_distribution": quality_dist,
    }
