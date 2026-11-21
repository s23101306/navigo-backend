"""Independent, read-only audit of the CURRENT NHIA contracted clinic feed.

This is official directory/status/service-code corroboration, NOT verification of
advertised care, doctor availability, Google Maps entry, or medical suitability.

Usage:
    python audit_nhia_daily_code00.py output.csv

Data source: https://data.gov.tw/dataset/39283
Direct daily CSV: https://info.nhi.gov.tw/api/iode0000s01/Dataset?rId=A21030000I-D21004-009

Do not run from a production web request. This script never writes into the
backend's source data/ directory or changes recommendation indexes.
"""
import csv
import io
import sys
import urllib.request
from collections import Counter
from datetime import date
from pathlib import Path

import engine

URL = "https://info.nhi.gov.tw/api/iode0000s01/Dataset?rId=A21030000I-D21004-009"
HEADERS = {
    "User-Agent": "Navigo-Research-Audit/1.0 (academic noncommercial; no personal data)",
    "Accept": "text/csv,*/*",
}
EXPECTED_ID = "醫事機構代碼"
REPORT_COLUMNS = [
    "facility_id", "navigo_name_zh", "navigo_address_zh", "nhia_name_zh",
    "nhia_address_zh", "nhia_phone", "nhia_service_items",
    "nhia_department_items", "nhia_contract_end_or_closure",
    "identity_match", "current_feed_presence", "audit_source",
    "checked_date", "discrepancy_notes",
]


def fetch_nhia_clinics(timeout=35):
    request = urllib.request.Request(URL, headers=HEADERS)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        raw = response.read()
    if len(raw) < 1000:
        raise ValueError("NHIA dataset response was unexpectedly short")
    for encoding in ("utf-8-sig", "cp950", "big5"):
        try:
            txt = raw.decode(encoding)
            if EXPECTED_ID in txt[:1000]:
                break
        except UnicodeDecodeError:
            pass
    else:
        raise ValueError("NHIA dataset had an unexpected encoding/header")
    reader = csv.DictReader(io.StringIO(txt))
    if EXPECTED_ID not in (reader.fieldnames or []):
        raise ValueError("NHIA CSV schema no longer matches published metadata")
    return list(reader)


def audit(source, output):
    by_id = {}
    for record in source:
        fid = (record.get(EXPECTED_ID) or "").strip()
        if len(fid) == 10 and fid.isdigit():
            if fid in by_id:
                raise ValueError("Duplicate facility ID in daily NHIA clinic feed: " + fid)
            by_id[fid] = record

    code00 = sorted({
        r["facility_id"]
        for r in engine.LINKS if r["department_code"] == "00"
    })
    code00_clinics = [
        fid for fid in code00 if engine.facility_type(engine.FACILITY_INDEX[fid]) == "clinic"
    ]
    matched = 0
    report = []
    for fid in code00_clinics:
        local = engine.FACILITY_INDEX[fid]
        remote = by_id.get(fid)
        if remote:
            matched += 1
        remote = remote or {}
        name = (remote.get("醫事機構名稱") or "").strip()
        address = (remote.get("地址") or "").strip()
        local_name = local["name_zh"].strip()
        normalized = lambda x: "".join(x.split()).replace("臺","台").replace("１","1")
        name_match = bool(name) and normalized(name) == normalized(local_name)
        notes = []
        if not remote:
            notes.append("Not found in CURRENT contracted clinic feed; not proof of closure")
        elif not name_match:
            notes.append("Name differs from archived Navigo snapshot: verify identity/change")
        if remote and address and normalized(address) != normalized(local["official_address_zh"]):
            notes.append("Address differs: verify provider's actual Google Maps location")
        row = {
            "facility_id": fid,
            "navigo_name_zh": local_name,
            "navigo_address_zh": local["official_address_zh"],
            "nhia_name_zh": name,
            "nhia_address_zh": address,
            "nhia_phone": (remote.get("電話") or "").strip(),
            "nhia_service_items": (remote.get("服務項目") or "").strip(),
            "nhia_department_items": (remote.get("診療科別") or "").strip(),
            "nhia_contract_end_or_closure": (remote.get("終止合約或歇業日期") or "").strip(),
            "identity_match": "NAME_MATCH" if name_match else "NAME_MISMATCH_OR_NOT_LISTED",
            "current_feed_presence": "PRESENT" if remote else "NOT_PRESENT_CHECK_STATUS",
            "audit_source": URL,
            "checked_date": date.today().isoformat(),
            "discrepancy_notes": " | ".join(notes),
        }
        report.append(row)

    if matched < 25:
        raise ValueError("Too few code-00 clinic matches in NHIA feed; abort rather than pretend a valid refresh")
    Path(output).parent.mkdir(parents=True, exist_ok=True)
    with open(output, "w", encoding="utf-8-sig", newline="") as out:
        wr = csv.DictWriter(out, fieldnames=REPORT_COLUMNS)
        wr.writeheader()
        wr.writerows(report)
    c = Counter(r["identity_match"] for r in report)
    print("NHIA_AUDIT_DONE: source=official daily clinic feed")
    print("CODE00_CLINICS_IN_OLD_NAVIGO_SNAPSHOT:", len(code00_clinics))
    print("CURRENT_NHIA_FACILITY_ID_MATCHES:", matched)
    print("NOT_PRESENT_IN_CURRENT_CONTRACTED_CLINIC_FEED:", len(code00_clinics)-matched)
    print("IDENTITY_SUMMARY:", dict(c))
    print("NOTE: Contracted list absence is not proof of closure; advertised services are not in this source.")
    print("FIRST_DISCREPANCIES:")
    for row in (r for r in report if r["discrepancy_notes"]):
        print(row["facility_id"], row["navigo_name_zh"], row["nhia_name_zh"], row["discrepancy_notes"])
        if sum(1 for x in report if x["facility_id"] <= row["facility_id"] and x["discrepancy_notes"]) >= 25:
            break
    return report


if __name__ == "__main__":
    report_path = sys.argv[1] if len(sys.argv) > 1 else "nhia_code00_daily_reconcile.csv"
    audit(fetch_nhia_clinics(), report_path)
