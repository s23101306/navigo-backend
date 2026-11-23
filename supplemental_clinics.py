"""Scoped additions to Navigo's ranked outpatient clinic directory (2026-11-23).

Keep the original 2,947 facilities, 3,831 links, 27 physician-reviewed
navigation rules and original NHIA extracts unchanged.

Exactly seven clinic entries have a defensible connection to an existing
Navigo rule: four current NHIA department joins, one ENT public service,
one current general-outpatient listing, and one rehab public service with
user-observed Maps opening status. Their evidence tiers are NOT equivalent:
public service matches are NOT official department registration, and an old
NHIA contract end date is NOT proof of physical closure. No coordinate is
approved for these extras: no invented nearest-first distance or map pin.

Traditional Chinese Medicine, unverified cosmetic dermatology, dialysis
only listings, unsupported Internal Medicine -> Family Medicine assumptions,
and a provider seen as permanently closed on Google Maps are excluded.
"""
from urllib.parse import urlencode

AS_OF = "2026-11-23"

EXTRAS = (
    dict(id="3507050145", name="興禾診所", district="林園區",
         address="高雄市林園區田厝路83號1樓", phone="07-6413399",
         code="01", grade="NHIA_CURRENT_DEPARTMENT",
         service_en="Family Medicine", service_zh="家醫科",
         symptoms=("headache", "dizziness", "cough", "fever", "abdominal_pain"),
         source="https://clinic.iwiki.tw/65518/"),
    dict(id="3707310257", name="欣楠牙醫診所", district="楠梓區",
         address="高雄市楠梓區楠梓路24號1～2樓", phone="07-3522333",
         code="40", grade="NHIA_CURRENT_DEPARTMENT",
         service_en="Dentistry", service_zh="牙科",
         symptoms=("toothache", "bleeding_gums"),
         source="https://clinic.iwiki.tw/68206/"),
    dict(id="3507100042", name="杏明眼科診所", district="鳥松區",
         address="高雄市鳥松區本館路32之8號1樓及2樓", phone="07-3708698",
         code="10", grade="NHIA_CURRENT_DEPARTMENT",
         service_en="Ophthalmology", service_zh="眼科",
         symptoms=("blurry_vision", "eye_redness"),
         source="https://info.nhi.gov.tw/INAE1000/INAE1000HospDetail?id=3507100042"),
    dict(id="3707300564", name="１０１牙醫診所唐松廉", district="左營區",
         address="高雄市左營區埤子頭路19號1、2、3樓", phone="07-5850067",
         code="40", grade="NHIA_CURRENT_DEPARTMENT",
         service_en="Dentistry", service_zh="牙科",
         symptoms=("toothache", "bleeding_gums"),
         source="https://info.nhi.gov.tw/INAE1000/INAE1000HospDetail?id=3707300564"),
    dict(id="3507350668", name="維謙耳鼻喉科診所", district="苓雅區",
         address="高雄市苓雅區英明路199號1樓", phone="07-7276617",
         code="09", grade="PUBLIC_ENT_SERVICE_NOT_NHIA_DEPT_JOIN",
         service_en="ENT consultations (public provider and government listings)",
         service_zh="耳鼻喉科門診（公開院所及衛生局資料）",
         symptoms=("ear_pain", "sore_throat", "nasal_congestion"),
         source="https://ppi.tw/clinic/3507350668"),
    dict(id="3507040069", name="美滿診所", district="美濃區",
         address="高雄市美濃區泰安路247號1樓", phone="07-6810432",
         code="", grade="GENERAL_OUTPATIENT_LISTED_NOT_FAMILY_MEDICINE",
         service_en="General outpatient consultation (not NHIA-listed Family Medicine)",
         service_zh="一般門診診療（非已證實登錄家醫科）",
         symptoms=("headache", "dizziness", "cough", "fever", "abdominal_pain",
                   "sore_throat", "nasal_congestion"),
         source="https://clinic.iwiki.tw/65516/"),
    dict(id="3507321881", name="主恩復健科診所", district="三民區",
         address="高雄市三民區天祥一路199號1-2樓", phone="07-3101090",
         code="14", grade="PUBLIC_REHAB_SERVICE_OLD_NHIA_ID_UNCONFIRMED",
         service_en="Rehabilitation Medicine (public service; old NHI contract not confirmed)",
         service_zh="復健科門診（公開院所資訊；原健保代碼現況未確認）",
         symptoms=("movement_rehabilitation",),
         source="https://psync.com.tw/clinics/3507321881"),
)

SUPPLEMENT_IDS = tuple(x["id"] for x in EXTRAS)
if len(SUPPLEMENT_IDS) != 7 or len(set(SUPPLEMENT_IDS)) != 7:
    raise ValueError("Supplemental clinic count or uniqueness changed")

def candidates(selected, rules, baseline_ids):
    """Only already-reviewed symptom labels; no new symptom->department rules."""
    requested = list(dict.fromkeys(selected))
    result = []
    for clinic in EXTRAS:
        if clinic["id"] in baseline_ids:
            raise ValueError("Supplemental facility duplicates original NHIA directory: " + clinic["id"])
        matching = [sid for sid in requested if sid in clinic["symptoms"]]
        if not matching:
            continue
        official = clinic["grade"] == "NHIA_CURRENT_DEPARTMENT"
        general = clinic["grade"] == "GENERAL_OUTPATIENT_LISTED_NOT_FAMILY_MEDICINE"
        if not general and any(rules[sid]["department_code"] != clinic["code"] for sid in matching):
            raise ValueError("Supplement matches wrong reviewed department for " + clinic["id"])
        if any(sid not in rules for sid in matching):
            raise ValueError("Unknown supplemental symptom")
        maps = "https://www.google.com/maps/search/?" + urlencode(
            {"api": "1", "query": clinic["name"] + " " + clinic["address"]})
        fac = {
            "facility_id": clinic["id"], "name_zh": clinic["name"],
            "name_en": clinic["name"], "official_address_zh": clinic["address"],
            "phone": clinic["phone"], "google_maps_url": maps,
            "coordinates_status": "NOT_VERIFIED", "location_ranking_eligible": "NO",
        }
        result.append({
            "facility": fac,
            "supplemental_entry": clinic,
            "matched_symptom_ids": matching,
            "matched_department_codes": [] if general else [clinic["code"]],
            "provider_matched_symptom_ids": [] if official or general else matching,
            "general_outpatient_symptom_ids": matching if general else [],
            "match_count": len(matching), "distance_km": None,
        })
    return result
