"""Dashboard metrikleri (5.3) — filtreye duyarlı."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.constants import STATUS_REJECTED
from app.db import get_db
from app.metrics import compute_dashboard
from app.models import ProductionRecord
from app.queries import FilterParams, build_query
from app.routers.deps import filter_params

router = APIRouter(prefix="/api/metrics", tags=["metrics"])


@router.get("")
def dashboard(db: Session = Depends(get_db), p: FilterParams = Depends(filter_params)):
    q = build_query(db, p)
    # Dashboard güvenilir veriyi raporlar: status açıkça seçilmediyse reddedilenleri
    # (bozuk/imkânsız metrikli) hariç tut — aksi halde KPI'lar çarpıtılır.
    if not p.status:
        q = q.filter(ProductionRecord.status != STATUS_REJECTED)
    return compute_dashboard(q.all())
