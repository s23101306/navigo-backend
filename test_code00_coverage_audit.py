"""Every original code-00 link must appear in the evidence inventory."""
import engine
from audit_code00_coverage import build, FIELDS


def test_code00_inventory_covers_every_nhia_code00_facility():
    rows, summary = build()
    original = {x["facility_id"] for x in engine.LINKS if x["department_code"] == "00"}
    assert len(original) == 353
    assert len(rows) == 353
    assert summary["total_code00"] == len(original)
    assert summary["unique_ids"] == len(original)
    assert summary["only_code00"] == 298
    assert set(x["facility_id"] for x in rows) == original
    for row in rows:
        assert set(row) == set(FIELDS)
        assert len(row["facility_id"]) == 10
        assert row["district_zh"].endswith("區")
        assert row["official_address_zh"].startswith("高雄市")


def test_code00_no_unverified_provider_claim_or_auto_family_medicine_conversion():
    rows, _ = build()
    for row in rows:
        if not row["provider_source_url"]:
            assert not row["advertised_focus_en"]
            assert not row["directly_reviewed_symptom_ids"]
            assert not row["provisional_general_outpatient_ids"]
        original = {x["department_code"] for x in engine.LINKS if x["facility_id"] == row["facility_id"]}
        assert row["nhia_department_codes"].split(";") == sorted(original)
    assert {x["facility_id"] for x in rows if x["provider_evidence_level"] == "PROVIDER_FIRST_PARTY"}.issubset(engine.PROVIDER_CARE_INDEX)


def test_code00_worklist_preserves_active_public_access_filter():
    rows, _ = build()
    for row in rows:
        if row["facility_id"] in engine.PUBLIC_RECOMMENDATION_EXCLUSIONS:
            assert row["public_recommendation_status"] == "EXCLUDED_EMPLOYEE_OR_INSTITUTIONAL"
