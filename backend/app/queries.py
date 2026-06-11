"""Paylaşılan filtre oluşturucu — filtreleme ekranı ve dashboard aynı mantığı kullanır."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Query, Session

from app.models import ProductionRecord, ValidationIssue


class FilterParams:
    def __init__(
        self,
        date_from: str | None = None,
        date_to: str | None = None,
        shifts: list[int] | None = None,
        stations: list[str] | None = None,
        product: str | None = None,
        oee_min: float | None = None,
        oee_max: float | None = None,
        only_problematic: bool = False,
        status: list[str] | None = None,
    ):
        self.date_from = date_from
        self.date_to = date_to
        self.shifts = shifts or []
        self.stations = stations or []
        self.product = product
        self.oee_min = oee_min
        self.oee_max = oee_max
        self.only_problematic = only_problematic
        self.status = status or []


def build_query(db: Session, p: FilterParams) -> Query:
    q = db.query(ProductionRecord)
    if p.date_from:
        q = q.filter(ProductionRecord.tarih >= p.date_from)
    if p.date_to:
        q = q.filter(ProductionRecord.tarih <= p.date_to)
    if p.shifts:
        q = q.filter(ProductionRecord.vardiya.in_(p.shifts))
    if p.stations:
        q = q.filter(ProductionRecord.is_istasyon_adi.in_(p.stations))
    if p.product:
        q = q.filter(ProductionRecord.stok_adi.ilike(f"%{p.product}%"))
    if p.oee_min is not None:
        q = q.filter(ProductionRecord.oee >= p.oee_min)
    if p.oee_max is not None:
        q = q.filter(ProductionRecord.oee <= p.oee_max)
    if p.status:
        q = q.filter(ProductionRecord.status.in_(p.status))
    if p.only_problematic:
        # En az bir reject/warn/fixable sorunu olan kayıtlar (info hariç)
        sub = select(ValidationIssue.record_pk).where(
            ValidationIssue.severity.in_(["reject", "warn", "fixable"])
        )
        q = q.filter(ProductionRecord.id.in_(sub))
    return q.order_by(ProductionRecord.tarih, ProductionRecord.id)
