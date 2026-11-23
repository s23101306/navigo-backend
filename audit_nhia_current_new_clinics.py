"""Read-only official NHIA Nov-2026 daily reconciliation: CURRENT eligible new clinic IDs.

The source 2,947 Navigo baseline is NOT edited. Fresh records are staged as
supplemental NHIA-registered clinics with explicit provenance for review.
"""
import csv
import datetime as dt
import io
import json
import pathlib
import re
import time
import unicodedata
import urllib.request
from collections import defaultdict

ROOT = pathlib.Path(__file__).resolve().parent
OUT = ROOT / "nhia-current-facility-additions"
MASTER_URL = "https://info.nhi.gov.tw/api/iode0000s01/Dataset?rId=A21030000I-D2100G-001"
DEPT_URL = "https://info.nhi.gov.tw/api/iode0000s01/Dataset?rId=A21030000I-D2100C-001"
OMIT_TERMS = ("醫務室", "員工診所", "職員診所", "員工健康中心", "股份有限公司", "公司附設")
CLINIC_HOSPITAL = {"01","05","06","08","09","11","12","13","14","15","35","37","38","41"}
def download(url):
    for attempt in range(3):
        try:
            req=urllib.request.Request(url,headers={"User-Agent":"NavigoReadOnlyPublicData/1.0","Accept":"text/csv,*/*"})
            with urllib.request.urlopen(req,timeout=90) as res:
                raw=res.read(50_000_000)
            if len(raw)<100_000: raise ValueError("Unusually small CSV")
            for encoding in ("utf-8-sig","utf-8","cp950"):
                try:
                    decoded=raw.decode(encoding)
                    return list(csv.DictReader(io.StringIO(decoded,newline="")))
                except UnicodeDecodeError: pass
            raise UnicodeError("Cannot decode source")
        except Exception:
            if attempt==2: raise
            time.sleep(3*(attempt+1))
def key(row,opts):
    for k in row:
        norm=k.strip().replace("\ufeff","")
        if norm in opts: return k
    raise ValueError("Required column missing. Have "+repr(list(row)))
def addr(s):
    return "".join(unicodedata.normalize("NFKC",s or "").split()).replace("台","臺")
