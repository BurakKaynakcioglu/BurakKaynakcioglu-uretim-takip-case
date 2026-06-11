"""CSV içe aktarma: cp1254 okuma, POZİSYONEL kolon eşleme, normalize,
dosya/satır duplicate kontrolü ve validasyon entegrasyonu.

Header bozuk olduğundan kolonlar isimle değil sırayla eşlenir (constants.CANONICAL_COLUMNS).
"""
from __future__ import annotations

import hashlib
import io
import json
from collections import Counter, defaultdict
from datetime import date, datetime

import pandas as pd
from sqlalchemy.orm import Session

from app.constants import CANONICAL_COLUMNS, NUMERIC_FIELDS
from app.models import ImportBatch, ProductionRecord, ValidationIssue
from app.schemas import ImportSummary, IssueBreakdown
from app.validation import detect_cross_row_issues, validate_record

INT_FIELDS = {"uretilen", "hatali"}
DATE_FORMATS = ["%m/%d/%Y", "%d.%m.%Y", "%d/%m/%Y", "%Y-%m-%d", "%m-%d-%Y"]


# ── Normalize yardımcıları ───────────────────────────────────────────────────
def _clean_str(s) -> str | None:
    if s is None:
        return None
    s = str(s).strip()
    return s or None


def _parse_number(s):
    """Sayı parse — Türkçe ondalık virgülü de tolere eder. Parse edilemezse None."""
    if s is None:
        return None
    s = str(s).strip()
    if s == "":
        return None
    try:
        return float(s)
    except ValueError:
        pass
    # "1.234,56" (binlik . ondalık ,) veya "12,5" gibi durumlar
    t = s.replace(".", "").replace(",", ".") if ("," in s and "." in s) else s.replace(",", ".")
    try:
        return float(t)
    except ValueError:
        return None


def _parse_int(s):
    v = _parse_number(s)
    if v is None:
        return None
    return int(v) if float(v).is_integer() else int(round(v))


def _parse_date(s) -> tuple[str | None, bool]:
    """Tarihi ISO YYYY-MM-DD'ye çevirir. Dönüş: (iso|None, normalized?).
    normalized=True ise format ISO değildi ve dönüştürüldü (lineage)."""
    if s is None or str(s).strip() == "":
        return None, False
    raw = str(s).strip()
    for fmt in DATE_FORMATS:
        try:
            d = datetime.strptime(raw, fmt).date()
            return d.isoformat(), fmt != "%Y-%m-%d"
        except ValueError:
            continue
    return None, False  # parse edilemedi


def normalize_row(raw: dict) -> dict:
    """Ham (string) satırı tipli canonical dict'e çevirir."""
    rec: dict = {}
    iso, _ = _parse_date(raw.get("tarih"))
    rec["tarih"] = iso
    rec["is_emri_no"] = _clean_str(raw.get("is_emri_no"))
    rec["is_merkezi_no"] = _clean_str(raw.get("is_merkezi_no"))
    rec["is_merkezi_adi"] = _clean_str(raw.get("is_merkezi_adi"))
    rec["is_istasyon_adi"] = _clean_str(raw.get("is_istasyon_adi"))
    rec["stok_adi"] = _clean_str(raw.get("stok_adi"))
    rec["vardiya"] = _parse_int(raw.get("vardiya"))
    for fld in NUMERIC_FIELDS:
        rec[fld] = _parse_int(raw.get(fld)) if fld in INT_FIELDS else _parse_number(raw.get(fld))
    return rec


def _row_hash(rec: dict) -> str:
    keys = ["tarih", "is_emri_no", "is_istasyon_adi", "vardiya", *NUMERIC_FIELDS]
    payload = "|".join("" if rec.get(k) is None else str(rec.get(k)) for k in keys)
    return hashlib.sha256(payload.encode()).hexdigest()


