"""Read-only crosscheck of 339 historical NHIA institution IDs against a fresh official CSV.

Does NOT change Navigo source files, recommendations or clinic classifications.
Output: audit artifacts for human verification.
"""
import csv
import datetime as dt
import io
import json
import os
import pathlib
import time
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent
ID_FILE = ROOT / "data" / "historical_ended_339_nhia_ids.csv"
OUTDIR = ROOT / "nhia_339_fresh_audit"
URL = "https://info.nhi.gov.tw/api/iode0000s01/Dataset?rId=A21030000I-D2100G-001"
LOOKUP = "https://info.nhi.gov.tw/INAE1000/INAE1000HospDetail?id="

def download():
    errors = []
    for attempt in range(3):
        try:
            req = urllib.request.Request(URL, headers={
                "User-Agent": "NavigoThesisReadOnlyQA/1.0",
                "Accept": "text/csv,text/plain,*/*",
            })
            with urllib.request.urlopen(req, timeout=90) as res:
                raw = res.read(30_000_000)
                ct = res.headers.get("Content-Type", "")
            if len(raw) < 100_000:
                raise ValueError("Official download unexpectedly short: %s bytes" % len(raw))
            for enc in ("utf-8-sig", "utf-8", "cp950"):
                try:
                    return raw.decode(enc), enc, ct
                except UnicodeDecodeError:
                    pass
            raise UnicodeError("Cannot decode official CSV")
        except Exception as exc:
            errors.append(str(exc))
            if attempt < 2:
                time.sleep(3 * (attempt+1))
    raise RuntimeError("Failed official source download, no status inferred: " + " / ".join(errors))

def main():
    ids = list(csv.DictReader(ID_FILE.open(encoding="utf-8-sig", newline="")))
    wanted = [r["historical_nhia_id"] for r in ids]
    assert len(wanted) == len(set(wanted)) == 339, "Historical ID list changed unexpectedly"
    raw, enc, ct = download()
    reader = csv.DictReader(io.StringIO(raw, newline=""))
    fieldnames = reader.fieldnames or []
    id_key = next((k for k in fieldnames if k.strip().lstrip("\ufeff") in ("醫事機構代碼", "醫事機構代號")), None)
    if id_key is None:
        raise ValueError("Official data schema unexpected: " + repr(fieldnames))
    name_key = next((k for k in fieldnames if "醫事機構名稱" in k), "")
    address_key = next((k for k in fieldnames if "機構地址" in k or k.strip()=="地址"), "")
    end_key = next((k for k in fieldnames if "終止合約" in k or "歇業日期" in k), "")
    if not end_key:
        raise ValueError("No official end-date field in response: " + repr(fieldnames))
    by_id = {}
    n = 0
    for row in reader:
        n += 1
        code = (row.get(id_key) or "").strip()
        if code in wanted:
            by_id[code] = row
    if n < 30000:
        raise ValueError("Government CSV looks incomplete; n=%d, expected 30k+ records" % n)
    now = dt.date.today().isoformat()
    statuses = []
    counts = {"present_no_end_date":0, "present_end_date":0, "missing_from_current_feed":0}
    for code in wanted:
        row = by_id.get(code)
        if row is None:
            status = "MISSING_FROM_CURRENT_NHIA_MASTER_FEED"
            counts["missing_from_current_feed"] += 1
        elif not (row.get(end_key) or "").strip():
            status = "PRESENT_NO_RECORDED_END_DATE_NEEDS_OPERATING_CONFIRMATION"
            counts["present_no_end_date"] += 1
        else:
            status = "PRESENT_WITH_RECORDED_END_DATE_NOT_PROOF_OF_CLOSURE"
            counts["present_end_date"] += 1
        statuses.append({
            "historical_nhia_id":code,
            "official_feed_status":status,
            "current_official_name":(row.get(name_key) or "") if row else "",
            "current_official_address":(row.get(address_key) or "") if row else "",
            "current_official_end_date":(row.get(end_key) or "") if row else "",
            "official_master_url":URL,
            "nhia_institution_lookup":LOOKUP+code,
            "check_date":now,
            "limit_of_claim":"Not a clinic-operation or Google Maps verification",
        })
    OUTDIR.mkdir(exist_ok=True)
    with (OUTDIR / "latest_nhia_339_status.csv").open("w", encoding="utf-8-sig", newline="") as fd:
        w = csv.DictWriter(fd,fieldnames=list(statuses[0]))
        w.writeheader()
        w.writerows(statuses)
    report = {
        "source":URL,"source_encoding":enc,"content_type":ct,
        "check_date":now,"total_rows_in_current_official_master":n,
        "target_historical_ids":len(wanted),"found_in_current_master":len(by_id),
        "counts":counts,
        "interpretation":"A row with an end date or absent ID is NOT automatically a closed clinic. Google Maps visible listing is NOT verification of current NHIA contract. No backend patient recommendation changed.",
    }
    (OUTDIR/"latest_nhia_339_qa.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(report,ensure_ascii=False))
if __name__=="__main__":
    main()
