"""Hedef sisteme veri gönderim endpoint'leri (5.5)."""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api_client import get_submittable_units, synchronize
from app.config import settings
from app.db import get_db
from app.models import Submission
from app.schemas import SubmissionUnit, SubmitResult

router = APIRouter(prefix="/api/submit", tags=["submit"])


@router.get("/units", response_model=list[SubmissionUnit])
def preview_units(db: Session = Depends(get_db)):
    """Gönderilecek (tarih, vardiya) agrega birimlerini önizler; mevcut gönderim
    durumlarını (idempotency) ekler."""
    units = get_submittable_units(db)
    existing = {
        (s.production_date, s.shift): s
        for s in db.query(Submission).all()
    }
    out = []
    for u in units:
        s = existing.get((u.production_date, u.shift))
        out.append(SubmissionUnit(
            production_date=u.production_date, shift=u.shift,
            machine_count=u.machine_count, total_production_units=u.total_production_units,
            oe_value=u.oe_value, record_count=u.record_count,
            status=(s.status if s else "pending"),
            submission_id=(s.submission_id if s else None),
            http_status=(s.http_status if s else None),
            error_message=(s.error_message if s else None),
            attempts=(s.attempts if s else 0),
        ))
    return out


@router.post("", response_model=SubmitResult)
async def submit(force_resend: bool = Query(False), db: Session = Depends(get_db)):
    """Doğrulanmış kayıtları hedef API'ye gönderir (idempotent, retry/backoff, async).
    force_resend=True başarılı birimleri de yeniden gönderir."""
    return await synchronize(db, force_resend=force_resend)


@router.get("/history")
def history(db: Session = Depends(get_db), limit: int = Query(500, le=5000)):
    """Gönderim geçmişi (hangi kayıt ne zaman, hangi cevapla) — bonus."""
    subs = (
        db.query(Submission)
        .order_by(Submission.production_date.desc(), Submission.shift.desc())
        .limit(limit).all()
    )
    return [
        {
            "id": s.id, "production_date": s.production_date, "shift": s.shift,
            "status": s.status, "submission_id": s.submission_id,
            "http_status": s.http_status, "attempts": s.attempts,
            "record_count": s.record_count,
            "payload": json.loads(s.payload_json) if s.payload_json else None,
            "response": json.loads(s.response_json) if s.response_json else None,
            "error_message": s.error_message,
            "submitted_at": s.submitted_at.isoformat() if s.submitted_at else None,
        }
        for s in subs
    ]


@router.get("/config")
def submit_config():
    """Gönderim hedefi yapılandırması (UI bilgilendirmesi; key MASKELENİR)."""
    key = settings.production_api_key or ""
    masked = (key[:4] + "…" + key[-2:]) if len(key) > 6 else ("(boş)" if not key else "****")
    return {
        "submit_url": settings.submit_url,
        "api_key_set": bool(key) and key != "replace-with-your-assigned-key",
        "api_key_masked": masked,
        "verify_ssl": settings.api_verify_ssl,
        "max_retries": settings.api_max_retries,
    }
