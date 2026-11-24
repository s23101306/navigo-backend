"""Navigo research-pilot API: CSV-backed, read-only, no clinical triage.

See DEPLOY_README.md for local testing and cloud deployment steps.
The proposed symptom mappings are not clinically validated.
"""
import os
from typing import Optional, Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

import engine
from district_filter import normalize_district, registered_district
import supplemental_clinics

# Source-checked NHIA contract-end dates from 2026-11-23.
# These are NOT proof of closure; original directory records remain available
# with a patient-facing verification notice until identity/status is reconciled.
CURRENT_NHIA_END_DATE_ROWS = engine.read_csv(
    "nhia_current_ended_contracts_in_baseline_20261123.csv"
)
CURRENT_NHIA_END_DATES = {
    row["facility_id"]: row["end_date"] for row in CURRENT_NHIA_END_DATE_ROWS
}
if (len(CURRENT_NHIA_END_DATES) != 8
        or not set(CURRENT_NHIA_END_DATES).issubset(engine.FACILITY_INDEX)):
    raise ValueError("Current NHIA contract audit incomplete or mismatched")


app = FastAPI(
    title="Navigo Recommendation API",
    version="0.3.0-pilot",
    # Disable public API explorer if NAVIGO_DISABLE_DOCS=1.
    docs_url=None if os.getenv("NAVIGO_DISABLE_DOCS") == "1" else "/docs",
    redoc_url=None,
    openapi_url=None if os.getenv("NAVIGO_DISABLE_DOCS") == "1" else "/openapi.json",
)


