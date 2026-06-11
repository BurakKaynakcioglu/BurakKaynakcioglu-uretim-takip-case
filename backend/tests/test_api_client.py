"""API client testleri: agregasyon, başarılı gönderim, idempotency, retry, 401 abort.

httpx.MockTransport ile gerçek ağ olmadan; transport synchronize'a enjekte edilir.
"""
import asyncio

import httpx

from app import api_client
from app.api_client import aggregate_units, get_submittable_units, synchronize
from app.models import ProductionRecord, Submission


def _seed(db, *, tarih, vardiya, station, uretilen, oee, status="clean"):
    r = ProductionRecord(
        source_record_id=None, import_batch_id=1,
        row_hash=f"{tarih}{vardiya}{station}{uretilen}",
        tarih=tarih, is_istasyon_adi=station, vardiya=vardiya, oee=oee,
        calisma_sure=100.0, uretilen=uretilen, hatali=0, status=status,
    )
    db.add(r)
    db.commit()
    return r


def _ok_body(submission_id=1):
    return {
        "success": True, "submission_id": submission_id,
        "candidate_name": "Test", "message": f"ID #{submission_id}",
        "submitted_at": "2026-06-09T08:00:00",
    }


class Recorder:
    """MockTransport handler — istekleri sayar, sırayla yanıt döndürür."""

    def __init__(self, responses):
        self.responses = responses  # list[httpx.Response] veya tek Response
        self.calls = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(request)
        if isinstance(self.responses, list):
            idx = min(len(self.calls) - 1, len(self.responses) - 1)
            return self.responses[idx]
        return self.responses

    @property
    def count(self):
        return len(self.calls)


def _run(db, responses, **kw):
    rec = Recorder(responses)
    transport = httpx.MockTransport(rec)
    result = asyncio.run(synchronize(db, transport=transport, **kw))
    return result, rec


# ── Agregasyon ──
def test_aggregate_groups_by_date_shift(db):
    _seed(db, tarih="2025-11-05", vardiya=1, station="IMM-1", uretilen=100, oee=80)
    _seed(db, tarih="2025-11-05", vardiya=1, station="IMM-2", uretilen=300, oee=90)
    _seed(db, tarih="2025-11-05", vardiya=2, station="IMM-1", uretilen=50, oee=70)
    units = aggregate_units(db.query(ProductionRecord).all())
    u1 = next(u for u in units if u.shift == 1)
    assert u1.total_production_units == 400          # 100+300
    assert u1.machine_count == 2                     # IMM-1, IMM-2
    assert u1.oe_value == round((80 * 100 + 90 * 300) / 400, 2)  # üretim-ağırlıklı


def test_idle_rows_excluded_and_oee_clamped(db):
    r = _seed(db, tarih="2025-11-06", vardiya=1, station="IMM-9", uretilen=0, oee=0)
    r.calisma_sure = 0
    db.commit()
    assert aggregate_units(db.query(ProductionRecord).all()) == []  # idle dışlanır

    _seed(db, tarih="2025-11-07", vardiya=1, station="IMM-1", uretilen=10, oee=150)
    u = aggregate_units(db.query(ProductionRecord).all())[0]
    assert u.oe_value == 100.0  # 0-100'e clamp


# ── Gönderim + idempotency + retry ──
def test_submit_success(db, monkeypatch):
    monkeypatch.setattr(api_client.asyncio, "sleep", _no_sleep)
    _seed(db, tarih="2025-11-05", vardiya=1, station="IMM-1", uretilen=100, oee=80)
    result, rec = _run(db, httpx.Response(200, json=_ok_body(42)))
    assert result.success_count == 1 and result.failed_count == 0
    assert rec.count == 1
    sub = db.query(Submission).one()
    assert sub.status == "success" and sub.submission_id == 42


def test_idempotency_skips_already_sent(db, monkeypatch):
    monkeypatch.setattr(api_client.asyncio, "sleep", _no_sleep)
    _seed(db, tarih="2025-11-05", vardiya=1, station="IMM-1", uretilen=100, oee=80)
    _run(db, httpx.Response(200, json=_ok_body(7)))
    second, rec2 = _run(db, httpx.Response(200, json=_ok_body(7)))
    assert second.skipped_count == 1 and second.success_count == 0
    assert rec2.count == 0  # ikinci kez API çağrılmadı (idempotent)


def test_retry_on_429_then_success(db, monkeypatch):
    monkeypatch.setattr(api_client.asyncio, "sleep", _no_sleep)
    monkeypatch.setattr(api_client.settings, "api_base_url", "http://mock-api.com")
    _seed(db, tarih="2025-11-05", vardiya=1, station="IMM-1", uretilen=100, oee=80)
    result, rec = _run(db, [httpx.Response(429), httpx.Response(200, json=_ok_body(5))])
    assert result.success_count == 1
    assert rec.count == 2  # 429 sonrası retry


def test_401_aborts(db, monkeypatch):
    monkeypatch.setattr(api_client.asyncio, "sleep", _no_sleep)
    _seed(db, tarih="2025-11-05", vardiya=1, station="IMM-1", uretilen=100, oee=80)
    result, _ = _run(db, httpx.Response(401))
    assert result.failed_count == 1
    sub = db.query(Submission).one()
    assert sub.status == "failed" and "401" in (sub.error_message or "")


def test_only_clean_records_are_submittable(db):
    _seed(db, tarih="2025-11-05", vardiya=1, station="IMM-1", uretilen=100, oee=80,
          status="rejected")
    _seed(db, tarih="2025-11-05", vardiya=2, station="IMM-1", uretilen=50, oee=80,
          status="suspect")
    assert get_submittable_units(db) == []  # reject/suspect gönderilmez


async def _no_sleep(*_a, **_k):
    return None
