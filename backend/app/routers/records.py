"""Filtreleme & sorgulama ekranı (5.2) — anlık filtre, sayfalama, Excel export."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.constants import CANONICAL_COLUMNS, DISPLAY_LABELS
from app.db import get_db
from app.excel import xlsx_response
from app.models import ProductionRecord
from app.queries import FilterParams, build_query
from app.routers.deps import filter_params
from app.routers.validation import _record_dict

router = APIRouter(prefix="/api/records", tags=["records"])


@router.get("")
def list_records(
    db: Session = Depends(get_db),
    p: FilterParams = Depends(filter_params),
    limit: int = Query(100, le=5000),
    offset: int = Query(0, ge=0),
):
    q = build_query(db, p)
    total = q.with_entities(func.count(ProductionRecord.id)).scalar()
    rows = q.offset(offset).limit(limit).all()
    return {"total": total, "limit": limit, "offset": offset,
            "items": [_record_dict(r) for r in rows]}


@router.get("/export.xlsx")
def export_xlsx(db: Session = Depends(get_db), p: FilterParams = Depends(filter_params)):
    """Filtrelenmiş kayıtları tek sayfalık Excel (.xlsx) olarak dışa aktar."""
    rows_q = build_query(db, p).all()
    headers = ["record_id", *[DISPLAY_LABELS[c] for c in CANONICAL_COLUMNS[1:]], "durum"]

    def _rows():
        for r in rows_q:
            d = _record_dict(r)
            yield [d["source_record_id"], d["tarih"], d["is_emri_no"],
                   d["is_merkezi_no"], d["is_merkezi_adi"], d["is_istasyon_adi"],
                   d["stok_adi"], d["vardiya"], d["availability"], d["performance"],
                   d["quality"], d["oee"], d["calisma_sure"], d["durus_sure"],
                   d["planli_durus"], d["plansiz_durus"], d["uretilen"], d["hatali"],
                   d["status"]]

    return xlsx_response("filtered_records.xlsx", "Kayıtlar", headers, _rows())


@router.get("/options")
def filter_options(db: Session = Depends(get_db)):
    """Filtre UI'ı için: distinct istasyon/ürün, tarih aralığı, vardiyalar."""
    stations = [s for (s,) in db.query(ProductionRecord.is_istasyon_adi)
                .distinct().order_by(ProductionRecord.is_istasyon_adi).all() if s]
    products = [s for (s,) in db.query(ProductionRecord.stok_adi)
                .distinct().order_by(ProductionRecord.stok_adi).all() if s]
    dmin = db.query(func.min(ProductionRecord.tarih)).scalar()
    dmax = db.query(func.max(ProductionRecord.tarih)).scalar()
    shifts = [v for (v,) in db.query(ProductionRecord.vardiya)
              .distinct().order_by(ProductionRecord.vardiya).all() if v is not None]
    return {"stations": stations, "products": products,
            "date_min": dmin, "date_max": dmax, "shifts": shifts}
