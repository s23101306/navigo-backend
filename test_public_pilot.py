from fastapi.testclient import TestClient
from navigo_api import app

client = TestClient(app)


def test_post_matches_existing_get_with_location():
    params = {"symptoms": "skin_rash,acne", "lang": "en", "page": 1,
              "page_size": 5, "origin_latitude": 22.654924,
              "origin_longitude": 120.291698}
    before = client.get("/api/recommendations", params=params)
    after = client.post("/api/recommendations/query", json={
        "symptom_ids": ["skin_rash", "acne"],
        "lang": "en", "page": 1, "page_size": 5,
        "origin_latitude": 22.654924, "origin_longitude": 120.291698,
    })
    assert before.status_code == after.status_code == 200
    assert before.json() == after.json()


def test_post_without_location_keeps_all_facilities_in_results():
    r = client.post("/api/recommendations/query", json={"symptom_ids": ["acne"]})
    assert r.status_code == 200
    body = r.json()
    assert body["distance_ranking_enabled"] is False
    assert body["total"] == 79
    assert body["distance_unavailable_match_count"] >= 0
    assert r.headers["cache-control"] == "no-store"


def test_post_chinese():
    r = client.post("/api/recommendations/query", json={
        "symptom_ids": ["skin_rash"], "lang": "zh", "page_size": 3,
    })
    assert r.status_code == 200
    assert all(row["display_name"] == row["name_zh"] for row in r.json()["items"])


def test_post_requires_valid_symptoms():
    assert client.post("/api/recommendations/query", json={"symptom_ids": []}).status_code == 422
    assert client.post("/api/recommendations/query", json={"symptom_ids": ["impossible"]}).status_code == 422
    assert client.post("/api/recommendations/query", json={"symptom_ids": ["acne"], "page_size": 1000}).status_code == 422


def test_post_rejects_partial_origin():
    assert client.post("/api/recommendations/query", json={
        "symptom_ids": ["acne"], "origin_latitude": 22.655,
    }).status_code == 422


def test_cors_preflight_accepts_post_from_local_dev_origin():
    r = client.options("/api/recommendations/query", headers={
        "Origin": "http://localhost:5173",
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type",
    })
    assert r.status_code == 200, r.text
    assert r.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_pinay_derma_now_only_recommended_for_dermatology():
    acne = client.get("/api/recommendations", params={
        "symptoms": "acne", "search": "3507310235", "page_size": 100
    })
    assert acne.status_code == 200
    body = acne.json()
    assert body["total"] == 1
    row = body["items"][0]
    assert row["facility_id"] == "3507310235"
    assert row["name_en_display"] == "Pinay Derma Clinic"
    assert "11" in row["matched_department_codes"]
    assert row["specialty_evidence_level"].startswith("NAVIGO_MANUAL_")

    fever = client.get("/api/recommendations", params={
        "symptoms": "fever", "search": "3507310235"
    })
    assert fever.status_code == 200
    assert fever.json()["total"] == 0


def test_ase_employee_clinic_excluded_from_public_results():
    for symptom in ("fever", "cough", "acne"):
        response = client.get("/api/recommendations", params={
            "symptoms": symptom, "search": "3402040512"
        })
        assert response.status_code == 200
        assert response.json()["total"] == 0
