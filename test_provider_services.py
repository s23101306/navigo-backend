"""Targeted checks: evidence-supported care must not invent NHIA specialties."""
from fastapi.testclient import TestClient
import engine
from navigo_api import app

client = TestClient(app)


def query(symptoms, search):
    r = client.post("/api/recommendations/query", json={
        "symptom_ids": symptoms, "search": search, "page_size": 100
    })
    assert r.status_code == 200, r.text
    return r.json()


def test_sixteen_source_linked_providers_and_no_company_clinics():
    assert len(engine.PROVIDER_CARE_INDEX) == 16
    assert "3402040512" not in engine.PROVIDER_CARE_INDEX
    assert len(engine.FACILITIES) == 2947
    assert len(engine.LINKS) == 3831
    for fid, record in engine.PROVIDER_CARE_INDEX.items():
        assert len(fid) == 10 and fid.isdigit()
        assert record["service_evidence_url"].startswith("https://")
        if record["evidence_level"] == "PROVIDER_FIRST_PARTY":
            assert record["provider_website_url"].startswith("https://")
        else:
            assert not record["provider_website_url"]
            assert record["evidence_reference"]


def test_kasumi_advertised_skin_services_match_but_fever_does_not():
    fid = "3507310477"
    for symptom in ("acne", "skin_rash", "itchy_skin"):
        row = query([symptom], fid)["items"][0]
        assert row["facility_id"] == fid
        assert row["recommendation_evidence_level"] == "PROVIDER_ADVERTISED_SERVICE_MATCH"
        assert row["provider_matched_symptom_ids"] == [symptom]
        assert row["provider_website_url"] == "https://www.healthyskinclinic.com.tw/"
        assert "11" in row["matched_department_codes"]
        assert [x["department_code"] for x in row["all_listed_specialties"]] == ["01"]
        assert row["provider_clinical_focus"]["name_en"] == "Skin Conditions & Medical Aesthetics"
    assert query(["fever"], fid)["total"] == 0


def test_partial_multi_symptom_coverage_is_not_hidden():
    row = query(["fever", "acne"], "3507310477")["items"][0]
    assert row["matched_symptom_ids"] == ["acne"]
    assert row["provider_matched_symptom_ids"] == ["acne"]
    assert row["match_count"] == 1


def test_hsing_tang_focus_not_fabricated_nhia_internal_medicine():
    row = engine.FACILITY_INDEX["3507350864"]
    from navigo_api import _localize_facility
    item = _localize_facility(row, "en", [], [])
    assert item["provider_clinical_focus"]["name_en"] == "Internal Medicine & Metabolic Care"
    assert [x["department_code"] for x in item["nhia_registered_specialties"]] == ["04"]
    assert not item["provider_reviewed_symptom_ids"]
    assert item["phone"] == "07-7215080"


def test_unverified_business_information_never_fabricated():
    from navigo_api import _localize_facility
    fid = next(fid for fid in engine.FACILITY_INDEX if fid not in engine.PROVIDER_CARE_INDEX)
    row = _localize_facility(engine.FACILITY_INDEX[fid], "en", [], [])
    assert row["provider_clinical_focus"] is None
    assert row["provider_advertised_services"] == []
    assert row["provider_source_grade"] is None
    assert row["recommendation_evidence_level"] == "NHIA_DIRECTORY_DEPARTMENT_MATCH_NOT_PROVIDER_VERIFIED"


def test_nanzi_district_still_strict_for_new_provider_match():
    response = client.get("/api/recommendations", params={
        "symptoms": "acne", "district": "楠梓區",
        "search": "3507310477", "page_size": 100,
    })
    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["district_zh"] == "楠梓區"
    other = client.get("/api/recommendations", params={
        "symptoms": "acne", "district": "橋頭區", "search": "3507310477",
    })
    assert other.status_code == 200
    assert other.json()["total"] == 0
