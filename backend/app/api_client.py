"""Hedef REST API entegrasyonu.

Tasarım (PDF 5.5):
  * Sadece DOĞRULANMIŞ (clean/fixed) kayıtlar gönderilir.
  * Gönderim (üretim_tarihi, vardiya) bazında AGREGEDİR — her gün 3 vardiya ayrı.
  * Auth: X-Production-Key header (URL+key .env'den; koda gömülmez).
  * Idempotency: local submissions tablosunda UNIQUE(date, shift); başarılı birim
    tekrar gönderilmez. (API tarafı idempotency key dokümante etmediğinden bu
    en sağlam yaklaşımdır.)
  * Retry + exponential backoff: 429 (rate limit) ve 5xx için; 413 gövde aşımı;
    401 auth → tüm gönderimi durdur; 422 → detail logla, retry etme.
  * Async + bounded concurrency (rate limit'i tetiklememek için).
  * Basit circuit breaker: ardışık ağ/5xx hatası eşiği aşılırsa durdur.
"""
from __future__ import annotations

import asyncio
import json
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone

import httpx
from sqlalchemy.orm import Session

from app.config import settings
from app.constants import STATUS_CLEAN, STATUS_FIXED
from app.models import ProductionRecord, Submission
from app.schemas import SubmissionUnit, SubmitPayload, SubmitResult

MAX_CONCURRENCY = 3            # aynı anda gönderim (429'u tetiklememek için)
CIRCUIT_BREAKER_THRESHOLD = 5  # ardışık ağ/5xx hatası → durdur


class AuthError(Exception):
    """401 — geçersiz/eksik API key. Tüm gönderimi durdurur."""


class CircuitOpen(Exception):
    """Çok sayıda ardışık hata — devre kesici açıldı."""


# ─────────────────────────────────────────────────────────────────────────────
# Agregasyon: clean/fixed kayıtlar → (tarih, vardiya) gönderim birimleri
# ─────────────────────────────────────────────────────────────────────────────
@dataclass
class AggregatedUnit:
    production_date: str
    shift: int
    machine_count: int
    total_production_units: int
    oe_value: float
    record_count: int


def aggregate_units(records: list[ProductionRecord]) -> list[AggregatedUnit]:
    """Doğrulanmış kayıtları (tarih, vardiya) bazında agrege eder.

    * machine_count = aktif (çalışmış/üretmiş) distinct istasyon sayısı (boşta hariç)
    * total_production_units = Σ uretilen (reject dahil)
    * oe_value = üretim-ağırlıklı ortalama OEE, [0,100]'e clamp
    """
    groups: dict[tuple[str, int], list[ProductionRecord]] = defaultdict(list)
    for r in records:
        if r.tarih is None or r.vardiya is None:
            continue
        # Aktif makine: çalışmış veya üretmiş olsun (boşta/idle dışla)
        active = (r.calisma_sure or 0) > 0 or (r.uretilen or 0) > 0
        if not active:
            continue
        groups[(r.tarih, r.vardiya)].append(r)

    units: list[AggregatedUnit] = []
    for (d, shift), recs in groups.items():
        total_units = sum(int(r.uretilen or 0) for r in recs)
        if total_units < 1:
            continue  # API min 1; gönderilecek üretim yok
        machines = {r.is_istasyon_adi for r in recs if r.is_istasyon_adi}
        machine_count = max(1, min(1000, len(machines)))
        # üretim-ağırlıklı OEE
        num = sum((r.oee or 0) * int(r.uretilen or 0) for r in recs)
        weight = sum(int(r.uretilen or 0) for r in recs)
        oe = (num / weight) if weight else 0.0
        oe = max(0.0, min(100.0, round(oe, 2)))  # clamp [0,100]
        units.append(AggregatedUnit(d, shift, machine_count,
                                    min(total_units, 1_000_000), oe, len(recs)))
    units.sort(key=lambda u: (u.production_date, u.shift))
    return units


def get_submittable_units(db: Session) -> list[AggregatedUnit]:
    records = (
        db.query(ProductionRecord)
        .filter(ProductionRecord.status.in_([STATUS_CLEAN, STATUS_FIXED]))
        .all()
    )
    return aggregate_units(records)


