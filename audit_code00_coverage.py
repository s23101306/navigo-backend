"""Read-only code-00 coverage export for QA, not clinical approval.

Usage:
  python audit_code00_coverage.py
  python audit_code00_coverage.py /path/to/output.csv
Source NHIA records and the symptom rule CSV are not modified.
"""
import csv
import sys
from pathlib import Path
from collections import Counter

import engine

FIELDS = [
    "facility_id", "registered_name_zh", "district_zh", "official_address_zh",
    "nhia_department_codes", "code00_only", "public_recommendation_status",
    "advertised_focus_en", "advertised_focus_zh", "advertised_services_en",
    "provider_evidence_level", "provider_source_url",
    "directly_reviewed_symptom_ids", "provisional_general_outpatient_ids",
    "phone", "contract_or_identity_review", "next_research_action",
]


def rows():
    relations = {}
    for relation in engine.LINKS:
        fid = relation["facility_id"]
        relations.setdefault(fid, set()).add(relation["department_code"])
    eligible = sorted(fid for fid, codes in relations.items() if "00" in codes)
    for fid in eligible:
        facility = engine.FACILITY_INDEX[fid]
        provider = engine.PROVIDER_CARE_INDEX.get(fid, {})
        contract = engine.OPERATING_REVIEW_INDEX.get(fid, {})
        contact = engine.CONTACT_INDEX.get(fid, {})
        codes = relations[fid]
        if fid in engine.PUBLIC_RECOMMENDATION_EXCLUSIONS:
            next_action = "EXCLUDED_EMPLOYEE_OR_INSTITUTIONAL_MEDICAL_OFFICE"
        elif contract:
            next_action = "VERIFY_CURRENT_IDENTITY_CONTRACT_AND_PUBLIC_ACCESS"
        elif not provider:
            next_action = "VERIFY_PROVIDER_ADVERTISED_CARE_AND_GOOGLE_MAPS_IDENTITY"
        elif provider["evidence_level"] != "PROVIDER_FIRST_PARTY":
            next_action = "CONFIRM_EXACT_PROVIDER_WEBSITE_OR_STOREFRONT"
        elif not provider["reviewed_symptom_ids"] and not provider.get("general_outpatient_symptom_ids"):
            next_action = "DISPLAY_ONLY_NO_SYMPTOM_CLAIM"
        else:
            next_action = "EVIDENCE_PRESENT_RECHECK_CLINIC_STAFF_AND_SCHEDULE"
        yield {
            "facility_id": fid,
            "registered_name_zh": facility["name_zh"],
            "district_zh": facility["official_address_zh"][3:6] if len(facility["official_address_zh"]) >= 6 else "",
            "official_address_zh": facility["official_address_zh"],
            "nhia_department_codes": ";".join(sorted(codes)),
            "code00_only": "YES" if codes == {"00"} else "NO",
            "public_recommendation_status": (
                "EXCLUDED_EMPLOYEE_OR_INSTITUTIONAL"
                if fid in engine.PUBLIC_RECOMMENDATION_EXCLUSIONS
                else "PUBLIC_CANDIDATE_ACCESS_NOT_GUARANTEED"
            ),
            "advertised_focus_en": provider.get("care_focus_en", ""),
            "advertised_focus_zh": provider.get("care_focus_zh", ""),
            "advertised_services_en": provider.get("services_en", ""),
            "provider_evidence_level": provider.get("evidence_level", "NOT_VERIFIED"),
            "provider_source_url": provider.get("service_evidence_url", ""),
            "directly_reviewed_symptom_ids": provider.get("reviewed_symptom_ids", ""),
            "provisional_general_outpatient_ids": provider.get("general_outpatient_symptom_ids", ""),
            "phone": provider.get("verified_phone") or contact.get("verified_phone", ""),
            "contract_or_identity_review": contract.get("status", ""),
            "next_research_action": next_action,
        }


def build(output=None):
    data = list(rows())
    ids = [r["facility_id"] for r in data]
    if len(ids) != len(set(ids)):
        raise ValueError("Code-00 audit would duplicate facility IDs")
    if not all(len(fid) == 10 and fid.isdigit() for fid in ids):
        raise ValueError("Code-00 audit would damage an NHIA ID")
    stats = Counter(x["provider_evidence_level"] for x in data)
    summary = {
        "total_code00": len(data),
        "only_code00": sum(row["code00_only"] == "YES" for row in data),
        "unique_ids": len(set(ids)),
        "provider_evidence": dict(stats),
        "operating_or_identity_flags": sum(bool(row["contract_or_identity_review"]) for row in data),
    }
    if output is not None:
        Path(output).parent.mkdir(parents=True, exist_ok=True)
        with open(output, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows(data)
    return data, summary


if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else "code00_coverage_current.csv"
    _, stats = build(path)
    print(stats)
