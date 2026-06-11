"""Validasyon raporu, manuel düzeltme/reddetme ve audit trail (5.4)."""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.constants import (
    NUMERIC_FIELDS,
    STATUS_FIXED,
    STATUS_REJECTED,
)
from app.db import get_db
from app.excel import xlsx_response
from app.models import AuditLog, ProductionRecord, ValidationIssue
from app.schemas import FixRequest, IssueOut, RejectRequest
from app.validation import ISSUE_CATALOG, validate_record
from app.validation.engine import status_from_issues

router = APIRouter(prefix="/api/validation", tags=["validation"])

INT_FIELDS = {"uretilen", "hatali", "vardiya"}
EDITABLE_FIELDS = set(NUMERIC_FIELDS) | {
    "tarih", "is_emri_no", "is_istasyon_adi", "stok_adi", "vardiya",
    "is_merkezi_no", "is_merkezi_adi",
}


# ── Kural kataloğu (UI/README dokümantasyonu) ──
@router.get("/rules")
def get_rules():
    return ISSUE_CATALOG


# ── Sorun listesi (filtreli, sayfalı) ──
@router.get("/issues", response_model=list[IssueOut])
def list_issues(
    db: Session = Depends(get_db),
    severity: list[str] | None = Query(None),
    rule_code: str | None = Query(None),
    systemic_only: bool = Query(False),
    limit: int = Query(200, le=2000),
    offset: int = Query(0, ge=0),
):
    q = db.query(ValidationIssue)
    if severity:
        q = q.filter(ValidationIssue.severity.in_(severity))
    if rule_code:
        q = q.filter(ValidationIssue.rule_code == rule_code)
    if systemic_only:
        q = q.filter(ValidationIssue.is_systemic.is_(True))
    q = q.order_by(ValidationIssue.severity, ValidationIssue.rule_code,
                   ValidationIssue.source_record_id)
    return q.offset(offset).limit(limit).all()


# ── Özet (kural/şiddet bazlı sayımlar + sistemik bulgular) ──
@router.get("/summary")
def summary(db: Session = Depends(get_db)):
    rows = (
        db.query(
            ValidationIssue.rule_code, ValidationIssue.severity,
            ValidationIssue.category, ValidationIssue.is_systemic,
            func.count(ValidationIssue.id),
        )
        .group_by(ValidationIssue.rule_code, ValidationIssue.severity,
                  ValidationIssue.category, ValidationIssue.is_systemic)
        .all()
    )
    by_rule = [
        {"rule_code": rc, "severity": sev, "category": cat,
         "is_systemic": bool(sys), "count": cnt}
        for rc, sev, cat, sys, cnt in rows
    ]
    by_rule.sort(key=lambda x: x["rule_code"])
    status_counts = dict(
        db.query(ProductionRecord.status, func.count(ProductionRecord.id))
        .group_by(ProductionRecord.status).all()
    )
    return {
        "by_rule": by_rule,
        "status_counts": status_counts,
        "total_records": db.query(func.count(ProductionRecord.id)).scalar(),
    }


# ── Tek kayıt detayı (sorunları + ham veri) ──
@router.get("/record/{pk}")
def get_record(pk: int, db: Session = Depends(get_db)):
    rec = db.get(ProductionRecord, pk)
    if not rec:
        raise HTTPException(404, "Kayıt bulunamadı")
    issues = db.query(ValidationIssue).filter_by(record_pk=pk).all()
    audit = db.query(AuditLog).filter_by(record_pk=pk).order_by(AuditLog.id).all()
    return {
        "record": _record_dict(rec),
        "issues": [IssueOut.model_validate(i).model_dump() for i in issues],
        "audit": [_audit_dict(a) for a in audit],
    }


# ── Manuel düzeltme ──
@router.post("/record/{pk}/fix")
def fix_record(pk: int, req: FixRequest, db: Session = Depends(get_db)):
    rec = db.get(ProductionRecord, pk)
    if not rec:
        raise HTTPException(404, "Kayıt bulunamadı")

    for field, new_val in req.updates.items():
        if field not in EDITABLE_FIELDS:
            raise HTTPException(400, f"Düzenlenemez alan: {field}")
        old_val = getattr(rec, field)
        cast = _cast_value(field, new_val)
        setattr(rec, field, cast)
        db.add(AuditLog(record_pk=pk, source_record_id=rec.source_record_id,
                        field=field, old_value=_s(old_val), new_value=_s(cast),
                        action="fix", actor=req.actor))

    _revalidate(db, rec, prefer_fixed=True)
    db.commit()
    return get_record(pk, db)