# ─────────────────────────────────────────────────────────────────────────────
# HTTP gönderim (retry/backoff)
# ─────────────────────────────────────────────────────────────────────────────
async def _post_with_retry(
    client: httpx.AsyncClient, payload: dict, attempts_so_far: int = 0
) -> tuple[int, dict | None, str | None, int]:
    """Tek bir payload'ı retry/backoff ile POST eder.
    Dönüş: (http_status, response_json|None, error_message|None, total_attempts).
    401 → AuthError; ardışık 5xx/ağ → CircuitOpen üst katmanda yönetilir."""
    headers = {
        "Content-Type": "application/json",
        "X-Production-Key": settings.production_api_key,
    }
    body = json.dumps(payload)

    # Gövde 10 KB sınırını aşıyorsa (HTTP 413) hiç göndermeden işaretle
    if len(body.encode()) > settings.api_max_body_kb * 1024:
        return 413, None, "İstek gövdesi 10 KB sınırını aşıyor", attempts_so_far

    last_status, last_err = 0, None
    for attempt in range(settings.api_max_retries):
        total_attempts = attempts_so_far + attempt + 1
        try:
            resp = await client.post(settings.submit_url, headers=headers, content=body)
        except httpx.RequestError as e:
            last_status, last_err = 0, f"Ağ hatası: {type(e).__name__}"
            await asyncio.sleep(settings.api_backoff_base_seconds * (2 ** attempt))
            continue

        last_status = resp.status_code
        if resp.status_code == 200:
            try:
                return 200, resp.json(), None, total_attempts
            except ValueError:
                return 200, {"raw": resp.text}, None, total_attempts

        if resp.status_code == 401:
            raise AuthError("401 — geçersiz/eksik API key (X-Production-Key)")

        if resp.status_code == 422:  # validasyon → retry anlamsız
            detail = _safe_detail(resp)
            return 422, _safe_json(resp), f"422 Validasyon: {detail}", total_attempts

        if resp.status_code == 413:  # gövde çok büyük → retry anlamsız
            return 413, _safe_json(resp), "413 — gövde 10 KB sınırını aştı", total_attempts

        if resp.status_code == 429:  # rate limit → Retry-After/backoff bekle
            if "webhook.site" in settings.api_base_url.lower():
                return 429, _safe_json(resp), "Webhook.site limit aşımı (429)", total_attempts
            wait = _retry_after(resp, default=30.0)
            last_err = f"429 Rate limit; {wait:.0f}sn bekleniyor"
            await asyncio.sleep(wait)
            continue

        if 500 <= resp.status_code < 600:  # sunucu hatası → backoff retry
            last_err = f"{resp.status_code} sunucu hatası"
            await asyncio.sleep(settings.api_backoff_base_seconds * (2 ** attempt))
            continue

        # diğer 4xx → retry etme
        return resp.status_code, _safe_json(resp), f"{resp.status_code}: {resp.text[:200]}", total_attempts

    return last_status, None, last_err or "Maksimum deneme aşıldı", attempts_so_far + settings.api_max_retries


def _retry_after(resp: httpx.Response, default: float) -> float:
    ra = resp.headers.get("Retry-After")
    if ra:
        try:
            return float(ra)
        except ValueError:
            pass
    return default


def _safe_json(resp: httpx.Response):
    try:
        return resp.json()
    except ValueError:
        return {"raw": resp.text[:500]}


def _safe_detail(resp: httpx.Response) -> str:
    data = _safe_json(resp)
    if isinstance(data, dict) and "detail" in data:
        return json.dumps(data["detail"], ensure_ascii=False)[:300]
    return str(data)[:300]


# ─────────────────────────────────────────────────────────────────────────────
# Orkestrasyon: idempotent + concurrent senkronizasyon
# ─────────────────────────────────────────────────────────────────────────────
def _build_payload(unit: AggregatedUnit) -> dict:
    return {
        "machine_count": unit.machine_count,
        "total_production_units": unit.total_production_units,
        "oe_value": unit.oe_value,
        "shift": unit.shift,
        "production_date": unit.production_date,
    }