@app.middleware("http")
async def prevent_sensitive_response_caching(request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response

# Add exact development frontend origins with NAVIGO_CORS_ORIGINS if needed.
origins = [
    "http://localhost:8501", "http://127.0.0.1:8501",
    "http://localhost:5173", "http://127.0.0.1:5173",
    "http://localhost:3000", "http://127.0.0.1:3000",
]
origins += [o.strip() for o in os.getenv("NAVIGO_CORS_ORIGINS", "").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
    allow_credentials=False,
)

DATA_NOTICE = (
    "Research navigation prototype. The 27 symptom-to-department mappings were "
    "independently assessed by one physician as reasonable possible navigation options; "
    "that is not clinical accuracy validation, diagnosis, or triage. Results are not "
    "medical-quality rankings. The department-linked directory contains 2,947 "
    "Kaohsiung facilities from an NHIA snapshot, not every currently operating provider. "
    "Facilities lacking a supported department association are not automatically routed. "
    "TGOS coordinates are address-level building candidates, "
    "not independently verified clinic entrances or Google Maps place pins. Distance "
    "is straight-line distance, not road, walking, or driving distance. Facilities "
    "without QA-approved coordinates remain listed but cannot be distance-ranked. "
    "For multiple selected symptoms, a facility may match only some of them; "
    "see matched_symptom_ids for each result."
)


def _lang(lang: str) -> str:
    if lang not in ("en", "zh"):
        raise HTTPException(status_code=422, detail="lang must be en or zh")
    return lang


def _localize_facility(
    facility: dict,
    lang: str,
    matched_symptoms: list[str],
    matched_depts: list[str],
    distance_km: Optional[float] = None,
    provider_matched_symptoms: Optional[list[str]] = None,
    general_outpatient_symptoms: Optional[list[str]] = None,
) -> dict:
    name_en = facility.get("name_en", "").strip()
    name_zh = facility.get("name_zh", "").strip()
    listing = engine.FACILITY_LISTING_INDEX.get(facility["facility_id"], {})
    maps_listing_name_zh = listing.get("maps_display_name_zh", "").strip()
    provisional_display_name_en = listing.get("provisional_display_name_en", "").strip()
    # Business name is NOT an official English registration or specialty proof.
    if facility["facility_id"] == engine.PINAY_DERMA_FACILITY_ID:
        provisional_display_name_en = "Pinay Derma Clinic"
    maps_listing_url = listing.get("maps_listing_url", "").strip()
    coords = engine.get_facility_coordinates(facility)
    latitude, longitude = coords if coords is not None else (None, None)
    # These are specialties in the supplied Navigo directory, not a confirmation
    # of current doctors, opening hours, appointments, or clinic accreditation.
    listed_codes = sorted(engine.FACILITY_DEPT_CODES.get(facility["facility_id"], set()))
    matched_codes = [code for code in matched_depts if code in listed_codes]
    # Explicit official NHIA source category for the one manually overridden
    # Navigo facility. Never present the discovery code 11 as NHIA registration.
    nhia_codes = (["01"] if facility["facility_id"] == engine.PINAY_DERMA_FACILITY_ID
                  else listed_codes)

    def specialty_detail(code):
        department = engine.DEPT_INDEX.get(code, {})
        return {
            "department_code": code,
            "name_en": department.get("department_name_en", ""),
            "name_zh": department.get("department_name_zh", ""),
        }

    # Provider website research is a separate, source-linked overlay.
    # These fields never change the 27 symptom rules or NHIA registration.
    provider = engine.PROVIDER_CARE_INDEX.get(facility["facility_id"], {})
    current_nhia = engine.NHIA_CURRENT_CLINIC_INDEX.get(facility["facility_id"], {})
    current_phone = current_nhia.get("nhia_phone", "").strip()
    if current_phone.startswith("(07)"):
        current_phone = "07-" + current_phone[4:]
    current_services_zh = [
        x.strip() for x in current_nhia.get("nhia_service_items", "").split(",")
        if x.strip()
    ]
    # An official public-health *program roster* or a secondary directory does
    # not establish the provider's advertised medical services. Keep these
    # separate from first-party/signage care on user-facing cards.
    provider_service_claim_eligible = provider.get("evidence_level") in {
        "PROVIDER_FIRST_PARTY", "PROVIDER_STOREFRONT_PHOTO",
    }
    advertised_en = [
        x.strip() for x in provider.get("services_en", "").split(";") if x.strip()
    ] if provider_service_claim_eligible else []
    advertised_zh = [
        x.strip() for x in provider.get("services_zh", "").split(";") if x.strip()
    ] if provider_service_claim_eligible else []
    provider_advertised_services = [
        {"name_en": en, "name_zh": zh}
        for en, zh in zip(advertised_en, advertised_zh)
    ]
    provider_source_level = provider.get("evidence_level", "")
    provider_focus = (
        {
            "name_en": provider["care_focus_en"],
            "name_zh": provider["care_focus_zh"],
            "evidence_type": (
                "PROVIDER_WEBSITE_ADVERTISED_NOT_NHIA_REGISTERED"
                if provider_source_level == "PROVIDER_FIRST_PARTY"
                else "USER_SUPPLIED_PROVIDER_STOREFRONT_SIGNAGE"
            ),
        }
        if provider.get("care_focus_en") and provider.get("care_focus_zh")
        and provider_source_level != "SECONDARY_DIRECTORY_WITH_USER_REPORT"
        else None
    )
    verified_symptom_ids = provider_matched_symptoms or []
    outpatient_symptom_ids = general_outpatient_symptoms or []
    provider_department_codes = {
        engine.SYMPTOMS[sid]["department_code"]
        for sid in verified_symptom_ids if sid in engine.SYMPTOMS
    }
    matched_codes = [
        code for code in matched_depts
        if code in listed_codes or code in provider_department_codes
    ]

    return {
        "facility_id": facility["facility_id"],
        "nhia_current_contract_end_reported": (
            facility["facility_id"] in CURRENT_NHIA_END_DATES
        ),
        "nhia_current_contract_end_date": (
            CURRENT_NHIA_END_DATES.get(facility["facility_id"])
        ),
        "nhia_current_contract_status_source": (
            "https://info.nhi.gov.tw/api/iode0000s01/Dataset?rId=A21030000I-D2100G-001"
            if facility["facility_id"] in CURRENT_NHIA_END_DATES else None
        ),
        "facility_type": engine.facility_type(facility),
        "district_zh": registered_district(facility),
        # The 'other' grouping includes some employee-only medical rooms,
        # pathology centers and other institutions whose direct patient
        # access is not established by this directory.
        "public_patient_access_needs_review": (
            engine.facility_type(facility) == "other"
            or any(term in name_zh for term in ("員工醫務室", "附設醫務室", "病理中心"))
        ),
        "tgos_id": facility.get("tgos_id", ""),
        "display_name": name_zh if lang == "zh" else (provisional_display_name_en or name_en or name_zh),
        # Preserve original official Chinese name and the existing English field.
        "name_zh": name_zh,
        "official_registered_name_zh": name_zh,
        "name_en": name_en or None,
        "name_en_display": provisional_display_name_en or name_en or None,
        "name_en_display_status": (
            "BUSINESS_NAME_NOT_OFFICIAL_ENGLISH"
            if facility["facility_id"] == engine.PINAY_DERMA_FACILITY_ID
            else "PROVISIONAL_ENGLISH_TRANSLATION" if provisional_display_name_en
            else facility.get("english_name_status", "")
        ),
        "google_maps_listing_name_zh": maps_listing_name_zh or None,
        "google_maps_listing_name_status": listing.get("listing_verification_status") or "NOT_VERIFIED",
        "google_maps_listing_evidence_url": listing.get("listing_evidence_url") or None,
        "google_maps_listing_review_date": listing.get("review_date") or None,
        "google_maps_place_id": listing.get("place_id") or None,
        "english_name_status": facility.get("english_name_status", ""),
        "english_name_source": facility.get("english_name_source", "") or None,
        "official_address_zh": facility.get("official_address_zh", ""),
        "matched_symptom_ids": matched_symptoms,
        "matched_department_codes": matched_depts,
        "matched_specialties": [specialty_detail(code) for code in matched_codes],
        "other_listed_specialties": [specialty_detail(code) for code in listed_codes if code not in matched_codes],
        "all_listed_specialties": [specialty_detail(code) for code in listed_codes],
        "nhia_registered_specialties": [specialty_detail(code) for code in nhia_codes],
        "provider_advertised_services": provider_advertised_services,
        "provider_clinical_focus": provider_focus,
        "provider_website_url": provider.get("provider_website_url") or None,
        "website_url": provider.get("provider_website_url") or None,
        "phone": (
            provider.get("verified_phone") or current_phone
            or engine.CONTACT_INDEX.get(facility["facility_id"], {}).get("verified_phone")
            or None
        ),
        "phone_evidence_url": (
            provider.get("service_evidence_url") if provider.get("verified_phone") else
            current_nhia.get("audit_source") if current_phone else
            engine.CONTACT_INDEX.get(facility["facility_id"], {}).get("source_url") or None
        ),
        # Current NHI clinic services are *registered/program items*, not
        # provider-advertised care or evidence of same-day clinical suitability.
        "nhia_current_clinic_record_present": bool(current_nhia),
        "nhia_current_clinic_record_date": current_nhia.get("checked_date") or None,
        "nhia_current_services_zh": current_services_zh,
        "nhia_current_contract_end_date": (
            CURRENT_NHIA_END_DATES.get(facility["facility_id"])
            or current_nhia.get("nhia_contract_end_or_closure") or None
        ),
        "nhia_current_record_source_url": (
            current_nhia.get("audit_source") or None
        ),
        "operating_status_review": (
            engine.OPERATING_REVIEW_INDEX.get(facility["facility_id"], {}).get("status")
            or None
        ),
        "operating_status_notice": (
            engine.OPERATING_REVIEW_INDEX.get(facility["facility_id"], {}).get(
                "summary_zh" if lang == "zh" else "summary_en"
            ) or None
        ),
        "operating_status_evidence_urls": [
            link for link in (
                engine.OPERATING_REVIEW_INDEX.get(facility["facility_id"], {}).get("source_url"),
                engine.OPERATING_REVIEW_INDEX.get(facility["facility_id"], {}).get("conflicting_source_url"),
            ) if link
        ],
        "provider_services_source_url": provider.get("service_evidence_url") or None,
        "provider_services_review_date": provider.get("verified_on") or None,
        "provider_evidence_reference": provider.get("evidence_reference") or None,
        "provider_services_notice": (
            "Based on provider-published services; clinic staffing and appointment "
            "availability are not guaranteed."
            if provider_source_level == "PROVIDER_FIRST_PARTY" else
            "Based on a user-supplied storefront photo corroborated by a clinic directory; "
            "current services and consultation times are not independently confirmed."
            if provider_source_level == "PROVIDER_STOREFRONT_PHOTO" else
            "Directory-listed general outpatient care; actual advertised services and "
            "the exact Google Maps business identity remain unconfirmed."
            if provider_source_level == "SECONDARY_DIRECTORY_ONLY" else
            "Kaohsiung influenza program and the current NHIA directory support public "
            "general-outpatient discovery. This is not confirmation of specific Fever care today."
            if provider_source_level == "GOVERNMENT_PROGRAM_PLUS_USER_REPORT" else
            "Kaohsiung public-health program confirms listed participation; "
            "consider as a general outpatient possibility only, not as "
            "advertised specialist care or guaranteed same-day treatment."
            if provider_source_level == "GOVERNMENT_PUBLIC_HEALTH_PROGRAM" else None
        ),
        "provider_source_grade": provider_source_level or None,
        "provider_reviewed_symptom_ids": sorted(set(
            x for x in provider.get("reviewed_symptom_ids", "").split(";") if x
        )),
        "provider_matched_symptom_ids": verified_symptom_ids,
        "general_outpatient_symptom_ids": outpatient_symptom_ids,
        # Short patient-facing wording; do not label code 00 as Family Medicine.
        "general_outpatient_display_label": (
            "提供一般門診診療服務" if lang == "zh"
            else "General outpatient consultation available"
        ) if outpatient_symptom_ids else None,
        "result_group": (
            "GENERAL_OUTPATIENT_OPTIONS"
            if outpatient_symptom_ids and not verified_symptom_ids
            and not matched_depts else "DEPARTMENT_MATCHES"
        ),
        "general_outpatient_source_url": (
            current_nhia.get("audit_source") or provider.get("service_evidence_url") or None
        ) if outpatient_symptom_ids else None,
        "recommendation_evidence_level": (
            "PROVIDER_ADVERTISED_SERVICE_MATCH"
            if verified_symptom_ids else
            "GENERAL_OUTPATIENT_CANDIDATE_NOT_SPECIFIC_SERVICE_VERIFIED"
            if outpatient_symptom_ids else
            "NHIA_DIRECTORY_DEPARTMENT_MATCH_NOT_PROVIDER_VERIFIED"
        ),
        "service_match_notice": (
            "Provider-advertised service is relevant for navigation, not a diagnosis or "
            "confirmation that today's clinician can treat this specific symptom."
            if verified_symptom_ids else
            "General outpatient possibility for the selected concern. Specific services, "
            "current operation and physician availability have NOT been confirmed."
            if outpatient_symptom_ids else
            "This result comes from the NHIA-derived department directory; the clinic's "
            "currently advertised care for this symptom has not been independently confirmed."
        ),
        "specialty_evidence_level": (
            "NAVIGO_MANUAL_CATEGORY_OVERRIDE_NOT_NHIA_REGISTERED_SPECIALTY"
            if facility["facility_id"] == engine.PINAY_DERMA_FACILITY_ID
            else "NAVIGO_DIRECTORY_LISTED_NOT_CURRENT_SERVICE_VERIFIED"
        ),
        "specialty_notice": (
            "Navigo groups Pinay Derma under Dermatology for discovery. Its public "
            "registration lists Family Medicine. Confirm dermatology services before visiting."
            if facility["facility_id"] == engine.PINAY_DERMA_FACILITY_ID
            else "Facility name may emphasize one specialty, but multiple specialties can be "
            "listed. Confirm the relevant specialist's current consultation schedule "
            "before visiting."
        ),
        "english_name_verified": (
            facility.get("english_name_status", "").startswith("PUBLISHED_ENGLISH_NAME_SOURCE_MATCHED")
        ),
        "match_count": len(matched_symptoms),
        "maps_url": maps_listing_url or facility.get("google_maps_url", ""),
        "maps_url_type": (
            "FACILITY_SPECIFIC_PLACE_ID_MATCHED" if maps_listing_url
            else facility.get("google_maps_url_type", "")
        ),
        "maps_verification_status": (
            listing.get("listing_verification_status") if maps_listing_url
            else facility.get("google_maps_verification_status", "")
        ),
        # These are for proximity calculations only; they are not confirmed entrances.
        "latitude": latitude,
        "longitude": longitude,
        "coordinate_type": (
            "TGOS_MATCHED_BUILDING_ADDRESS_CANDIDATE" if coords is not None else None
        ),
        "coordinates_status": facility.get("coordinates_status", ""),
        "coordinate_provenance": facility.get("coordinate_provenance", "") or None,
        "physical_entrance_verified": (
            str(facility.get("physical_entrance_verified", "")).strip().upper() == "YES"
        ),
        "location_notes": facility.get("location_notes", ""),
        "distance_ranking_eligible": coords is not None,
        "distance_km": round(distance_km, 2) if distance_km is not None else None,
        "distance_type": (
            "STRAIGHT_LINE_TO_MATCHED_BUILDING_ADDRESS"
            if distance_km is not None else None
        ),
    }


def _localize_supplemental(row: dict, lang: str) -> dict:
    """Serialize a vetted supplementary clinic in the EXACT ordinary card contract.

    Never portray a public service name as NHIA registration. Never invent
    geocoded coordinates, current coverage, or appointment availability.
    """
    clinic = row["supplemental_entry"]
    fac = row["facility"]
    code = clinic["code"]
    grade = clinic["grade"]
    official = grade == "NHIA_CURRENT_DEPARTMENT"
    general = grade == "GENERAL_OUTPATIENT_LISTED_NOT_FAMILY_MEDICINE"
    department = engine.DEPT_INDEX.get(code, {}) if code else {}
    official_specialties = ([{
        "department_code": code,
        "name_en": department.get("department_name_en") or clinic["service_en"],
        "name_zh": department.get("department_name_zh") or clinic["service_zh"],
    }] if official else [])
    return {
        "facility_id": fac["facility_id"],
        "facility_type": "clinic",
        "district_zh": registered_district(fac),
        "name_zh": fac["name_zh"],
        "official_registered_name_zh": fac["name_zh"],
        "name_en": None,
        "display_name": fac["name_zh"],
        "name_en_display": None,
        "official_address_zh": fac["official_address_zh"],
        "address_zh": fac["official_address_zh"],
        "phone": clinic["phone"],
        "website_url": None,
        "registration_url": None,
        "maps_url": fac["google_maps_url"],
        "maps_url_type": "SEARCH_BY_EXACT_NAME_AND_ADDRESS_NOT_VERIFIED_PIN",
        "matched_symptom_ids": row["matched_symptom_ids"],
        "matched_department_codes": row["matched_department_codes"],
        "matched_specialties": official_specialties,
        "other_listed_specialties": [],
        "all_listed_specialties": official_specialties,
        "nhia_registered_specialties": official_specialties,
        "provider_matched_symptom_ids": row["provider_matched_symptom_ids"],
        "general_outpatient_symptom_ids": row["general_outpatient_symptom_ids"],
        "general_outpatient_display_label": (
            "提供一般門診診療服務" if lang == "zh"
            else "General outpatient consultation available"
        ) if general else None,
        "result_group": "GENERAL_OUTPATIENT_OPTIONS" if general else "DEPARTMENT_MATCHES",
        "recommendation_evidence_level": (
            "NHIA_CURRENT_DEPARTMENT_ADDITION" if official else
            "GENERAL_OUTPATIENT_CANDIDATE_NOT_SPECIFIC_SERVICE_VERIFIED" if general else
            "PUBLIC_LISTED_SERVICE_NAVIGATION_NOT_NHIA_DEPARTMENT_CONFIRMED"
        ),
        "supplemental_source_url": clinic["source"],
        "supplemental_listed_care_en": clinic["service_en"] if not official else None,
        "supplemental_listed_care_zh": clinic["service_zh"] if not official else None,
        "supplemental_source_grade": grade,
        "supplemental_nhia_status_needs_confirmation": (
            grade == "PUBLIC_REHAB_SERVICE_OLD_NHIA_ID_UNCONFIRMED"
        ),
        "supplemental_entry": True,
        "match_count": row["match_count"],
        "latitude": None,
        "longitude": None,
        "distance_km": None,
        "distance_ranking_eligible": False,
        "coordinates_status": "NOT_VERIFIED",
        "physical_entrance_verified": False,
        "nhia_current_contract_end_reported": False,
    }


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "facility_count": len(engine.FACILITIES),
        "maps_listing_name_verified_count": len(engine.FACILITY_LISTING_INDEX),
        "facility_type_counts": engine.FACILITY_TYPE_COUNTS,
        "facility_department_count": len(engine.LINKS),
        "department_count": len(engine.DEPARTMENTS),
        "symptom_rule_count": len(engine.RULES),
        "distance_ranking_enabled": engine.COORDINATE_ELIGIBLE_FACILITY_COUNT > 0,
        "distance_ranking_requires_origin": True,
        "coordinate_eligible_facility_count": engine.COORDINATE_ELIGIBLE_FACILITY_COUNT,
        "coordinate_unavailable_facility_count": engine.COORDINATE_UNAVAILABLE_FACILITY_COUNT,
        "coordinate_type": "TGOS_MATCHED_BUILDING_ADDRESS_CANDIDATE",
        "data_notice": DATA_NOTICE,
    }


