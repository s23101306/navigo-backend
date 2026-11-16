from fastapi.testclient import TestClient
from navigo_api import app

client = TestClient(app)


def test_dataset_integrity_and_coordinate_counts():
    response = client.get("/api/health")
    assert response.status_code == 200
    data = response.json()
    assert data["facility_count"] == 2947
    assert data["facility_department_count"] == 3831
    assert data["department_count"] == 38
    assert data["symptom_rule_count"] == 27
    assert data["distance_ranking_enabled"] is True
    assert data["distance_ranking_requires_origin"] is True
    assert data["coordinate_eligible_facility_count"] == 2697
    assert data["coordinate_unavailable_facility_count"] == 250


def test_lists_bilingual():
    en = client.get("/api/symptoms?lang=en").json()["items"]
    zh = client.get("/api/symptoms?lang=zh").json()["items"]
    assert len(en) == len(zh) == 27
    assert en[0]["symptom_id"] == zh[0]["symptom_id"]
    assert en[0]["label"] != zh[0]["label"]


def test_departments_bilingual():
    en = client.get("/api/departments?lang=en").json()["items"]
    zh = client.get("/api/departments?lang=zh").json()["items"]
    assert len(en) == len(zh) == 38
    assert en[0]["department_code"] == zh[0]["department_code"]


def test_multi_symptom_paging_without_origin_preserves_coverage_sort():
    response = client.get(
        "/api/recommendations?lang=en&symptoms=skin_rash,acne&page=1&page_size=10"
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["total"] >= 10
    assert len(data["items"]) == 10
    assert data["ranking_method"] == "symptom_coverage_descending_then_name"
    assert data["distance_ranking_available"] is True
    assert data["distance_ranking_enabled"] is False
    assert data["items"][0]["distance_km"] is None
    assert data["items"][0]["coordinate_type"] == "TGOS_MATCHED_BUILDING_ADDRESS_CANDIDATE"


def test_distance_ranking_with_origin():
    # Test-only origin equals the TGOS building-address candidate for facility ID 0102020011.
    # This is not presented as the user's location or a verified patient entrance.
    response = client.get(
        "/api/recommendations",
        params={
            "lang": "en",
            "symptoms": "acne",
            "origin_latitude": 22.654924,
            "origin_longitude": 120.291698,
            "page": 1,
            "page_size": 100,
        },
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["distance_ranking_enabled"] is True
    assert data["ranking_method"] == "straight_line_distance_ascending_then_symptom_coverage"
    assert data["distance_origin"] == {"latitude": 22.654924, "longitude": 120.291698}
    assert data["distance_ranked_match_count"] > 0
    assert data["distance_unavailable_match_count"] >= 0
    distances = [item["distance_km"] for item in data["items"] if item["distance_km"] is not None]
    assert distances == sorted(distances)
    assert all(item["distance_type"] == "STRAIGHT_LINE_TO_MATCHED_BUILDING_ADDRESS"
               for item in data["items"] if item["distance_km"] is not None)
    assert all(item["physical_entrance_verified"] is False
               for item in data["items"] if item["distance_km"] is not None)


def test_missing_or_invalid_origin_is_rejected():
    assert client.get(
        "/api/recommendations",
        params={"symptoms": "acne", "origin_latitude": 22.6},
    ).status_code == 422
    assert client.get(
        "/api/recommendations",
        params={"symptoms": "acne", "origin_latitude": 91, "origin_longitude": 120.3},
    ).status_code == 422


def test_no_unverified_distance_or_place_claims():
    data = client.get("/api/recommendations?lang=en&symptoms=skin_rash").json()
    assert all(item["distance_km"] is None for item in data["items"])
    assert all("maps_verification_status" in item for item in data["items"])
    assert all(item["physical_entrance_verified"] is False for item in data["items"])


def test_errors():
    assert client.get("/api/recommendations?lang=en&symptoms=made_up").status_code == 422
    assert client.get("/api/recommendations?lang=fr&symptoms=acne").status_code == 422
    assert client.get("/api/recommendations?lang=en&symptoms=acne&page_size=10000").status_code == 422


def test_chinese_and_search():
    response = client.get(
        "/api/recommendations",
        params={"lang": "zh", "symptoms": "skin_rash", "search": "高雄"},
    )
    assert response.status_code == 200
    for facility in response.json()["items"]:
        assert facility["display_name"] == facility["name_zh"]


def test_english_facility_search():
    response = client.get(
        "/api/recommendations",
        params={"lang": "en", "symptoms": "skin_rash", "search": "Kaohsiung Christian Hospital"},
    )
    assert response.status_code == 200
    assert response.json()["total"] >= 1
    assert any("Kaohsiung Christian Hospital" in item["display_name"]
               for item in response.json()["items"])


def test_explicit_nanzi_filter_excludes_all_neighbor_districts():
    data = client.get("/api/recommendations", params={
        "symptoms": "fever",
        "district": "Nanzi District",
        "page": 1, "page_size": 100,
        "origin_latitude": 22.71, "origin_longitude": 120.31,
    }).json()
    assert data["district_filter_enabled"] is True
    assert data["selected_district_zh"] == "楠梓區"
    assert data["total"] > 0
    assert all(item["district_zh"] == "楠梓區" for item in data["items"])
    assert all("楠梓區" in item["official_address_zh"] for item in data["items"])


def test_district_filter_and_location_origin_are_independent():
    # A geographic reference point MUST NOT suppress neighboring districts unless
    # the caller provides an explicit district filter.
    nearby = client.get("/api/recommendations", params={
        "symptoms": "fever", "origin_latitude": 22.71,
        "origin_longitude": 120.31, "page_size": 100,
    }).json()
    restricted = client.get("/api/recommendations", params={
        "symptoms": "fever", "district": "楠梓區",
        "origin_latitude": 22.71, "origin_longitude": 120.31,
        "page_size": 100,
    }).json()
    assert nearby["district_filter_enabled"] is False
    assert restricted["district_filter_enabled"] is True
    assert restricted["total"] < nearby["total"]
    assert all(item["district_zh"] == "楠梓區" for item in restricted["items"])


def test_get_post_identical_with_selected_district():
    params = {"symptoms": "fever", "district": "Nanzih", "page_size": 10}
    get = client.get("/api/recommendations", params=params)
    post = client.post("/api/recommendations/query", json={
        "symptom_ids": ["fever"], "district": "Nanzih", "page_size": 10,
    })
    assert get.status_code == post.status_code == 200
    assert get.json() == post.json()


def test_unknown_district_rejected_instead_of_falling_back_to_citywide():
    assert client.get("/api/recommendations", params={
        "symptoms": "fever", "district": "Fake District",
    }).status_code == 422
    assert client.post("/api/recommendations/query", json={
        "symptom_ids": ["fever"], "district": "Fake District",
    }).status_code == 422
