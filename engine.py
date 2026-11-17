"""Navigo rule-based healthcare navigation engine.

This is a research prototype, not a diagnostic or clinical triage system.
TGOS coordinates are matched building-address candidates, not verified
patient entrances or road-network routes.
"""
import csv
import math
from collections import defaultdict
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"
EARTH_RADIUS_KM = 6371.0088
ELIGIBLE_COORDINATE_STATUS = {"ADDRESS_MATCHED_BUILDING_CANDIDATE", "TGOS_VERIFIED", "VERIFIED"}


def read_csv(name):
    with (DATA / name).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


FACILITIES = read_csv("facilities.csv")
DEPARTMENTS = read_csv("departments.csv")
LINKS = read_csv("facility_departments.csv")
RULES = read_csv("symptom_department_rules.csv")

# NAVIGO APP-ONLY override (2026-11-09): do not modify the NHIA-derived CSV.
# Pinay Derma/媄仁診所 is still officially registered under Family Medicine (01).
# At the project's request, its *effective Navigo recommendation category* is
# Dermatology (11). This is NOT a claim that it is a registered dermatologist.
PINAY_DERMA_FACILITY_ID = "3507310235"
ASE_EMPLOYEE_OFFICE_ID = "3402040512"
_PINAY_SOURCE_LINKS = [r for r in LINKS if r["facility_id"] == PINAY_DERMA_FACILITY_ID]
if len(_PINAY_SOURCE_LINKS) != 1 or _PINAY_SOURCE_LINKS[0]["department_code"] != "01":
    raise ValueError("Pinay Derma source specialty changed; review the manual override")
_PINAY_SOURCE_LINKS[0]["department_code"] = "11"
_PINAY_SOURCE_LINKS[0]["department_name_zh"] = "皮膚科"

# Only approved, facility-specific listing names belong in this separate overlay.
# The SQL-derived name_zh and official_address_zh are NEVER overwritten.
# This CSV is optional for backwards compatibility, but is required to activate
# any new Maps listing aliases. Do not interpret name verification as entrance
# or consultation-hours verification.
LISTING_NAMES_PATH = DATA / "facility_listing_names.csv"
FACILITY_LISTING_NAMES = read_csv("facility_listing_names.csv") if LISTING_NAMES_PATH.exists() else []
FACILITY_LISTING_INDEX = {}
for listing in FACILITY_LISTING_NAMES:
    fid = listing.get("facility_id", "").strip()
    if not fid or fid in FACILITY_LISTING_INDEX:
        raise ValueError("Missing or duplicate facility ID in facility_listing_names.csv")
    FACILITY_LISTING_INDEX[fid] = listing

# Facility type is derived from the institution identifier and registered name.
# This file does not contain an explicit official facility_type field; type labels
# are UI grouping candidates rather than a separately verified NHIA contract tier.
# Unclear institutions (e.g. public health centers and pathology centers) remain
# in the directory as 'other' and are never silently classified as a clinic.
HOSPITAL_PREFIXES = frozenset({"01", "05", "06", "08", "09", "11", "12", "13", "14", "15"})
CLINIC_PREFIXES = frozenset({"35", "37", "38", "41"})


def facility_type(facility):
    """Return hospital, clinic, or other using stable source directory fields."""
    code = str(facility.get("facility_id", ""))
    name = str(facility.get("name_zh", ""))
    if code[:2] in HOSPITAL_PREFIXES or "醫院" in name:
        return "hospital"
    if code[:2] in CLINIC_PREFIXES or "診所" in name:
        return "clinic"
    return "other"


FACILITY_TYPE_COUNTS = {
    kind: sum(facility_type(f) == kind for f in FACILITIES)
    for kind in ("hospital", "clinic", "other")
}

FACILITY_INDEX = {f["facility_id"]: f for f in FACILITIES}
DEPT_INDEX = {d["department_code"]: d for d in DEPARTMENTS}

