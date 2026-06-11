"""Validasyon kuralları birim testleri + gerçek dataset üzerinde entegrasyon testi.

Entegrasyon testi, gerçek production_data.csv'deki anomali sayılarını doğrular —
hem regresyon koruması hem de README'deki "tespit edilen hata tipleri" tablosunun kanıtı.
"""
from app.importer import import_csv, normalize_row
from app.models import ProductionRecord, ValidationIssue
from app.validation import validate_record

EMPTY_RAW = {k: "" for k in [
    "tarih", "is_emri_no", "is_merkezi_no", "is_merkezi_adi", "is_istasyon_adi",
    "stok_adi", "vardiya"]}


def _rec(**over):
    """İçsel tutarlı, sorunsuz temel kayıt; over ile alanlar değiştirilir.
    A=90 = calisma/(calisma+plansiz)=90/100; OEE=90*95*100/10000=85.5; durus=planli+plansiz."""
    base = dict(
        tarih="2025-11-05", is_emri_no="3025678325", is_merkezi_no="WC1",
        is_merkezi_adi="INJECTION", is_istasyon_adi="IMM-2700-3", stok_adi="X",
        vardiya=1, availability=90.0, performance=95.0, quality=100.0, oee=85.5,
        calisma_sure=90.0, durus_sure=10.0, planli_durus=0.0, plansiz_durus=10.0,
        uretilen=100, hatali=0,
    )
    base.update(over)
    return base


def _codes(rec):
    issues, _ = validate_record(rec, {})
    return {i.rule_code for i in issues}


# ── Tekil kural testleri ──
def test_clean_record_has_no_issues():
    issues, status = validate_record(_rec(), {})
    assert status == "clean"
    assert issues == []


def test_r1_negative_value():
    assert "R1" in _codes(_rec(calisma_sure=-10))
    assert "R1" in _codes(_rec(uretilen=-10))


def test_r2_scrap_exceeds_output():
    assert "R2" in _codes(_rec(uretilen=0, hatali=3))
    assert "R2" in _codes(_rec(uretilen=79, hatali=94))


def test_r3_quality_out_of_range():
    assert "R3" in _codes(_rec(quality=120))
    assert "R3" in _codes(_rec(quality=-3))


def test_r5_performance_impossible_but_overshoot_ok():
    assert "R5" in _codes(_rec(performance=348500))
    # P 100-150 normal kabul → R5/W1 YOK (false-positive önleme)
    assert _codes(_rec(performance=130)).isdisjoint({"R5", "W1"})
    # P 150-300 → W1 warn
    assert "W1" in _codes(_rec(performance=200))


def test_r6_output_without_runtime():
    assert "R6" in _codes(_rec(uretilen=73, calisma_sure=0))


def test_r7_missing_shift():
    issues, _ = validate_record(_rec(vardiya=None), {"vardiya": ""})
    assert "R7" in {i.rule_code for i in issues}


def test_r8_missing_station():
    assert "R8" in _codes(_rec(is_istasyon_adi=""))


def test_f1_oee_recompute_suggestion():
    issues, _ = validate_record(_rec(availability=90, performance=95, quality=100, oee=50), {})
    f1 = [i for i in issues if i.rule_code == "F1"]
    assert f1 and f1[0].suggested_value == "85.50"


def test_i1_oee_above_100_is_info_not_error():
    # Tutarlı overshoot: A=100,P=110,Q=100 → OEE=110 (F1 tetiklenmez), plansiz=0
    issues, status = validate_record(
        _rec(availability=100, performance=110, quality=100, oee=110,
             calisma_sure=100, durus_sure=0, planli_durus=0, plansiz_durus=0), {})
    i1 = [i for i in issues if i.rule_code == "I1"]
    assert i1 and i1[0].severity == "info"
    assert status == "clean"  # info durumu etkilemez


def test_i5_availability_systemic_flag():
    # A=3.18 ama calisma/(calisma+plansiz)=78/(78+50)=~61 → I5 sistemik
    issues, status = validate_record(
        _rec(availability=3.18, calisma_sure=78.12, plansiz_durus=50.28,
             durus_sure=50.28, planli_durus=0.0, oee=3.02), {})
    i5 = [i for i in issues if i.rule_code == "I5"]
    assert i5 and i5[0].is_systemic
    assert status == "clean"  # sistemik bulgu tek tek reddetmez


def test_normalize_date_variants():
    assert normalize_row({"tarih": "11/5/2025"})["tarih"] == "2025-11-05"
    assert normalize_row({"tarih": "11/16/2025"})["tarih"] == "2025-11-16"


# ── Gerçek dataset entegrasyon testi (anomali sayıları) ──
def test_real_dataset_anomaly_counts(db, csv_bytes):
    summary = import_csv(db, "production_data.csv", csv_bytes)
    assert summary.total_rows == 2117
    assert summary.imported_rows == 2117  # tam-duplicate satır yok

    def count(code):
        return db.query(ValidationIssue).filter_by(rule_code=code).count()

    # Plandaki gerçek sayılarla doğrula (regresyon koruması)
    assert count("R2") == 166      # hatali > uretilen
    assert count("R6") == 11       # uretilen>0, calisma=0
    assert count("R7") == 10       # vardiya boş
    assert count("R8") == 1        # istasyon boş
    assert count("R5") == 27       # P > 300
    assert count("W1") == 31       # P 150-300
    assert count("I3") == 124      # stok adı boş
    assert count("I5") == 626      # A formül sapması (sistemik)

    # Reddedilen kayıtlar API'ye gitmemeli
    rejected = db.query(ProductionRecord).filter_by(status="rejected").count()
    assert rejected > 0
    assert summary.rejected_rows == rejected


def test_duplicate_file_detection(db, csv_bytes):
    import_csv(db, "production_data.csv", csv_bytes)
    again = import_csv(db, "production_data.csv", csv_bytes)
    assert again.is_duplicate_file is True
    assert again.imported_rows == 0
