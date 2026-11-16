"""2026-11 current official NHIA clinic snapshot: 326 code00 clinics by exact IDs."""
from datetime import date

import engine
from navigo_api import _localize_facility


def test_current_government_snapshot_is_validated_without_erasing_source():
    assert len(engine.NHIA_CURRENT_CLINIC_INDEX) == 326
    assert len(engine.FACILITIES) == 2947
    assert len(engine.LINKS) == 3831
    assert len(engine.RULES) == 27
    for fid, record in engine.NHIA_CURRENT_CLINIC_INDEX.items():
        assert len(fid) == 10 and fid.isdigit()
        assert record["nhia_name_zh"].strip() == engine.FACILITY_INDEX[fid]["name_zh"].strip()
        assert record["identity_match"] == "NAME_MATCH"
        assert record["nhia_phone"].startswith("(07)")
        assert record["current_feed_presence"] == "PRESENT"
        assert record["nhia_contract_end_or_closure"].isdigit()
        assert int(record["nhia_contract_end_or_closure"]) > 20261116


def test_providers_without_advertised_proof_only_get_current_nhia_contact():
    for fid in ("3507310217", "3507310539", "3507310600", "3502030527"):
        row = _localize_facility(engine.FACILITY_INDEX[fid], "en", [], [])
        assert row["nhia_current_clinic_record_present"] is True
        assert row["phone"]
        assert row["phone_evidence_url"].startswith("https://info.nhi.gov.tw/")
        assert row["nhia_current_services_zh"]
        assert row["provider_clinical_focus"] is None
        assert row["provider_website_url"] is None
        assert row["operating_status_review"] is None


def test_registered_dialysis_is_not_claimed_as_advertised_fever_care():
    fid = "3502042250"  # 楠華
    item = _localize_facility(engine.FACILITY_INDEX[fid], "en", [], [])
    assert "血液透析" in item["nhia_current_services_zh"]
    assert "腹膜透析業務" in item["nhia_current_services_zh"]
    assert item["provider_clinical_focus"] is None
    assert item["provider_matched_symptom_ids"] == []


def test_company_affiliated_code00_clinic_is_not_public_student_result():
    fid = "2702040071"  # CPC refinery company-linked clinic
    assert fid in engine.PUBLIC_RECOMMENDATION_EXCLUSIONS
    assert fid in engine.FACILITY_INDEX
    assert fid in engine.NHIA_CURRENT_CLINIC_INDEX
    assert all(fid not in ids for ids in engine.DEPT_FACILITIES.values())
