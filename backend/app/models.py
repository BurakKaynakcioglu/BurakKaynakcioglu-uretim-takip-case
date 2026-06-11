"""SQLAlchemy ORM modelleri (SQLite).

Dört tablo:
  - production_records : import edilen ham/normalize satırlar + durum
  - validation_issues  : her satır için tespit edilen kalite sorunları
  - audit_logs         : manuel düzelt/reddet/onay geçmişi (audit trail)
  - submissions        : (tarih, vardiya) bazlı API gönderim kayıtları (idempotency)
"""
from datetime import datetime, timezone

from sqlalchemy import (
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ProductionRecord(Base):
    __tablename__ = "production_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # Kaynak CSV'deki record_id (dosya içi tekil; importlar arası tekil değil)
    source_record_id: Mapped[int | None] = mapped_column(Integer, index=True)
    import_batch_id: Mapped[int] = mapped_column(
        ForeignKey("import_batches.id"), index=True
    )
    # Duplicate tespiti: içerik hash'i (tarih+emri+istasyon+vardiya+metrikler)
    row_hash: Mapped[str] = mapped_column(String(64), index=True)

    # ── Veri alanları (normalize edilmiş) ──
    tarih: Mapped[str | None] = mapped_column(String(10), index=True)  # ISO YYYY-MM-DD
    is_emri_no: Mapped[str | None] = mapped_column(String(32), index=True)
    is_merkezi_no: Mapped[str | None] = mapped_column(String(64))
    is_merkezi_adi: Mapped[str | None] = mapped_column(String(128))
    is_istasyon_adi: Mapped[str | None] = mapped_column(String(64), index=True)
    stok_adi: Mapped[str | None] = mapped_column(String(128), index=True)
    vardiya: Mapped[int | None] = mapped_column(Integer, index=True)

    availability: Mapped[float | None] = mapped_column(Float)
    performance: Mapped[float | None] = mapped_column(Float)
    quality: Mapped[float | None] = mapped_column(Float)
    oee: Mapped[float | None] = mapped_column(Float, index=True)
    calisma_sure: Mapped[float | None] = mapped_column(Float)
    durus_sure: Mapped[float | None] = mapped_column(Float)
    planli_durus: Mapped[float | None] = mapped_column(Float)
    plansiz_durus: Mapped[float | None] = mapped_column(Float)
    uretilen: Mapped[int | None] = mapped_column(Integer)
    hatali: Mapped[int | None] = mapped_column(Integer)

    # Ham (string) değerler — parse edilemeyenleri/format sorunlarını korumak için
    raw_json: Mapped[str | None] = mapped_column(Text)

    # clean / suspect / rejected / fixed
    status: Mapped[str] = mapped_column(String(16), index=True, default="clean")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)

    issues: Mapped[list["ValidationIssue"]] = relationship(
        back_populates="record", cascade="all, delete-orphan"
    )


class ImportBatch(Base):
    __tablename__ = "import_batches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    filename: Mapped[str] = mapped_column(String(256))
    file_hash: Mapped[str] = mapped_column(String(64), index=True)  # aynı dosya tespiti
    total_rows: Mapped[int] = mapped_column(Integer, default=0)
    imported_rows: Mapped[int] = mapped_column(Integer, default=0)
    duplicate_rows: Mapped[int] = mapped_column(Integer, default=0)
    rejected_rows: Mapped[int] = mapped_column(Integer, default=0)
    suspect_rows: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


class ValidationIssue(Base):
    __tablename__ = "validation_issues"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    record_pk: Mapped[int] = mapped_column(
        ForeignKey("production_records.id"), index=True
    )
    source_record_id: Mapped[int | None] = mapped_column(Integer, index=True)

    rule_code: Mapped[str] = mapped_column(String(8), index=True)   # R1, W5, F2...
    severity: Mapped[str] = mapped_column(String(8), index=True)    # reject/warn/info/fixable
    category: Mapped[str] = mapped_column(String(48))               # sınıflandırma
    fields: Mapped[str] = mapped_column(String(128))                # virgülle ayrık alanlar
    message: Mapped[str] = mapped_column(Text)
    suggested_action: Mapped[str] = mapped_column(String(16))       # reddet/uyar/düzelt
    observed_value: Mapped[str | None] = mapped_column(String(128))
    suggested_value: Mapped[str | None] = mapped_column(String(128))
    is_systemic: Mapped[bool] = mapped_column(default=False)

    record: Mapped["ProductionRecord"] = relationship(back_populates="issues")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    record_pk: Mapped[int] = mapped_column(
        ForeignKey("production_records.id"), index=True
    )
    source_record_id: Mapped[int | None] = mapped_column(Integer, index=True)
    field: Mapped[str | None] = mapped_column(String(48))
    old_value: Mapped[str | None] = mapped_column(String(128))
    new_value: Mapped[str | None] = mapped_column(String(128))
    action: Mapped[str] = mapped_column(String(16))   # fix / reject / approve
    actor: Mapped[str] = mapped_column(String(64), default="user")
    timestamp: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


class Submission(Base):
    """Bir (üretim_tarihi, vardiya) gönderim birimi — idempotency'nin temeli."""

    __tablename__ = "submissions"
    __table_args__ = (
        UniqueConstraint("production_date", "shift", name="uq_date_shift"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    production_date: Mapped[str] = mapped_column(String(10), index=True)  # YYYY-MM-DD
    shift: Mapped[int] = mapped_column(Integer, index=True)

    payload_json: Mapped[str] = mapped_column(Text)
    record_count: Mapped[int] = mapped_column(Integer, default=0)  # agregeye giren kayıt sayısı

    status: Mapped[str] = mapped_column(String(16), default="pending", index=True)
    # pending / success / failed / skipped
    submission_id: Mapped[int | None] = mapped_column(Integer)  # API'nin döndürdüğü ID
    http_status: Mapped[int | None] = mapped_column(Integer)
    response_json: Mapped[str | None] = mapped_column(Text)
    error_message: Mapped[str | None] = mapped_column(Text)
    attempts: Mapped[int] = mapped_column(Integer, default=0)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime)
