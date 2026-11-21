"""Cautious public-health Fever navigation; not an advertised provider diagnosis."""
from fastapi.testclient import TestClient
import engine
from navigo_api import app, _localize_facility

client=TestClient(app)


def test_program_listed_clinics_are_provisional_and_identity_specific():
    for fid,district in (("3542110326", "橋頭區"), ("3502032192", "左營區")):
        response=client.get("/api/recommendations",params={
            "symptoms":"fever","district":district,"facility_type":"clinic",
            "search":fid,"page_size":50,
        })
        assert response.status_code==200, response.text
        data=response.json()
        assert data["total"]==1
        row=data["items"][0]
        assert row["recommendation_evidence_level"]=="GENERAL_OUTPATIENT_CANDIDATE_NOT_SPECIFIC_SERVICE_VERIFIED"
        assert row["provider_matched_symptom_ids"]==[]
        assert row["general_outpatient_symptom_ids"]==["fever"]
        assert row["provider_source_grade"]=="GOVERNMENT_PUBLIC_HEALTH_PROGRAM"
        assert row["provider_website_url"] is None
        assert row["provider_clinical_focus"] is None
        assert row["provider_advertised_services"]==[]
        assert "01" not in [x["department_code"] for x in row["nhia_registered_specialties"]]
        assert "not" in row["provider_services_notice"].lower()
        assert row["district_zh"]==district
        other=client.get("/api/recommendations",params={
            "symptoms":"acne","district":district,
            "facility_type":"clinic","search":fid,
        })
        assert other.status_code==200
        assert other.json()["total"]==0


def test_secondary_directory_records_do_not_claim_provider_advertised_services():
    row=_localize_facility(engine.FACILITY_INDEX["3502041888"],"en",[],[])
    assert row["provider_source_grade"]=="SECONDARY_DIRECTORY_ONLY"
    assert row["provider_clinical_focus"] is None
    assert row["provider_advertised_services"]==[]


def test_evidence_source_does_not_change_registered_department_code():
    for fid in ("3542110326","3502032192"):
        f=engine.FACILITY_INDEX[fid]
        entry=_localize_facility(f,"en",[],[])
        assert entry["nhia_registered_specialties"]==[
            {"department_code":"00","name_en":"General/Unspecified","name_zh":"不分科"}
        ] or [x["department_code"] for x in entry["nhia_registered_specialties"]]==["00"]
        assert f["facility_id"]==fid