def main():
    facilities=list(csv.DictReader((ROOT/"data"/"facilities.csv").open(encoding="utf-8-sig",newline="")))
    base={x["facility_id"] for x in facilities}
    assert len(base)==2947
    rules=list(csv.DictReader((ROOT/"data"/"symptom_department_rules.csv").open(encoding="utf-8-sig",newline="")))
    codes={r["department_code"] for r in rules}
    symptoms_by_code=defaultdict(set)
    for rule in rules: symptoms_by_code[rule["department_code"]].add(rule["symptom_id"])
    official=download(MASTER_URL)
    master_head=official[0]
    id_col=key(master_head,["醫事機構代碼","醫事機構代號"])
    name_col=key(master_head,["醫事機構名稱"])
    address_col=key(master_head,["機構地址"])
    ended_col=key(master_head,["終止合約或歇業日期"])
    kind_col=key(master_head,["醫事機構種類"])
    phone_area_col=key(master_head,["電話區域號碼"])
    phone_col=key(master_head,["電話號碼"])
    depts=download(DEPT_URL)
    dept_head=depts[0]
    did_col=key(dept_head,["醫事機構代碼","醫事機構代號"])
    dep_col=key(dept_head,["診療科別"])
    d_by_id=defaultdict(set)
    for row in depts:
        fid=(row.get(did_col) or "").strip()
        c=(row.get(dep_col) or "").strip().zfill(2)
        if c in codes:d_by_id[fid].add(c)
    today=dt.date.today().isoformat()
    rows=[]
    other_active=[]
    baseline_ended=[]
    counts=defaultdict(int)
    for r in official:
        fid=(r.get(id_col) or "").strip()
        name=(r.get(name_col) or "").strip()
        address=(r.get(address_col) or "").strip()
        ended=(r.get(ended_col) or "").strip()
        kind=(r.get(kind_col) or "").strip()
        if fid in base and ended and ended.isdigit() and len(ended)==8 and ended<=today.replace('-',''):
            baseline_ended.append({'facility_id':fid,'name_zh':name,'address_zh':address,'end_date':ended,'official_source_url':MASTER_URL})
        if "高雄市" not in address and "高雄" not in address:continue
        counts["kaohsiung_master"]+=1
        if kind!="A":continue
        counts["medical_A"]+=1
        if ended:continue
        counts["active_contract_A"]+=1
        if fid in base:continue
        counts["active_A_not_in_baseline"]+=1
        other_active.append({"facility_id":fid,"name_zh":name,"address_zh":address,"record_type":kind,"existing_navigo_department_matches":';'.join(sorted(d_by_id.get(fid,set()))),"end_date":ended})
        if len(fid)!=10 or not fid.isdigit():continue
        if fid[:2] not in CLINIC_HOSPITAL:continue
        if any(x in name for x in OMIT_TERMS):continue
        matched=sorted(d_by_id.get(fid,set()))
        if not matched:continue
        counts["new_active_A_with_27_rule_department"]+=1
        p=(r.get(phone_col) or "").strip()
        area=(r.get(phone_area_col) or "").strip()
        phone=(area+"-"+p) if area and p else p
        matched_symptoms=sorted({s for c in matched for s in symptoms_by_code[c]})
        district_match=re.search(r"高雄市([^\d\s]{1,5}區)",addr(address))
        district=district_match.group(1) if district_match else ""
        rows.append({
            "facility_id":fid,"name_zh":name,"address_zh":address,"district_zh":district,
            "phone":phone,"nhi_department_codes":";".join(matched),
            "supported_symptom_ids":";".join(matched_symptoms),
            "official_master_url":MASTER_URL,"official_departments_url":DEPT_URL,
            "official_extraction_date":today,"review_status":"CURRENT_NHIA_ACTIVE_CONTRACT_AND_REGISTERED_DEPARTMENT_NOT_MAPS_VERIFIED"
        })
    if len(official)<35000 or len(depts)<10000:raise ValueError("Government feed incomplete")
    # Guard against accidentally claiming all open clinics when the source data is stale.
    if counts["new_active_A_with_27_rule_department"]==0:
        raise ValueError("No new eligible medical clinics detected; investigate source schema")
    if len({r["facility_id"] for r in rows})!=len(rows):
        raise ValueError("Duplicate active clinic IDs")
    rows.sort(key=lambda x:(x["district_zh"],x["name_zh"],x["facility_id"]))
    other_active.sort(key=lambda x:x["facility_id"])
    baseline_ended.sort(key=lambda x:x['facility_id'])
    OUT.mkdir(exist_ok=True)
    p=OUT/"nhia_active_clinic_additions_2026-11-23.csv"
    with p.open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    with (OUT/'nhia_baseline_current_expired_contract_ids.csv').open('w',encoding='utf-8-sig',newline='') as fd:
        w=csv.DictWriter(fd,fieldnames=list(baseline_ended[0]) if baseline_ended else ['facility_id','name_zh','address_zh','end_date','official_source_url']);w.writeheader();w.writerows(baseline_ended)
    with (OUT/'nhia_all_14_active_outside_baseline.csv').open('w',encoding='utf-8-sig',newline='') as fd:
        w=csv.DictWriter(fd,fieldnames=list(other_active[0]));w.writeheader();w.writerows(other_active)
    summary={"date":today,"master_rows":len(official),"department_rows":len(depts),
        "navigo_base":len(base),"new_eligible":len(rows),"categories":dict(counts),
        "sample":rows[:12],"all_14_active_unmatched":other_active,"old_baseline_now_ended":baseline_ended,
        "interpretation":"Supplemental active NHIA contract and department match; not proof of live openings, provider consultations, insurance eligibility for student, or actual availability; no base file altered"}
    (OUT/"summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(summary,ensure_ascii=False))
if __name__=="__main__":main()