async def synchronize(
    db: Session, force_resend: bool = False,
    transport: "httpx.BaseTransport | None" = None,
) -> SubmitResult:
    """Tüm submittable birimleri idempotent şekilde gönderir.

    transport: test enjeksiyonu için (httpx.MockTransport). None ise gerçek ağ.

    Eşzamanlı DB erişiminden kaçınmak için 3 FAZLI tasarım:
      Faz 1 (senkron): birimleri çöz, Submission satırlarını hazırla, hangileri
                       gönderilecek/atlanacak/yerel-hata karar ver.
      Faz 2 (async)  : SADECE HTTP çağrıları (DB'ye dokunmaz) — bounded concurrency,
                       retry/backoff, 401 abort, circuit breaker.
      Faz 3 (senkron): sonuçları DB'ye yaz, tek commit.

    force_resend=False: daha önce başarıyla gönderilmiş (date,shift) atlanır (idempotency).
    """
    units = get_submittable_units(db)

    # ── Faz 1: planlama (senkron DB) ──
    plans: list[dict] = []  # {unit, sub, action: skip|send|local_fail, payload, err}
    for unit in units:
        sub = (
            db.query(Submission)
            .filter_by(production_date=unit.production_date, shift=unit.shift)
            .first()
        )
        if sub is None:
            sub = Submission(production_date=unit.production_date, shift=unit.shift,
                             payload_json="", record_count=unit.record_count,
                             attempts=0, status="pending")
            db.add(sub)
        sub.record_count = unit.record_count
        sub.attempts = sub.attempts or 0

        if sub.status == "success" and not force_resend:
            plans.append({"unit": unit, "sub": sub, "action": "skip"})
            continue

        payload = _build_payload(unit)
        try:
            SubmitPayload(**payload)  # client-side: gereksiz 422'den kaçın
        except Exception as e:  # noqa: BLE001
            sub.status = "failed"
            sub.error_message = f"Yerel validasyon hatası: {e}"
            sub.payload_json = json.dumps(payload, ensure_ascii=False)
            sub.attempts += 1
            plans.append({"unit": unit, "sub": sub, "action": "local_fail",
                          "err": sub.error_message})
            continue

        plans.append({"unit": unit, "sub": sub, "action": "send", "payload": payload,
                      "base_attempts": sub.attempts or 0})
    db.commit()  # pending/local_fail durumlarını kalıcılaştır

    # ── Faz 2: async HTTP (DB'ye DOKUNMAZ) ──
    sem = asyncio.Semaphore(MAX_CONCURRENCY)
    state = {"consecutive": 0, "aborted": False, "abort_reason": ""}
    outcomes: dict[int, dict] = {}  # id(plan) -> {http_status, resp, err, attempts}

    client_kwargs = {"timeout": settings.api_timeout_seconds}
    if transport is not None:
        client_kwargs["transport"] = transport
    else:
        client_kwargs["verify"] = settings.api_verify_ssl
    async with httpx.AsyncClient(**client_kwargs) as client:
        async def call(plan: dict):
            if plan["action"] != "send":
                return
            async with sem:
                if state["aborted"]:
                    outcomes[id(plan)] = {"skipped": True, "err": state["abort_reason"]}
                    return
                try:
                    http_status, resp, err, attempts = await _post_with_retry(
                        client, plan["payload"], attempts_so_far=plan["base_attempts"]
                    )
                except AuthError as e:
                    state["aborted"] = True
                    state["abort_reason"] = str(e)
                    outcomes[id(plan)] = {"http_status": 401, "err": str(e),
                                          "attempts": plan["base_attempts"] + 1}
                    return
            outcomes[id(plan)] = {"http_status": http_status, "resp": resp,
                                  "err": err, "attempts": attempts}
            # circuit breaker (asyncio tek-thread → güvenli)
            if http_status == 0 or 500 <= (http_status or 0) < 600 or http_status == 429:
                state["consecutive"] += 1
                if state["consecutive"] >= CIRCUIT_BREAKER_THRESHOLD:
                    state["aborted"] = True
                    state["abort_reason"] = (
                        f"Devre kesici açıldı: {state['consecutive']} ardışık "
                        f"ağ/sunucu/limit hatası; gönderim durduruldu."
                    )
            elif http_status == 200:
                state["consecutive"] = 0

        await asyncio.gather(*(call(p) for p in plans))

    # ── Faz 3: sonuçları yaz (senkron) ──
    details: list[SubmissionUnit] = []
    success = failed = skipped = 0
    for plan in plans:
        unit, sub = plan["unit"], plan["sub"]
        if plan["action"] == "skip":
            skipped += 1
            details.append(_unit_out(unit, sub, "skipped"))
            continue
        if plan["action"] == "local_fail":
            failed += 1
            details.append(_unit_out(unit, sub, "failed", plan["err"]))
            continue

        oc = outcomes.get(id(plan), {})
        if oc.get("skipped"):
            sub.status = "skipped"
            sub.error_message = oc.get("err")
            skipped += 1
            details.append(_unit_out(unit, sub, "skipped", sub.error_message))
            continue

        sub.payload_json = json.dumps(plan["payload"], ensure_ascii=False)
        sub.attempts = oc.get("attempts", sub.attempts)
        sub.http_status = oc.get("http_status")
        resp = oc.get("resp")
        sub.response_json = json.dumps(resp, ensure_ascii=False) if resp else None

        if oc.get("http_status") == 200 and resp and resp.get("success"):
            sub.status = "success"
            sub.submission_id = resp.get("submission_id")
            sub.error_message = None
            sub.submitted_at = datetime.now(timezone.utc)
            success += 1
            details.append(_unit_out(unit, sub, "success"))
        else:
            sub.status = "failed"
            sub.error_message = oc.get("err") or "Bilinmeyen hata"
            failed += 1
            details.append(_unit_out(unit, sub, "failed", sub.error_message))
    db.commit()

    return SubmitResult(
        total_units=len(units), success_count=success,
        failed_count=failed, skipped_count=skipped, details=details,
    )


def _unit_out(unit: AggregatedUnit, sub: Submission, status: str,
              err: str | None = None) -> SubmissionUnit:
    return SubmissionUnit(
        production_date=unit.production_date, shift=unit.shift,
        machine_count=unit.machine_count,
        total_production_units=unit.total_production_units, oe_value=unit.oe_value,
        record_count=unit.record_count, status=status,
        submission_id=sub.submission_id, http_status=sub.http_status,
        error_message=err or sub.error_message, attempts=sub.attempts,
    )