# Explicitly restricted medical offices are not public student destinations.
# Exclude them from recommendation indices, NOT from original facility/department
# sources. Ambiguous corporate names require further evidence, not guessing.
RESTRICTED_PUBLIC_PATTERNS = ("醫務室", "員工診所", "職員診所", "員工健康中心", "股份有限公司")
PUBLIC_RECOMMENDATION_EXCLUSIONS = {
    f["facility_id"] for f in FACILITIES
    if (f["facility_id"] == ASE_EMPLOYEE_OFFICE_ID
        or any(p in f["name_zh"] for p in RESTRICTED_PUBLIC_PATTERNS))
}
DEPT_FACILITIES = defaultdict(set)
FACILITY_DEPT_CODES = defaultdict(set)
for relation in LINKS:
    if relation["facility_id"] in PUBLIC_RECOMMENDATION_EXCLUSIONS:
        continue
    DEPT_FACILITIES[relation["department_code"]].add(relation["facility_id"])
    FACILITY_DEPT_CODES[relation["facility_id"]].add(relation["department_code"])
SYMPTOMS = {r["symptom_id"]: r for r in RULES}

# Source-linked provider information is a separate, small research enrichment layer.
# It never mutates the NHIA extract, the 27 physician-reviewed navigation rules,
# or the original facility and relationship counts.
PROVIDER_CARE_INDEX = {}
ADVERTISED_ONLY_FACILITIES = set()
EVIDENCE_LEVELS = {
    "PROVIDER_FIRST_PARTY", "PROVIDER_STOREFRONT_PHOTO",
    "SECONDARY_DIRECTORY_ONLY", "GOVERNMENT_PROGRAM_PLUS_USER_REPORT",
    "GOVERNMENT_PUBLIC_HEALTH_PROGRAM",
}
MATCH_POLICIES = {
    "DIRECTORY_FALLBACK", "ADVERTISED_ONLY", "GENERAL_OUTPATIENT_DISCOVERY",
}
for record in read_csv("provider_advertised_care.csv"):
    fid = record["facility_id"].strip()
    if len(fid) != 10 or not fid.isdigit() or fid not in FACILITY_INDEX or fid in PROVIDER_CARE_INDEX:
        raise ValueError("Invalid, missing or duplicate facility in provider evidence: " + fid)
    if fid in PUBLIC_RECOMMENDATION_EXCLUSIONS:
        raise ValueError("Employee/company medical office not allowed in provider evidence: " + fid)
    level = record["evidence_level"]
    if level not in EVIDENCE_LEVELS:
        raise ValueError("Unknown provider evidence level: " + fid)
    if record["matching_policy"] not in MATCH_POLICIES:
        raise ValueError("Unrecognized matching policy: " + fid)
    if level == "PROVIDER_FIRST_PARTY":
        if not all(record[k].startswith("https://") for k in ("provider_website_url", "service_evidence_url")):
            raise ValueError("Provider evidence must contain first-party HTTPS URLs: " + fid)
    else:
        # A directory is not a provider website. A supplied photo/field report
        # must be explicitly traceable and can never create an official URL.
        if record["provider_website_url"] or not record["service_evidence_url"].startswith("https://"):
            raise ValueError("Non-website evidence cannot masquerade as provider website: " + fid)
        if not record.get("evidence_reference", "").strip():
            raise ValueError("Missing user evidence reference: " + fid)
    english = [x.strip() for x in record["services_en"].split(";") if x.strip()]
    chinese = [x.strip() for x in record["services_zh"].split(";") if x.strip()]
    if len(english) != len(chinese):
        raise ValueError("Provider service translations must align: " + fid)
    direct = {x.strip() for x in record["reviewed_symptom_ids"].split(";") if x.strip()}
    outpatient = {x.strip() for x in record["general_outpatient_symptom_ids"].split(";") if x.strip()}
    if not (direct | outpatient).issubset(SYMPTOMS):
        raise ValueError("Provider navigation mapping refers to an unknown symptom: " + fid)
    if direct & outpatient:
        raise ValueError("Direct and provisional matches must be distinct: " + fid)
    if direct and level in {"SECONDARY_DIRECTORY_ONLY", "GOVERNMENT_PROGRAM_PLUS_USER_REPORT"}:
        raise ValueError("Secondary directory does not establish advertised-specific symptom matches: " + fid)
    if record["matching_policy"] == "ADVERTISED_ONLY" and not (direct or outpatient):
        raise ValueError("Advertised-only facility requires an evidence-based mapping: " + fid)
    if record["matching_policy"] == "GENERAL_OUTPATIENT_DISCOVERY":
        if direct or not outpatient:
            raise ValueError("Discovery-only record needs solely provisional outpatient symptoms: " + fid)
    PROVIDER_CARE_INDEX[fid] = record
    if record["matching_policy"] == "ADVERTISED_ONLY":
        ADVERTISED_ONLY_FACILITIES.add(fid)