@app.get("/api/symptoms")
def symptoms(lang: str = "en"):
    _lang(lang)
    return {
        "items": [
            {
                "symptom_id": rule["symptom_id"],
                "label": rule["symptom_zh"] if lang == "zh" else rule["symptom_en"],
                "symptom_en": rule["symptom_en"],
                "symptom_zh": rule["symptom_zh"],
                "rule_status": rule["rule_status"],
            }
            for rule in engine.RULES
        ],
        "data_notice": DATA_NOTICE,
    }


@app.get("/api/departments")
def departments(lang: str = "en"):
    _lang(lang)
    return {
        "items": [
            {
                "department_code": department["department_code"],
                "label": department["department_name_zh"] if lang == "zh" else department["department_name_en"],
                "name_en": department["department_name_en"],
                "name_zh": department["department_name_zh"],
            }
            for department in engine.DEPARTMENTS
        ]
    }


@app.get("/api/directory/family-medicine")
def family_medicine_directory(
    lang: str = "en",
    page: int = Query(1, ge=1),
    facility_type: Literal["all", "hospital", "clinic"] = "clinic",
    district: Optional[str] = None,
    origin_latitude: Optional[float] = Query(None, ge=-90, le=90),
    origin_longitude: Optional[float] = Query(None, ge=-180, le=180),
):
    _lang(lang)
    if (origin_latitude is None) != (origin_longitude is None):
        raise HTTPException(status_code=422, detail="Provide both origin coordinates")
    try:
        selected_district = normalize_district(district)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    rows = []
    for fid in engine.DEPT_FACILITIES.get("01", ()):
        facility = engine.FACILITY_INDEX.get(fid)
        if facility is None or fid in engine.ADVERTISED_ONLY_FACILITIES:
            continue
        if facility_type != "all" and engine.facility_type(facility) != facility_type:
            continue
        if selected_district and registered_district(facility) != selected_district:
            continue
        distance = None
        if origin_latitude is not None:
            coords = engine.get_facility_coordinates(facility)
            if coords is not None:
                distance = engine.haversine_km(origin_latitude, origin_longitude, *coords)
        rows.append((facility, distance))
    rows.sort(key=lambda row: (
        row[1] is None, row[1] or 0, row[0]["name_zh"], row[0]["facility_id"],
    ))
    page_size = 25
    start = (page - 1) * page_size
    return {
        "total": len(rows),
        "total_pages": (len(rows) + page_size - 1) // page_size,
        "items": [
            _localize_facility(facility, lang, [], ["01"], distance)
            for facility, distance in rows[start:start + page_size]
        ],
    }


