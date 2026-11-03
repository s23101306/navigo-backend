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
    "Research navigation prototype. The 27 symptom-to-department rules are proposed "
    "and have not been clinically reviewed; results are not diagnoses, triage, or "
    "medical-quality rankings. TGOS coordinates are address-level building candidates, "
    "not independently verified clinic entrances or Google Maps place pins. Distance "
    "is straight-line distance, not road, walking, or driving distance. Facilities "
    "without QA-approved coordinates remain listed but cannot be distance-ranked."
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
) -> dict:
    name_en = facility.get("name_en", "").strip()
    name_zh = facility.get("name_zh", "").strip()
    coords = engine.get_facility_coordinates(facility)
    latitude, longitude = coords if coords is not None else (None, None)

    return {
        "facility_id": facility["facility_id"],
        "facility_type": engine.facility_type(facility),
        "tgos_id": facility.get("tgos_id", ""),
        "display_name": name_zh if lang == "zh" else (name_en or name_zh),
        "name_zh": name_zh,
        "name_en": name_en or None,
        "english_name_status": facility.get("english_name_status", ""),
        "english_name_source": facility.get("english_name_source", "") or None,
        "official_address_zh": facility.get("official_address_zh", ""),
        "matched_symptom_ids": matched_symptoms,
        "matched_department_codes": matched_depts,
        "match_count": len(matched_symptoms),
        "maps_url": facility.get("google_maps_url", ""),
        "maps_url_type": facility.get("google_maps_url_type", ""),
        "maps_verification_status": facility.get("google_maps_verification_status", ""),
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


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "facility_count": len(engine.FACILITIES),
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


@app.get("/api/recommendations")
def recommendations(
    symptoms: str = Query(..., description="Comma-separated symptom IDs, e.g. skin_rash,acne"),
    lang: str = "en",
    search: str = "",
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

    # Search both English and Chinese display fields, plus the stable facility ID.
    needle = search.strip().casefold()
    if needle:
        matches = [
            row for row in matches
            if needle in " ".join([
                row["facility"].get("name_zh", ""),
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
            _localize_facility(
                row["facility"],
                lang,
                row["matched_symptom_ids"],
                row["matched_department_codes"],
                row["distance_km"],
            )
            for row in chosen
        ],
        "data_notice": DATA_NOTICE,
    }


class RecommendationRequest(BaseModel):
    """Pilot browser request: send coordinates and symptoms in JSON, not a URL."""

    symptom_ids: list[str] = Field(min_length=1, max_length=27)
    lang: str = "en"
    search: str = Field(default="", max_length=200)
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
        facility_type=payload.facility_type,
        page=payload.page,
        page_size=payload.page_size,
        origin_latitude=payload.origin_latitude,
        origin_longitude=payload.origin_longitude,
    )