# Separately verified phone numbers. Contact evidence must NEVER be used to
# infer specialty, match a symptom, claim a website, or change the official
# NHIA address. The index is keyed by the exact 10-digit NHIA facility ID.
CONTACT_INDEX = {}
for contact in read_csv("facility_verified_contacts.csv"):
    fid = contact["facility_id"].strip()
    if len(fid) != 10 or not fid.isdigit() or fid not in FACILITY_INDEX or fid in CONTACT_INDEX:
        raise ValueError("Invalid or duplicate verified contact: " + fid)
    if fid in PUBLIC_RECOMMENDATION_EXCLUSIONS:
        raise ValueError("Employee-only clinic cannot be enriched as public: " + fid)
    if not contact["source_url"].startswith("https://"):
        raise ValueError("Missing HTTPS evidence for contact: " + fid)
    phone = contact["verified_phone"].strip()
    if not phone or not phone.startswith("07-") or len(phone) > 20:
        raise ValueError("Invalid Kaohsiung phone format: " + fid)
    CONTACT_INDEX[fid] = contact

# Current NHIA metadata is official registration/contact/service evidence, NEVER
# provider-advertised medical care or guaranteed staffing/appointment availability.
# This staged snapshot is generated and source-checked separately by GitHub Actions.
NHIA_CURRENT_CLINIC_INDEX = {}
NHIA_SNAPSHOT_PATH = DATA / "nhia_code00_current_clinic_snapshot.csv"
if NHIA_SNAPSHOT_PATH.exists():
    for record in read_csv("nhia_code00_current_clinic_snapshot.csv"):
        fid = record["facility_id"].strip()
        if (len(fid) != 10 or not fid.isdigit() or fid not in FACILITY_INDEX
                or fid in NHIA_CURRENT_CLINIC_INDEX
                or record["current_feed_presence"] != "PRESENT"
                or record["identity_match"] != "NAME_MATCH"
                or record["nhia_name_zh"].strip() != FACILITY_INDEX[fid]["name_zh"].strip()
                or not record["audit_source"].startswith("https://info.nhi.gov.tw/")):
            raise ValueError("Current NHIA snapshot invalid identity: " + fid)
        NHIA_CURRENT_CLINIC_INDEX[fid] = record
    if len(NHIA_CURRENT_CLINIC_INDEX) < 250:
        raise ValueError("Current NHIA snapshot incomplete, do not import")


# Operating-status conflicts are warnings, NOT proof of closure. The source
# directory is preserved, and patient-facing results should be cautious.
OPERATING_REVIEW_INDEX = {}
for flag in read_csv("facility_operating_review_flags.csv"):
    fid = flag["facility_id"].strip()
    if (fid not in FACILITY_INDEX or fid in OPERATING_REVIEW_INDEX
            or flag["status"] not in {"CONTRACT_STATUS_CONFLICT", "IDENTITY_AND_CONTRACT_CONFLICT", "BRAND_AFFILIATION_CONFLICT"}
            or not flag["source_url"].startswith("https://")
            or not flag["conflicting_source_url"].startswith("https://")):
        raise ValueError("Invalid or ambiguous operating review record: " + fid)
    OPERATING_REVIEW_INDEX[fid] = flag


# Optional directory discovery only: the NHIA lists outpatient consultations for
# these Code-00-only clinics. This is NOT Family Medicine registration or a
# physician-validated symptom-specific service. Keep this source-derived index
# separate from the 27 reviewed symptom-to-department rules and provider claims.
# Keep the five existing Family Medicine-mapped symptoms and explicitly add
# two common ENT symptoms for *additional general consultation discovery only*.
# Their clinician-reviewed ENT department mappings remain unchanged.
GENERAL_OUTPATIENT_DISCOVERY_SYMPTOMS = frozenset(
    {rule["symptom_id"] for rule in RULES if rule["department_code"] == "01"}
    | {"nasal_congestion", "sore_throat"}
)
if GENERAL_OUTPATIENT_DISCOVERY_SYMPTOMS != {
    "fever", "cough", "headache", "dizziness", "abdominal_pain",
    "nasal_congestion", "sore_throat"
}:
    raise ValueError("General outpatient seven-symptom scope changed; review policy")


