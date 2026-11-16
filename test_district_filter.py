from district_filter import DISTRICT_EN, normalize_district, registered_district
import pytest


def test_all_38_kaohsiung_districts():
    assert len(DISTRICT_EN) == 38
    for zh, en in DISTRICT_EN.items():
        assert normalize_district(zh) == zh
        assert normalize_district(en) == zh
        assert normalize_district(en + " District") == zh


@pytest.mark.parametrize("alias, expected", [
    ("Nanzi", "楠梓區"), ("Nanzih District", "楠梓區"),
    ("Zuoying", "左營區"), ("Qiaotou", "橋頭區"),
    ("Ciaotou", "橋頭區"), ("橋頭區", "橋頭區"),
])
def test_selected_district_aliases(alias, expected):
    assert normalize_district(alias) == expected


def test_district_is_from_official_address_not_nearest_coordinates():
    f = {
        "official_address_zh": "高雄市橋頭區橋頭里新興路95號",
        "latitude": "22.72", "longitude": "120.29",
    }
    assert registered_district(f) == "橋頭區"
    assert registered_district({"official_address_zh": "高雄市楠梓區援中路122號"}) == "楠梓區"
    assert registered_district({"official_address_zh": "高雄市左營區大中一路"}) == "左營區"
    assert registered_district({"official_address_zh": "unknown"}) is None


def test_unknown_selection_never_silently_broadens_search():
    with pytest.raises(ValueError):
        normalize_district("Fake District")
    assert normalize_district(None) is None
