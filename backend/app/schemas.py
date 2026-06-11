"""Pydantic şemaları — API sözleşmeleri ve iç DTO'lar."""
from datetime import date
from typing import Any

from pydantic import BaseModel, Field, field_validator


# ─────────────────────────────────────────────────────────────────────────────
# Alanlar: oe_value, machine_count, shift, total_production_units, production_date
# ─────────────────────────────────────────────────────────────────────────────
class SubmitPayload(BaseModel):
    """Hedef sisteme POST edilen JSON gövdesi.

    Kısıtlar, gönderim öncesi client tarafında doğrulanır ki 422 almayalım.
    """

    oe_value: float = Field(..., ge=0.0, le=100.0, description="OEE yüzdesi 0-100")
    machine_count: int = Field(..., ge=1, le=1000, description="Vardiyadaki aktif makine sayısı")
    shift: int = Field(..., ge=1, le=3, description="1 Sabah / 2 Öğle / 3 Gece")
    total_production_units: int = Field(
        ..., ge=1, le=1_000_000, description="Toplam üretim (reject dahil)"
    )
    production_date: str = Field(..., description="YYYY-MM-DD, gelecek tarih kabul edilmez")

    @field_validator("production_date")
    @classmethod
    def _no_future_date(cls, v: str) -> str:
        d = date.fromisoformat(v)  # format hatalıysa ValueError -> 422
        if d > date.today():
            raise ValueError("production_date gelecekte olamaz")
        return v


# ─────────────────────────────────────────────────────────────────────────────
# Import özet raporu (5.1)
# ─────────────────────────────────────────────────────────────────────────────
class IssueBreakdown(BaseModel):
    rule_code: str
    severity: str
    category: str
    count: int
    suggested_action: str
    is_systemic: bool = False
    sample_record_ids: list[int] = []


class ImportSummary(BaseModel):
    batch_id: int
    filename: str
    total_rows: int
    imported_rows: int
    duplicate_rows: int
    rejected_rows: int
    suspect_rows: int
    clean_rows: int
    is_duplicate_file: bool = False
    message: str = ""
    issue_breakdown: list[IssueBreakdown] = []


# ─────────────────────────────────────────────────────────────────────────────
# Validasyon raporu (5.4)
# ─────────────────────────────────────────────────────────────────────────────
class IssueOut(BaseModel):
    id: int
    record_pk: int
    source_record_id: int | None
    rule_code: str
    severity: str
    category: str
    fields: str
    message: str
    suggested_action: str
    observed_value: str | None
    suggested_value: str | None
    is_systemic: bool

    model_config = {"from_attributes": True}


# ─────────────────────────────────────────────────────────────────────────────
# Manuel düzeltme / reddetme (5.4)
# ─────────────────────────────────────────────────────────────────────────────
class FixRequest(BaseModel):
    updates: dict[str, Any] = Field(default_factory=dict, description="alan->yeni değer")
    actor: str = "user"


class RejectRequest(BaseModel):
    actor: str = "user"
    reason: str | None = None


# ─────────────────────────────────────────────────────────────────────────────
# Gönderim (5.5)
# ─────────────────────────────────────────────────────────────────────────────
class SubmissionUnit(BaseModel):
    """UI'da gösterilen, gönderilebilir (tarih, vardiya) agrega birimi."""

    production_date: str
    shift: int
    machine_count: int
    total_production_units: int
    oe_value: float
    record_count: int
    status: str = "pending"
    submission_id: int | None = None
    http_status: int | None = None
    error_message: str | None = None
    attempts: int = 0


class SubmitResult(BaseModel):
    total_units: int
    success_count: int
    failed_count: int
    skipped_count: int
    details: list[SubmissionUnit] = []