def _file_hash(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def read_csv(content: bytes) -> pd.DataFrame:
    """CSV'yi cp1254 ile okur, kolonları POZİSYONEL eşler, doğrular."""
    df = pd.read_csv(
        io.BytesIO(content),
        encoding="cp1254",
        header=0,
        dtype=str,
        keep_default_na=False,
        skip_blank_lines=True,
    )
    if df.shape[1] != len(CANONICAL_COLUMNS):
        raise ValueError(
            f"Beklenen {len(CANONICAL_COLUMNS)} kolon, gelen {df.shape[1]}. "
            "Dosya formatı veri sözlüğüyle uyuşmuyor."
        )
    df.columns = CANONICAL_COLUMNS
    return df


# ── Ana import akışı ─────────────────────────────────────────────────────────
def import_csv(db: Session, filename: str, content: bytes) -> ImportSummary:
    file_hash = _file_hash(content)

    # 5.1 — Aynı dosya tekrar yüklendiğinde duplicate kontrolü
    existing_batch = db.query(ImportBatch).filter_by(file_hash=file_hash).first()
    if existing_batch:
        return ImportSummary(
            batch_id=existing_batch.id, filename=filename,
            total_rows=existing_batch.total_rows, imported_rows=0,
            duplicate_rows=existing_batch.total_rows, rejected_rows=0,
            suspect_rows=0, clean_rows=0, is_duplicate_file=True,
            message=f"Bu dosya daha önce import edilmiş (batch #{existing_batch.id}). "
                    f"Tekrar import edilmedi.",
        )

    df = read_csv(content)
    total_rows = len(df)

    batch = ImportBatch(filename=filename, file_hash=file_hash, total_rows=total_rows)
    db.add(batch)
    db.flush()  # batch.id

    # Mevcut row_hash'ler (önceki importlarla satır-bazlı duplicate tespiti)
    existing_hashes = {h for (h,) in db.query(ProductionRecord.row_hash).all()}
    seen_in_file: set[str] = set()

    duplicate_rows = 0
    staged: list[dict] = []  # cross-row için: {index, source_id, rec, raw, model}

    for _, srow in df.iterrows():
        raw = {col: srow[col] for col in CANONICAL_COLUMNS}
        source_id = _parse_int(raw.get("record_id"))
        rec = normalize_row(raw)
        rh = _row_hash(rec)

        if rh in existing_hashes or rh in seen_in_file:
            duplicate_rows += 1
            continue
        seen_in_file.add(rh)

        model = ProductionRecord(
            source_record_id=source_id, import_batch_id=batch.id, row_hash=rh,
            tarih=rec["tarih"], is_emri_no=rec["is_emri_no"],
            is_merkezi_no=rec["is_merkezi_no"], is_merkezi_adi=rec["is_merkezi_adi"],
            is_istasyon_adi=rec["is_istasyon_adi"], stok_adi=rec["stok_adi"],
            vardiya=rec["vardiya"], availability=rec["availability"],
            performance=rec["performance"], quality=rec["quality"], oee=rec["oee"],
            calisma_sure=rec["calisma_sure"], durus_sure=rec["durus_sure"],
            planli_durus=rec["planli_durus"], plansiz_durus=rec["plansiz_durus"],
            uretilen=rec["uretilen"], hatali=rec["hatali"],
            raw_json=json.dumps({k: raw[k] for k in CANONICAL_COLUMNS}, ensure_ascii=False),
        )
        db.add(model)
        staged.append({"index": source_id, "source_id": source_id,
                       "rec": rec, "raw": raw, "model": model})

    db.flush()  # tüm model.id'leri al

    # ── Per-record validasyon ──
    for item in staged:
        issues, status = validate_record(item["rec"], item["raw"])
        item["issues"] = issues
        item["status"] = status

    # ── Cross-row validasyon (duplicate iş emri) ──
    cross = detect_cross_row_issues(
        [{"index": i, "is_emri_no": s["rec"].get("is_emri_no"), "rec": s["rec"]}
         for i, s in enumerate(staged)]
    )
    for idx, extra_issues in cross.items():
        staged[idx]["issues"].extend(extra_issues)
        # X1 warn → en az suspect
        from app.validation.engine import status_from_issues
        staged[idx]["status"] = status_from_issues(staged[idx]["issues"])

    # ── DB'ye yaz: issues + record.status ──
    rejected = suspect = clean = 0
    breakdown: Counter = Counter()
    breakdown_meta: dict[str, dict] = {}
    samples: dict[str, list[int]] = defaultdict(list)

    for item in staged:
        model = item["model"]
        model.status = item["status"]
        if item["status"] == "rejected":
            rejected += 1
        elif item["status"] == "suspect":
            suspect += 1
        else:
            clean += 1
        for iss in item["issues"]:
            db.add(ValidationIssue(
                record_pk=model.id, source_record_id=item["source_id"],
                rule_code=iss.rule_code, severity=iss.severity, category=iss.category,
                fields=",".join(iss.fields), message=iss.message,
                suggested_action=iss.suggested_action, observed_value=iss.observed_value,
                suggested_value=iss.suggested_value, is_systemic=iss.is_systemic,
            ))
            breakdown[iss.rule_code] += 1
            breakdown_meta[iss.rule_code] = {
                "severity": iss.severity, "category": iss.category,
                "action": iss.suggested_action, "systemic": iss.is_systemic,
            }
            if len(samples[iss.rule_code]) < 5 and item["source_id"] is not None:
                samples[iss.rule_code].append(item["source_id"])

    batch.imported_rows = len(staged)
    batch.duplicate_rows = duplicate_rows
    batch.rejected_rows = rejected
    batch.suspect_rows = suspect
    db.commit()

    issue_breakdown = [
        IssueBreakdown(
            rule_code=code, severity=meta["severity"], category=meta["category"],
            count=breakdown[code], suggested_action=meta["action"],
            is_systemic=meta["systemic"], sample_record_ids=samples[code],
        )
        for code, meta in sorted(breakdown_meta.items())
    ]

    return ImportSummary(
        batch_id=batch.id, filename=filename, total_rows=total_rows,
        imported_rows=len(staged), duplicate_rows=duplicate_rows,
        rejected_rows=rejected, suspect_rows=suspect, clean_rows=clean,
        is_duplicate_file=False,
        message=f"{len(staged)} satır import edildi; {rejected} reddedildi, "
                f"{suspect} şüpheli, {clean} temiz, {duplicate_rows} duplicate.",
        issue_breakdown=issue_breakdown,
    )
