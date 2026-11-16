"""Code-00 advertised-care routing: explicit evidence, not NHIA reclassification."""
from fastapi.testclient import TestClient
import engine
from navigo_api import app

client = TestClient(app)


def match(sid, facility_id, district="楠梓區"):
    result = client.get("/api/recommendations", params={
        "symptoms": sid,
        "search": facility_id,
        "district": district,
        "facility_type": "clinic",
        "page_size": 100,
    })
    assert result.status_code == 200, result.text
    return result.json()


def single(sid, fid):
    r = match(sid, fid)
    assert r["total"] == 1, (sid, fid, r["total"])
    row = r["items"][0]
    assert row["facility_id"] == fid
    assert row["district_zh"] == "楠梓區"
    return row


def test_fever_can_discover_code00_general_outpatient_without_claiming_family_medicine():
    for fid in ("3502040685", "3502041888", "3507310780", "3507310324"):
        row = single("fever", fid)
        assert row["recommendation_evidence_level"] == (
            "GENERAL_OUTPATIENT_CANDIDATE_NOT_SPECIFIC_SERVICE_VERIFIED"
        )
        assert row["general_outpatient_symptom_ids"] == ["fever"]
        assert row["provider_matched_symptom_ids"] == []
        assert "01" not in [x["department_code"] for x in row["nhia_registered_specialties"]]
        assert "NOT been confirmed" in row["service_match_notice"]
        assert "00" in [x["department_code"] for x in row["all_listed_specialties"]]


def test_kang_dong_yuan_provider_photo_used_for_skin_conditions():
    row = single("skin_rash", "3502040685")
    assert row["recommendation_evidence_level"] == "PROVIDER_ADVERTISED_SERVICE_MATCH"
    assert row["provider_matched_symptom_ids"] == ["skin_rash"]
    assert row["provider_source_grade"] == "PROVIDER_STOREFRONT_PHOTO"
    assert row["provider_clinical_focus"]["name_en"].startswith("General Medical Care")
    assert row["provider_clinical_focus"]["evidence_type"] == "USER_SUPPLIED_PROVIDER_STOREFRONT_SIGNAGE"
    assert row["provider_website_url"] is None
    assert row["provider_evidence_reference"].startswith("USER_SUBMITTED_SIGNAGE_PHOTO_")


def test_ninebig_gastroenterology_matches_abdominal_pain_not_undocumented_symptoms():
    row = single("abdominal_pain", "3502040747")
    assert row["provider_source_grade"] == "PROVIDER_FIRST_PARTY"
    assert row["provider_clinical_focus"]["name_en"] == "Gastroenterology & Hepatobiliary Care"
    assert row["provider_matched_symptom_ids"] == ["abdominal_pain"]
    assert match("fever", "3502040747")["total"] == 0
    assert match("acne", "3502040747")["total"] == 0


def test_lanchang_real_cold_and_ent_services_map_to_relevant_symptoms():
    fid = "3507310780"
    for sid in ("cough", "sore_throat", "ear_pain", "nasal_congestion"):
        row = single(sid, fid)
        assert row["recommendation_evidence_level"] == "PROVIDER_ADVERTISED_SERVICE_MATCH"
        assert sid in row["provider_matched_symptom_ids"]
        assert row["provider_website_url"] == "https://lanchang-clinic.com/"
    assert match("toothache", fid)["total"] == 0


def test_hongda_general_fever_and_advertised_gi_or_skin_are_separate():
    fid = "3507310324"
    fever = single("fever", fid)
    assert fever["general_outpatient_symptom_ids"] == ["fever"]
    for sid in ("abdominal_pain", "skin_rash"):
        row = single(sid, fid)
        assert row["recommendation_evidence_level"] == "PROVIDER_ADVERTISED_SERVICE_MATCH"


def test_xianglin_secondary_directory_not_conflated_with_good_shepherd():
    row = single("fever", "3502041888")
    assert row["provider_website_url"] is None
    assert row["provider_clinical_focus"] is None
    assert row["provider_source_grade"] == "SECONDARY_DIRECTORY_ONLY"
    assert "Maps" in row["provider_services_notice"]


def test_do_not_silently_infer_routing_for_00_clinics():
    for fid in ("3502040685", "3502041888", "3502040747", "3507310780"):
        assert match("toothache", fid)["total"] == 0
    shinmay = single("fever", "3507310217")
    assert shinmay["recommendation_evidence_level"] == (
        "GENERAL_OUTPATIENT_CANDIDATE_NOT_SPECIFIC_SERVICE_VERIFIED"
    )
    assert shinmay["provider_source_grade"] == "GOVERNMENT_PROGRAM_PLUS_USER_REPORT"
    assert shinmay["provider_clinical_focus"] is None
    assert shinmay["provider_matched_symptom_ids"] == []
    assert shinmay["general_outpatient_symptom_ids"] == ["fever"]
    assert "00" in [x["department_code"] for x in shinmay["nhia_registered_specialties"]]
    assert match("acne", "3507310217")["total"] == 0


def test_strict_district_and_employee_office_still_hold():
    for fid in ("3502040685", "3502040747", "3507310780", "3507310324", "3502041888"):
        assert match("fever", fid, district="橋頭區")["total"] == 0
    for sid in ("fever", "skin_rash", "abdominal_pain"):
        assert match(sid, "3402040512")["total"] == 0


def test_symptom_rule_and_source_relationships_untouched():
    assert len(engine.FACILITIES) == 2947
    assert len(engine.LINKS) == 3831
    assert len(engine.RULES) == 27
    assert engine.FACILITY_DEPT_CODES["3502040685"] == {"00"}
    assert engine.FACILITY_DEPT_CODES["3502041888"] == {"00"}