# ── Reddetme ──
@router.post("/record/{pk}/reject")
def reject_record(pk: int, req: RejectRequest, db: Session = Depends(get_db)):
    rec = db.get(ProductionRecord, pk)
    if not rec:
        raise HTTPException(404, "Kayıt bulunamadı")
    old = rec.status
    rec.status = STATUS_REJECTED
    db.add(AuditLog(record_pk=pk, source_record_id=rec.source_record_id,
                    field="status", old_value=old, new_value=STATUS_REJECTED,
                    action="reject", actor=req.actor))
    db.commit()
    return get_record(pk, db)


# ── Onaylama (uyarıya rağmen temiz kabul et — bilinen kabul edilebilir outlier) ──
@router.post("/record/{pk}/approve")
def approve_record(pk: int, req: RejectRequest, db: Session = Depends(get_db)):
    rec = db.get(ProductionRecord, pk)
    if not rec:
        raise HTTPException(404, "Kayıt bulunamadı")
    if any(i.severity == "reject" for i in rec.issues):
        raise HTTPException(400, "Reddedilen (hard hata) kayıt onaylanamaz; önce düzeltin.")
    old = rec.status
    rec.status = STATUS_FIXED
    db.add(AuditLog(record_pk=pk, source_record_id=rec.source_record_id,
                    field="status", old_value=old, new_value=STATUS_FIXED,
                    action="approve", actor=req.actor))
    db.commit()
    return get_record(pk, db)


# ── İndirilebilir validasyon raporu (bonus: Excel export) ──
@router.get("/report.xlsx")
def download_report_xlsx(db: Session = Depends(get_db)):
    """Tüm validasyon sorunlarını tek sayfalık Excel (.xlsx) olarak indirir."""
    issues = (
        db.query(ValidationIssue)
        .order_by(ValidationIssue.severity, ValidationIssue.rule_code,
                  ValidationIssue.source_record_id)
        .all()
    )
    headers = ["record_id", "rule_code", "severity", "category", "fields",
               "message", "suggested_action", "observed_value", "suggested_value",
               "is_systemic"]
    rows = (
        [i.source_record_id, i.rule_code, i.severity, i.category, i.fields,
         i.message, i.suggested_action, i.observed_value or "",
         i.suggested_value or "", i.is_systemic]
        for i in issues
    )
    return xlsx_response("validation_report.xlsx", "Validasyon", headers, rows)


# ── yardımcılar ──
def _revalidate(db: Session, rec: ProductionRecord, prefer_fixed: bool) -> None:
    """Kaydı yeniden doğrular, eski issue'larını silip yenilerini yazar, durumu günceller."""
    recd = _record_dict(rec)
    raw = json.loads(rec.raw_json) if rec.raw_json else {}
    issues, status = validate_record(recd, raw)
    db.query(ValidationIssue).filter_by(record_pk=rec.id).delete()
    for iss in issues:
        db.add(ValidationIssue(
            record_pk=rec.id, source_record_id=rec.source_record_id,
            rule_code=iss.rule_code, severity=iss.severity, category=iss.category,
            fields=",".join(iss.fields), message=iss.message,
            suggested_action=iss.suggested_action, observed_value=iss.observed_value,
            suggested_value=iss.suggested_value, is_systemic=iss.is_systemic,
        ))
    # Düzeltme sonrası sorun kalmadıysa 'fixed' (gönderime uygun)
    if prefer_fixed and status == "clean":
        rec.status = STATUS_FIXED
    else:
        rec.status = status_from_issues(issues)


def _cast_value(field: str, value):
    if value is None or value == "":
        return None
    if field in INT_FIELDS:
        return int(float(value))
    if field in NUMERIC_FIELDS:
        return float(value)
    return str(value).strip()


def _record_dict(rec: ProductionRecord) -> dict:
    return {
        "id": rec.id, "source_record_id": rec.source_record_id, "status": rec.status,
        "tarih": rec.tarih, "is_emri_no": rec.is_emri_no,
        "is_merkezi_no": rec.is_merkezi_no, "is_merkezi_adi": rec.is_merkezi_adi,
        "is_istasyon_adi": rec.is_istasyon_adi, "stok_adi": rec.stok_adi,
        "vardiya": rec.vardiya, "availability": rec.availability,
        "performance": rec.performance, "quality": rec.quality, "oee": rec.oee,
        "calisma_sure": rec.calisma_sure, "durus_sure": rec.durus_sure,
        "planli_durus": rec.planli_durus, "plansiz_durus": rec.plansiz_durus,
        "uretilen": rec.uretilen, "hatali": rec.hatali,
    }


def _audit_dict(a: AuditLog) -> dict:
    return {"id": a.id, "field": a.field, "old_value": a.old_value,
            "new_value": a.new_value, "action": a.action, "actor": a.actor,
            "timestamp": a.timestamp.isoformat()}


def _s(v):
    return None if v is None else str(v)
