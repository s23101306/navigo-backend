"""Safeguards for provider-focus display, contact provenance and all 27 rules."""
import engine
from fastapi.testclient import TestClient
from navigo_api import app, _localize_facility

client = TestClient(app)


def test_all_27_symptoms_still_produce_department_based_facility_results():
    # Provider-specific enrichments must never replace approved symptom rules.
    assert len(engine.RULES) == 27
    for rule in engine.RULES:
        response = client.get("/api/recommendations", params={
            "symptoms": rule["symptom_id"], "page_size": 1,
        })
        assert response.status_code == 200, rule["symptom_id"]
        payload = response.json()
        assert payload["total"] > 0, rule["symptom_id"]
        assert rule["department_code"] in [
            entry["department_code"] for entry in payload["matched_departments"]
        ]


def test_sun_yuzhen_fever_card_has_real_contact_but_no_invented_care_focus():
    fid = "3502041860"
    assert fid in engine.FACILITY_INDEX
    response = client.get("/api/recommendations", params={
        "symptoms": "fever", "search": fid, "district": "楠梓區",
        "facility_type": "clinic",
    })
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["total"] == 1
    row = payload["items"][0]
    assert row["phone"] == "07-3613709"
    assert row["phone_evidence_url"].startswith("https://www.tafm.org.tw/")
    assert row["provider_clinical_focus"] is None
    assert row["provider_advertised_services"] == []
    assert row["provider_website_url"] is None
    assert set(x["department_code"] for x in row["nhia_registered_specialties"]) == {"01", "04"}
    assert row["recommendation_evidence_level"] == "NHIA_DIRECTORY_DEPARTMENT_MATCH_NOT_PROVIDER_VERIFIED"


def test_chen_jiawei_clinic_specific_advertised_care_is_visible_for_acne():
    fid = "3507310315"
    response = client.get("/api/recommendations", params={
        "symptoms": "acne", "search": fid, "district": "楠梓區",
        "facility_type": "clinic",
    })
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["total"] == 1
    row = payload["items"][0]
    assert row["provider_clinical_focus"]["name_en"] == "Dermatology & Skin Conditions"
    assert "Acne" in [s["name_en"] for s in row["provider_advertised_services"]]
    assert row["provider_matched_symptom_ids"] == ["acne"]
    assert row["provider_services_source_url"] == "https://www.mainpi.com/query?i=822"
    assert row["phone"] == "07-3647696"
    assert row["recommendation_evidence_level"] == "PROVIDER_ADVERTISED_SERVICE_MATCH"
    assert [d["department_code"] for d in row["nhia_registered_specialties"]] == ["11"]


def test_contact_overlay_only_supplements_provider_specific_info():
    assert len(engine.CONTACT_INDEX) == 16
    for fid, record in engine.CONTACT_INDEX.items():
        assert fid in engine.FACILITY_INDEX
        assert len(fid) == 10 and fid.isdigit()
        assert record["source_url"].startswith("https://")
        assert fid not in engine.PUBLIC_RECOMMENDATION_EXCLUSIONS
    for fid in ("3507310511", "3507310673", "3507310771", "3507310235"):
        row = _localize_facility(engine.FACILITY_INDEX[fid], "en", [], [])
        assert row["phone"] is not None
    assert len(engine.FACILITIES) == 2947
    assert len(engine.LINKS) == 3831
    assert len(engine.RULES) == 27
