"""Cross-contract QA for the POST endpoint used by the Streamlit frontend.

Runs against the actual FastAPI app, NHIA Code-00 snapshot, district filters,
and seven-symptom backend policy. No live production deployment involved.
"""
from fastapi.testclient import TestClient

import engine
from navigo_api import app

client = TestClient(app)
CODE00_ID = "3502010365"
COMMON = {
    "fever", "cough", "headache", "dizziness", "abdominal_pain",
    "nasal_congestion", "sore_throat",
}


def query(symptoms, *, district="鹽埕區", facility_type="clinic", lang="en",
          facility_id=CODE00_ID, page=1, page_size=10):
    return client.post("/api/recommendations/query", json={
        "symptom_ids": symptoms,
        "lang": lang,
        "search": facility_id,
        "district": district,
        "facility_type": facility_type,
        "page": page,
        "page_size": page_size,
    })


def test_seven_symptoms_return_frontend_ready_labels_and_map_links():
    assert engine.GENERAL_OUTPATIENT_DISCOVERY_SYMPTOMS == COMMON
    for lang, label in (
        ("en", "General outpatient consultation available"),
        ("zh", "提供一般門診診療服務"),
    ):
        for symptom in sorted(COMMON):
            response = query([symptom], lang=lang)
            assert response.status_code == 200, (symptom, response.text)
            data = response.json()
            assert data["facility_type"] == "clinic"
            assert data["district_filter_enabled"] is True
            assert data["selected_district_zh"] == "鹽埕區"
            assert data["page"] == 1 and data["page_size"] == 10
            assert data["total"] == data["total_pages"] == 1
            assert data["selected_symptom_ids"] == [symptom]
            assert len(data["items"]) == 1
            card = data["items"][0]
            assert card["facility_id"] == CODE00_ID
            assert card["facility_type"] == "clinic"
            assert card["district_zh"] == "鹽埕區"
            assert card["result_group"] == "GENERAL_OUTPATIENT_OPTIONS"
            assert card["recommendation_evidence_level"] == (
                "GENERAL_OUTPATIENT_CANDIDATE_NOT_SPECIFIC_SERVICE_VERIFIED"
            )
            assert card["general_outpatient_display_label"] == label
            assert card["matched_symptom_ids"] == [symptom]
            assert card["general_outpatient_symptom_ids"] == [symptom]
            assert card["provider_matched_symptom_ids"] == []
            assert card["matched_department_codes"] == []
            assert [s["department_code"] for s in card["all_listed_specialties"]] == ["00"]
            assert [s["department_code"] for s in card["nhia_registered_specialties"]] == ["00"]
            assert card["maps_url"].startswith("https://")


def test_mixed_symptoms_only_show_actual_supported_outpatient_concerns():
    response = query(["sore_throat", "skin_rash", "fever"])
    assert response.status_code == 200
    card = response.json()["items"][0]
    assert card["general_outpatient_symptom_ids"] == ["sore_throat", "fever"]
    assert card["matched_symptom_ids"] == ["sore_throat", "fever"]
    assert card["result_group"] == "GENERAL_OUTPATIENT_OPTIONS"
    assert "skin_rash" not in card["matched_symptom_ids"]


def test_exclusions_are_not_discovery_fallbacks():
    for symptom in (
        "skin_rash", "itchy_skin", "acne",
        "toothache", "bleeding_gums", "pregnancy_consultation",
        "menstrual_concerns", "blurry_vision", "ear_pain",
        "low_mood", "movement_rehabilitation",
    ):
        response = query([symptom])
        assert response.status_code == 200, response.text
        assert response.json()["total"] == 0, symptom


def test_frontend_district_type_and_pagination_contract():
    assert query(["fever"], district="楠梓區").json()["total"] == 0
    assert query(["fever"], facility_type="hospital").json()["total"] == 0
    page2 = query(["fever"], page=2).json()
    assert page2["total"] == 1
    assert page2["items"] == []


def test_existing_reviewed_ent_rules_remain_ent():
    assert engine.SYMPTOMS["nasal_congestion"]["department_code"] == "09"
    assert engine.SYMPTOMS["sore_throat"]["department_code"] == "09"
    assert len(engine.RULES) == 27
    assert len(engine.FACILITIES) == 2947
    assert len(engine.LINKS) == 3831
