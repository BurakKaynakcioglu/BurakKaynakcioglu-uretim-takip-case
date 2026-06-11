"""Router'lar için ortak bağımlılıklar — özellikle filtre query param parse."""
from __future__ import annotations

from fastapi import Query

from app.queries import FilterParams


def filter_params(
    date_from: str | None = Query(None, description="YYYY-MM-DD"),
    date_to: str | None = Query(None, description="YYYY-MM-DD"),
    shifts: list[int] | None = Query(None, description="Vardiya (çoklu)"),
    stations: list[str] | None = Query(None, description="İstasyon (çoklu)"),
    product: str | None = Query(None, description="Stok adı içerir"),
    oee_min: float | None = Query(None, ge=0, le=200),
    oee_max: float | None = Query(None, ge=0, le=200),
    only_problematic: bool = Query(False),
    status: list[str] | None = Query(None, description="clean/suspect/rejected/fixed"),
) -> FilterParams:
    return FilterParams(
        date_from=date_from, date_to=date_to, shifts=shifts, stations=stations,
        product=product, oee_min=oee_min, oee_max=oee_max,
        only_problematic=only_problematic, status=status,
    )