def _general_outpatient_discovery_eligible(fid, nhia):
    if (fid in PUBLIC_RECOMMENDATION_EXCLUSIONS or fid in OPERATING_REVIEW_INDEX
            or FACILITY_DEPT_CODES.get(fid) != {"00"}
            or facility_type(FACILITY_INDEX[fid]) != "clinic"
            or "門診診療" not in nhia.get("nhia_service_items", "")):
        return False
    provider = PROVIDER_CARE_INDEX.get(fid, {})
    # Clinic-specific advertised specialty restrictions take precedence over
    # a broad administrative outpatient service item.
    if provider.get("matching_policy") == "ADVERTISED_ONLY":
        return False
    if (provider.get("care_focus_en")
            and "general outpatient" not in provider["care_focus_en"].lower()):
        return False
    return True


GENERAL_OUTPATIENT_DISCOVERY_FACILITIES = frozenset(
    fid for fid, nhia in NHIA_CURRENT_CLINIC_INDEX.items()
    if _general_outpatient_discovery_eligible(fid, nhia)
)


def _finite_float(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def get_facility_coordinates(facility):
    """Return (latitude, longitude) only for QA-approved building-address candidates."""
    if str(facility.get("location_ranking_eligible", "")).strip().upper() != "YES":
        return None
    status = str(facility.get("coordinates_status", "")).strip().upper()
    if status not in ELIGIBLE_COORDINATE_STATUS:
        return None

    latitude = _finite_float(facility.get("latitude"))
    longitude = _finite_float(facility.get("longitude"))
    if latitude is None or longitude is None:
        return None

    # Facility dataset is Kaohsiung City. Reject malformed or out-of-area points.
    if not (21.5 <= latitude <= 23.6 and 119.4 <= longitude <= 121.0):
        return None
    return latitude, longitude


COORDINATE_ELIGIBLE_FACILITY_COUNT = sum(
    get_facility_coordinates(f) is not None for f in FACILITIES
)
COORDINATE_UNAVAILABLE_FACILITY_COUNT = len(FACILITIES) - COORDINATE_ELIGIBLE_FACILITY_COUNT


def haversine_km(origin_latitude, origin_longitude, destination_latitude, destination_longitude):
    """Great-circle straight-line distance in kilometres (not road/travel distance)."""
    lat1, lon1, lat2, lon2 = map(
        math.radians,
        (origin_latitude, origin_longitude, destination_latitude, destination_longitude),
    )
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    a = min(1.0, max(0.0, a))
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(a))


def _validate_origin(origin_latitude, origin_longitude):
    if (origin_latitude is None) != (origin_longitude is None):
        raise ValueError("Provide both origin_latitude and origin_longitude, or neither.")
    if origin_latitude is None:
        return None
    latitude = _finite_float(origin_latitude)
    longitude = _finite_float(origin_longitude)
    if latitude is None or longitude is None:
        raise ValueError("Origin coordinates must be valid numbers.")
    if not -90 <= latitude <= 90 or not -180 <= longitude <= 180:
        raise ValueError("Origin coordinates are outside valid latitude/longitude ranges.")
    return latitude, longitude


def recommend(symptom_id, search_text="", limit=50):
    """Single-symptom compatibility helper using the same reviewed provider policy."""
    rule = SYMPTOMS.get(symptom_id)
    if rule is None:
        raise ValueError("Unknown symptom")
    _, rows, total = recommend_multiple([symptom_id], search_text=search_text, limit=limit)
    return rule, [row["facility"] for row in rows], total