@app.get("/api/recommendations")
def recommendations(
    symptoms: str = Query(..., description="Comma-separated symptom IDs, e.g. skin_rash,acne"),
    lang: str = "en",
    search: str = "",
    district: Optional[str] = Query(None, description="Strict district membership filter, e.g. 楠梓區 or Nanzi District. Unlike a distance origin, this excludes all other districts."),
    facility_type: Literal["all", "hospital", "clinic", "other"] = Query(
        "all", description="Filter before pagination: all, hospital, clinic, or other."
    ),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    origin_latitude: Optional[float] = Query(
        None, ge=-90, le=90,
        description="Optional user's latitude. Provide together with origin_longitude to enable nearest-first sorting.",
    ),
    origin_longitude: Optional[float] = Query(
        None, ge=-180, le=180,
        description="Optional user's longitude. Provide together with origin_latitude to enable nearest-first sorting.",
    ),
):
    _lang(lang)
    if (origin_latitude is None) != (origin_longitude is None):
        raise HTTPException(
            status_code=422,
            detail="Provide both origin_latitude and origin_longitude, or neither.",
        )

    ids = [item.strip() for item in symptoms.split(",") if item.strip()]
    ids = list(dict.fromkeys(ids))
    if not ids:
        raise HTTPException(status_code=422, detail="Select at least one symptom")
    if len(ids) > len(engine.SYMPTOMS):
        raise HTTPException(status_code=422, detail="Too many symptoms")

    try:
        rules, matches, _ = engine.recommend_multiple(
            ids,
            search_text="",
            limit=None,
            origin_latitude=origin_latitude,
            origin_longitude=origin_longitude,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    # Merge the seven evidence-linked, non-TCM supplement entries before
    # district/type filtering, distance ordering, counts, and pagination.
    # Keep the original 2,947 baseline dataset and physician-reviewed rules untouched.
    matches.extend(supplemental_clinics.candidates(ids, engine.SYMPTOMS, engine.FACILITY_INDEX))
    if origin_latitude is not None:
        matches.sort(key=lambda row: (
            row["distance_km"] is None,
            row["distance_km"] if row["distance_km"] is not None else float("inf"),
            -row["match_count"],
            row["facility"]["name_zh"],
            row["facility"]["facility_id"],
        ))
    else:
        matches.sort(key=lambda row: (
            -row["match_count"],
            row["facility"]["name_zh"],
            row["facility"]["facility_id"],
        ))

    # District search is NOT the same as the location reference point.
    # Fail closed for unknown district names; filter BEFORE pagination/counts.
    try:
        selected_district = normalize_district(district)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if selected_district is not None:
        matches = [
            row for row in matches
            if registered_district(row["facility"]) == selected_district
        ]

    # Search both English and Chinese display fields, plus the stable facility ID.
    needle = search.strip().casefold()
    if needle:
        matches = [
            row for row in matches
            if needle in " ".join([
                row["facility"].get("name_zh", ""),
                engine.FACILITY_LISTING_INDEX.get(row["facility"]["facility_id"], {}).get("maps_display_name_zh", ""),
                row["facility"].get("name_en", ""),
                row["facility"].get("official_address_zh", ""),
                row["facility"].get("facility_id", ""),
            ]).casefold()
        ]

    # Apply institution category before pagination and distance-summary counts.
    # Never filter only the current page: doing so produces misleading totals.
    if facility_type != "all":
        matches = [
            row for row in matches
            if engine.facility_type(row["facility"]) == facility_type
        ]

    count = len(matches)
    coordinate_available_count = sum(
        engine.get_facility_coordinates(row["facility"]) is not None for row in matches
    )
    distance_ranked_count = sum(row["distance_km"] is not None for row in matches) if origin_latitude is not None else 0
    start = (page - 1) * page_size
    chosen = matches[start:start + page_size]

    matched_codes = list(dict.fromkeys(rule["department_code"] for rule in rules))
    matched_departments = []
    for code in matched_codes:
        department = engine.DEPT_INDEX.get(code, {})
        matched_departments.append({
            "department_code": code,
            "name_en": department.get("department_name_en", ""),
            "name_zh": department.get("department_name_zh", ""),
            "label": department.get("department_name_zh", "") if lang == "zh" else department.get("department_name_en", ""),
        })

    distance_applied = origin_latitude is not None
    return {
        "selected_symptom_ids": ids,
        "facility_type": facility_type,
        "selected_district_zh": selected_district,
        "district_filter_enabled": selected_district is not None,
        "matched_departments": matched_departments,
        "total": count,
        "page": page,
        "page_size": page_size,
        "total_pages": (count + page_size - 1) // page_size,
        "ranking_method": (
            "straight_line_distance_ascending_then_symptom_coverage"
            if distance_applied else "symptom_coverage_descending_then_name"
        ),
        "distance_ranking_available": engine.COORDINATE_ELIGIBLE_FACILITY_COUNT > 0,
        "distance_ranking_enabled": distance_applied,
        "distance_origin": (
            {"latitude": origin_latitude, "longitude": origin_longitude}
            if distance_applied else None
        ),
        "coordinate_available_match_count": coordinate_available_count,
        "distance_ranked_match_count": distance_ranked_count,
        "distance_unavailable_match_count": count - coordinate_available_count,
        "items": [
            (_localize_supplemental(row, lang) if row.get("supplemental_entry")
             else _localize_facility(
                row["facility"],
                lang,
                row["matched_symptom_ids"],
                row["matched_department_codes"],
                row["distance_km"],
                row.get("provider_matched_symptom_ids", []),
                row.get("general_outpatient_symptom_ids", []),
            ))
            for row in chosen
        ],
        "data_notice": DATA_NOTICE,
    }


class RecommendationRequest(BaseModel):
    """Pilot browser request: send coordinates and symptoms in JSON, not a URL."""

    symptom_ids: list[str] = Field(min_length=1, max_length=27)
    lang: str = "en"
    search: str = Field(default="", max_length=200)
    district: Optional[str] = Field(default=None, max_length=80)
    facility_type: Literal["all", "hospital", "clinic", "other"] = "all"
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=25, ge=1, le=100)
    origin_latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    origin_longitude: Optional[float] = Field(default=None, ge=-180, le=180)


@app.post("/api/recommendations/query")
def recommendations_query(payload: RecommendationRequest):
    """Privacy-conscious alternative to GET for opt-in student pilot."""
    if len(set(payload.symptom_ids)) > len(engine.SYMPTOMS):
        raise HTTPException(status_code=422, detail="Too many symptoms")
    return recommendations(
        symptoms=",".join(payload.symptom_ids),
        lang=payload.lang,
        search=payload.search,
        district=payload.district,
        facility_type=payload.facility_type,
        page=payload.page,
        page_size=payload.page_size,
        origin_latitude=payload.origin_latitude,
        origin_longitude=payload.origin_longitude,
    )
