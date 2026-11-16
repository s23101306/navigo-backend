"""Source-documented operating conflicts must display warnings, not claim closure."""
import engine
from navigo_api import _localize_facility


def test_eight_known_operating_conflicts_are_not_invented_closures():
    assert set(engine.OPERATING_REVIEW_INDEX) == {
        "3507310217", "3507310539", "3507310600",
        "3507321550", "3507301558", "3502030527",
        "3507010338", "3507010936",
    }
    for fid in engine.OPERATING_REVIEW_INDEX:
        f = engine.FACILITY_INDEX[fid]
        en = _localize_facility(f, "en", [], [])
        zh = _localize_facility(f, "zh", [], [])
        assert en["operating_status_review"] in {
            "CONTRACT_STATUS_CONFLICT", "IDENTITY_AND_CONTRACT_CONFLICT",
            "BRAND_AFFILIATION_CONFLICT"
        }
        assert len(en["operating_status_evidence_urls"]) == 2
        assert en["operating_status_notice"]
        assert zh["operating_status_notice"]
        assert en["operating_status_notice"] != zh["operating_status_notice"]
        assert "closed" not in en["operating_status_notice"].lower()
        assert en["facility_id"] == fid


def test_sourced_kaohsiung_numbers_without_fake_provider_specialties():
    for fid in ("3502040489", "3502040667", "3502040809",
                "3502042250", "3507310155", "3507310495",
                "3507310539", "3507310557", "3507310600",
                "3507310691"):
        f = engine.FACILITY_INDEX[fid]
        row = _localize_facility(f, "en", [], [])
        assert row["phone"] == engine.CONTACT_INDEX[fid]["verified_phone"]
        assert row["phone_evidence_url"].startswith("https://")
        assert row["provider_clinical_focus"] is None
        assert row["provider_website_url"] is None
        assert "00" in [x["department_code"] for x in row["nhia_registered_specialties"]]
