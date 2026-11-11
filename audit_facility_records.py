"""Offline, read-only facility QA for Navigo's 2,947-facility snapshot.

Run: py audit_facility_records.py
Creates qa_output/*.csv only. Never changes source CSVs or clinical rules.
This is an ANOMALY SCREEN, not web verification or a clinical accuracy score.
"""
import csv
from pathlib import Path

import engine
from district_filter import registered_district, DISTRICT_EN

OUT = Path(__file__).resolve().parent / "qa_output"

SPECIALTY_NAME_HINTS = {
    "皮膚科": "11", "骨科": "06", "眼科": "10",
    "耳鼻喉科": "09", "婦產科": "05", "小兒科": "04",
    "兒科": "04", "精神科": "13", "復健科": "14",
    "泌尿科": "08",
}
RESTRICTED_HINTS = ("員工", "附設醫務室", "公司醫務室", "廠區醫務室", "公司員工", "軍備局")
HEADERS = [
    "facility_id", "official_name_zh", "official_address_zh",
    "district_zh", "facility_type", "registered_codes_snapshot",
    "effective_navigo_codes", "all_effective_specialties",
    "audit_flags", "review_priority", "review_status",
    "evidence_source_url", "reviewer_note",
]


def write_csv(path, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=HEADERS)
        writer.writeheader()
        writer.writerows(rows)


def audit():
    assert len(engine.FACILITIES) == 2947, "Unexpected facility count; inspect source version"
    assert len(engine.LINKS) == 3831, "Unexpected facility-department count"
    official_relations = engine.read_csv("facility_departments.csv")
    official = {}
    for r in official_relations:
        official.setdefault(r["facility_id"], set()).add(r["department_code"])

    all_rows = []
    flagged = []
    fever_nanzi = []
    for f in engine.FACILITIES:
        fid = f["facility_id"]
        name = f.get("name_zh", "")
        district = registered_district(f)
        effective_codes = engine.FACILITY_DEPT_CODES.get(fid, set())
        registered_codes = official.get(fid, set())
        flags = []
        if district not in DISTRICT_EN:
            flags.append("UNKNOWN_REGISTERED_DISTRICT")
        if not registered_codes:
            flags.append("NO_REGISTERED_DEPARTMENT")
        for hint, code in SPECIALTY_NAME_HINTS.items():
            if hint in name and code not in registered_codes:
                flags.append("NAME_SUGGESTS_" + code + "_NOT_IN_NHIA_SNAPSHOT")
        if any(hint in name for hint in RESTRICTED_HINTS):
            flags.append("POSSIBLE_RESTRICTED_ACCESS_VERIFY")
        if registered_codes != effective_codes:
            flags.append("NAVIGO_EFFECTIVE_DIFFERS_FROM_REGISTERED_SOURCE")
        if fid == engine.ASE_EMPLOYEE_OFFICE_ID:
            flags.append("EXCLUDED_EMPLOYEE_OFFICE_BY_POLICY")
        row = {
            "facility_id": fid,
            "official_name_zh": name,
            "official_address_zh": f.get("official_address_zh", ""),
            "district_zh": district or "",
            "facility_type": engine.facility_type(f),
            "registered_codes_snapshot": ";".join(sorted(registered_codes)),
            "effective_navigo_codes": ";".join(sorted(effective_codes)),
            "all_effective_specialties": ";".join(
                engine.DEPT_INDEX.get(code, {}).get("department_name_zh", code)
                for code in sorted(effective_codes)
            ),
            "audit_flags": ";".join(sorted(set(flags))),
            "review_priority": "REVIEW" if flags else "NO_RULE_BASED_FLAG",
            "review_status": "UNREVIEWED",
            "evidence_source_url": "",
            "reviewer_note": "",
        }
        all_rows.append(row)
        if flags:
            flagged.append(row)
        if district == "楠梓區" and "01" in effective_codes:
            fever_nanzi.append(row)

    assert len({r["facility_id"] for r in all_rows}) == len(all_rows)
    OUT.mkdir(exist_ok=True)
    write_csv(OUT / "all_2947_facilities_qa.csv", all_rows)
    write_csv(OUT / "facility_records_for_manual_review.csv", flagged)
    write_csv(OUT / "nanzi_fever_family_medicine_candidates.csv", fever_nanzi)
    print(
        "AUDIT ONLY — no source data modified. "
        f"Total: {len(all_rows)}; rule-based flags: {len(flagged)}; "
        f"Nanzi fever candidate facilities: {len(fever_nanzi)}"
    )
    print("Files saved to:", OUT)
    print("IMPORTANT: An unflagged row is NOT internet-verified or clinically approved.")


if __name__ == "__main__":
    audit()