def recommend_multiple(
    symptom_ids,
    search_text="",
    limit=None,
    origin_latitude=None,
    origin_longitude=None,
):
    """Combine proposed symptom rules and optionally rank by straight-line distance.

    With an origin, eligible building-address candidates are sorted nearest-first;
    symptom coverage is the tie-breaker. Facilities without approved coordinates
    remain in the results after coordinate-bearing facilities and have no distance.
    Without an origin, legacy symptom-coverage/name ordering is preserved.
    """
    ids = list(dict.fromkeys(symptom_ids))
    origin = _validate_origin(origin_latitude, origin_longitude)
    if not ids:
        return [], [], 0

    invalid = [sid for sid in ids if sid not in SYMPTOMS]
    if invalid:
        raise ValueError("Unknown symptom: " + ", ".join(invalid))

    selected_rules = [SYMPTOMS[sid] for sid in ids]
    match_index = defaultdict(lambda: {
        "symptoms": set(), "departments": set(),
        "provider_symptoms": set(), "outpatient_symptoms": set()
    })
    for rule in selected_rules:
        code = rule["department_code"]
        for fid in DEPT_FACILITIES[code]:
            if fid in FACILITY_INDEX and fid not in ADVERTISED_ONLY_FACILITIES:
                # Directory-based matching remains provisional where provider
                # service information is missing or not exhaustive.
                match_index[fid]["symptoms"].add(rule["symptom_id"])
                match_index[fid]["departments"].add(code)

    # Extra map/directory options for common Family Medicine-mapped concerns.
    # Never claim these NHIA Code-00 clinics are registered Family Medicine.
    for fid in GENERAL_OUTPATIENT_DISCOVERY_FACILITIES:
        for sid in ids:
            if sid in GENERAL_OUTPATIENT_DISCOVERY_SYMPTOMS:
                match_index[fid]["symptoms"].add(sid)
                match_index[fid]["outpatient_symptoms"].add(sid)

    # Only explicitly listed symptom candidates are included. Broad general
    # outpatient coverage is a *separate provisional navigation label*, not an
    # NHIA Family Medicine registration or physician-reviewed clinical rule.
    for fid, provider in PROVIDER_CARE_INDEX.items():
        direct_ids = set(provider["reviewed_symptom_ids"].split(";")) - {""}
        outpatient_ids = set(provider["general_outpatient_symptom_ids"].split(";")) - {""}
        for sid in ids:
            if sid in direct_ids or sid in outpatient_ids:
                match_index[fid]["symptoms"].add(sid)
                if sid in direct_ids:
                    match_index[fid]["departments"].add(SYMPTOMS[sid]["department_code"])
                    match_index[fid]["provider_symptoms"].add(sid)
                else:
                    match_index[fid]["outpatient_symptoms"].add(sid)

    needle = search_text.strip().casefold()
    rows = []
    for fid, match in match_index.items():
        facility = FACILITY_INDEX[fid]
        if needle and needle not in (
            facility["name_zh"] + " " + facility["official_address_zh"]
        ).casefold():
            continue

        coords = get_facility_coordinates(facility)
        distance = None
        if origin is not None and coords is not None:
            distance = haversine_km(origin[0], origin[1], coords[0], coords[1])

        rows.append({
            "facility": facility,
            "matched_symptom_ids": sorted(match["symptoms"], key=ids.index),
            "matched_department_codes": sorted(match["departments"]),
            "provider_matched_symptom_ids": sorted(match["provider_symptoms"], key=ids.index),
            "general_outpatient_symptom_ids": sorted(match["outpatient_symptoms"], key=ids.index),
            "match_count": len(match["symptoms"]),
            "distance_km": distance,
        })

    if origin is not None:
        rows.sort(key=lambda x: (
            x["distance_km"] is None,
            x["distance_km"] if x["distance_km"] is not None else math.inf,
            -x["match_count"],
            x["facility"]["name_zh"],
            x["facility"]["facility_id"],
        ))
    else:
        rows.sort(key=lambda x: (
            -x["match_count"],
            x["facility"]["name_zh"],
            x["facility"]["facility_id"],
        ))

    total = len(rows)
    return selected_rules, rows if limit is None else rows[:limit], total


if __name__ == "__main__":
    print("NAVIGO — demonstration only (proposed symptom mappings, no medical diagnosis)")
    for i, rule in enumerate(RULES, 1):
        print(f"{i:2} {rule['symptom_en']} / {rule['symptom_zh']}")
    pick = input("Choose number: ").strip()
    if not pick.isdigit() or not 1 <= int(pick) <= len(RULES):
        raise SystemExit("Invalid selection")
    rule, results, count = recommend(RULES[int(pick) - 1]["symptom_id"], limit=10)
    print(f"\nProposed department: {rule['department_name_zh']} ({rule['department_code']}); {count} matches")
    for facility in results:
        print(f"{facility['name_zh']} | {facility['official_address_zh']}\n  Maps: {facility['google_maps_url']}")
    print("NOTE: TGOS coordinates are building-address candidates, not verified patient entrances.")
