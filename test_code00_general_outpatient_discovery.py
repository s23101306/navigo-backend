"""Regression checks for optional Code-00 general outpatient discovery.

This exposes NHIA-listed general consultation as *additional directory options*,
not a new physician-reviewed symptom rule or an NHIA Family Medicine code.
"""
from fastapi.testclient import TestClient

import engine
from navigo_api import app

client = TestClient(app)
YONGMING = "3502010365"  # Code-00 clinic with NHIA outpatient service.


def result_for(symptom, facility_id=YONGMING, district="鹽埕區", lang="en"):
    response = client.get("/api/recommendations", params={
        "symptoms": symptom,
        "search": facility_id,
        "district": district,
        "facility_type": "clinic",
        "lang": lang,
    })
    assert response.status_code == 200, response.text
    return response.json()


def test_seven_common_symptoms_keep_original_department_rules_unchanged():
    assert engine.GENERAL_OUTPATIENT_DISCOVERY_SYMPTOMS == {
        "fever", "cough", "headache", "dizziness", "abdominal_pain",
        "nasal_congestion", "sore_throat"
    }
    assert len(engine.RULES) == 27
    assert len(engine.FACILITIES) == 2947
    assert len(engine.LINKS) == 3831
    assert engine.SYMPTOMS["sore_throat"]["department_code"] == "09"
    assert engine.SYMPTOMS["nasal_congestion"]["department_code"] == "09"


def test_nhia_confirmed_code00_general_consultation_discovery_and_short_label():
    assert YONGMING in engine.GENERAL_OUTPATIENT_DISCOVERY_FACILITIES
    for symptom in sorted(engine.GENERAL_OUTPATIENT_DISCOVERY_SYMPTOMS):
        data = result_for(symptom)
        assert data["total"] == 1, (symptom, data["total"])
        item = data["items"][0]
        assert item["facility_id"] == YONGMING
        assert item["recommendation_evidence_level"] == (
            "GENERAL_OUTPATIENT_CANDIDATE_NOT_SPECIFIC_SERVICE_VERIFIED"
        )
        assert item["general_outpatient_display_label"] == (
            "General outpatient consultation available"
        )
        assert item["result_group"] == "GENERAL_OUTPATIENT_OPTIONS"
        assert item["provider_matched_symptom_ids"] == []
        assert item["general_outpatient_symptom_ids"] == [symptom]
        assert [d["department_code"] for d in item["nhia_registered_specialties"]] == ["00"]
        assert item["maps_url"].startswith("https://")
        assert item["general_outpatient_source_url"].startswith("https://info.nhi.gov.tw/")
    zh = result_for("fever", lang="zh")["items"][0]
    assert zh["general_outpatient_display_label"] == "提供一般門診診療服務"


def test_not_a_catchall_for_specialty_or_pregnancy_dental_skin():
    for symptom in ("skin_rash", "itchy_skin", "acne", "toothache",
                    "bleeding_gums", "pregnancy_consultation",
                    "menstrual_concerns", "blurry_vision", "ear_pain",
                    "low_mood", "movement_rehabilitation"):
        assert result_for(symptom)["total"] == 0, symptom
    combined = result_for("fever,skin_rash")["items"][0]
    assert combined["matched_symptom_ids"] == ["fever"]
    assert combined["general_outpatient_symptom_ids"] == ["fever"]
    ent_combined = result_for("sore_throat,skin_rash")["items"][0]
    assert ent_combined["matched_symptom_ids"] == ["sore_throat"]
    assert ent_combined["general_outpatient_symptom_ids"] == ["sore_throat"]


def test_no_district_leak_and_no_restricted_or_specialized_only_fallback():
    assert result_for("fever", district="楠梓區")["total"] == 0
    for fid, district in (
        ("2702040071", "楠梓區"),   # company-only clinic
        ("3502040747", "楠梓區"),   # GI advertised-only record
    ):
        assert result_for("fever", facility_id=fid, district=district)["total"] == 0
