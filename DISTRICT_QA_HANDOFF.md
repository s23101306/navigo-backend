# Navigo district and facility QA — 11 Nov 2026

## Root cause
The frontend's "District (38)" fallback previously gave a reference location for nearest-first ranking,
but the backend never had a district membership filter. Distance from a reference point can include
adjacent districts. **Choosing Nanzi as a location origin did not restrict results to Nanzi.**

## Backend fix
The API now accepts an OPTIONAL `district` in both GET and POST requests.
Use `district: "楠梓區"` (also "Nanzi District" or "Nanzih").
The backend filters by the OFFICIAL CHINESE ADDRESS before counting/pagination;
an origin latitude/longitude remains optional and only affects distance sorting.

```json
{"symptom_ids":["fever"],"district":"楠梓區","facility_type":"clinic","page_size":10}
```

All returned items have `district_zh` and all responses have `selected_district_zh` and
`district_filter_enabled`. Unknown district values get 422 instead of citywide fallback.
If no district is supplied, existing citywide behavior is unchanged.

## REQUIRED Tuf Streamlit frontend handoff
The Streamlit frontend is hosted in a DIFFERENT GitHub repo not accessible for edits in this PR.
To activate the strict filtering in the **visible website**, when user selects a DISTRICT:
- Continue using its approximate reference lat/lon for sorting if location permission is denied.
- ALSO include `"district": selected_district_zh` in the POST JSON sent to
  `/api/recommendations/query`.
- Reset to null when user chooses *All districts*, *Nearby landmark*, *GPS location*, or *No location*,
  unless there is an independent explicit "Only this district" filter.
- Match facility list, map markers, totals, and pagination to the same API response.
- Display "Nanzi District only" only if the response has `district_filter_enabled: true`.
- Never post-filter only the CURRENT page: it causes incorrect totals.
- A district location reference (distance) is not itself a strict jurisdiction constraint.

## Data-audit principles
The registered Family Medicine specialty can be correct even if Maps highlights Orthopedics,
Ophthalmology, skin treatments, or OB/GYN. A facility may list multiple legitimate specialties.
`matched_specialties` denotes why it matched fever; `all_listed_specialties` should be visible
under details. Do not silently rewrite the NHIA source based solely on Google business categories.

Verified examples needing different treatments:
- 益群骨科診所 3507310511: registered Family Medicine + Orthopedics (not simply a wrong Family Medicine record).
  https://kb.commonhealth.com.tw/hospitals/25992.html
- 顏威裕診所 3507310771: registered Family Medicine + Orthopedics.
  https://www.clinics.com.tw/hospital/3507310771
- 張民傑診所 3507110020: registered Family Medicine, but location is 橋頭區, NOT 楠梓區.
  https://kb.commonhealth.com.tw/hospitals/20751.html
- 健安診所 3502040578: recorded Family Medicine in medical listings despite other third-party categories.
  https://kb.commonhealth.com.tw/hospitals/9405.html

**Important:** This PR fixes geography correctness, not the full facility service/current-operation
verification problem. The 2,947 clinics/hospitals require documented official-source/version
checks and a separately versioned manual exceptions list; no automatic specialty reclassification
is performed here. It preserves the two targeted changes already merged on Nov 9.
