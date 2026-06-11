"""CSV import endpoint'leri (5.1)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.constants import CANONICAL_COLUMNS, DISPLAY_LABELS
from app.db import get_db
from app.importer import import_csv, normalize_row, read_csv
from app.models import ImportBatch
from app.schemas import ImportSummary

router = APIRouter(prefix="/api/import", tags=["import"])


@router.post("/preview")
async def preview(file: UploadFile = File(...)):
    """Yükleme öncesi önizleme — ilk 10 satırı (ham + normalize) döndürür, persist etmez."""
    content = await file.read()
    try:
        df = read_csv(content)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=f"CSV okunamadı: {e}")
    head = df.head(10)
    rows = []
    for _, srow in head.iterrows():
        raw = {c: srow[c] for c in CANONICAL_COLUMNS}
        rows.append({"raw": raw, "normalized": normalize_row(raw)})
    return {
        "filename": file.filename,
        "total_rows": int(len(df)),
        "columns": [{"key": c, "label": DISPLAY_LABELS[c]} for c in CANONICAL_COLUMNS],
        "preview": rows,
    }


@router.post("", response_model=ImportSummary)
async def upload(file: UploadFile = File(...), db: Session = Depends(get_db)):
    """CSV yükle, validasyon çalıştır, özet rapor döndür (duplicate dosya kontrolü dahil)."""
    if not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Sadece .csv dosyaları kabul edilir.")
    content = await file.read()
    try:
        return import_csv(db, file.filename, content)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/batches")
def list_batches(db: Session = Depends(get_db)):
    """Geçmiş import'ların listesi."""
    batches = db.query(ImportBatch).order_by(ImportBatch.id.desc()).all()
    return [
        {
            "id": b.id, "filename": b.filename, "total_rows": b.total_rows,
            "imported_rows": b.imported_rows, "duplicate_rows": b.duplicate_rows,
            "rejected_rows": b.rejected_rows, "suspect_rows": b.suspect_rows,
            "created_at": b.created_at.isoformat(),
        }
        for b in batches
    ]
