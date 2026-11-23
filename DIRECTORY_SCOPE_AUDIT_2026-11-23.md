# Navigo NHIA facility scope audit — 23 November 2026

This file documents a **historical October 2026 snapshot**, not a current census or a live contract-status check.

## Source-based reconciliation (no production dataset rewrite)

- Kaohsiung facility master: **4,484** unique NHIA institution IDs.
- Department-linked facility directory retained by Navigo: **2,947** unique institutions and **3,831** unique facility/department relationships; **27** predefined symptom mappings remain unchanged.
- Facility IDs absent from the department join: **1,537** total.
  - **1,006** category B pharmacies
  - **128** category C nursing facilities
  - **36** category D laboratory/related facilities
  - **26** category E rehabilitation/related institutions
  - **339** category A medical institutions with historical contract/end dates before 2026-11-23
  - **2** category A medical institutions without a recorded end date but without a matching department row
- The latter two real facilities are:
  - `3507350668` 維謙耳鼻喉科診所 — municipal records support an ENT service identity, **but not a recovered NHIA department code in the source join**.
  - `3507040069` 美滿診所 — outpatient service references exist, **but no source-supported NHIA department code was established in the audited join**.

The 339 historical end dates must **not** be represented as proof of permanent business closure. Neither missing department records nor public service listings establish real-time eligibility or an official department code.

## Implementation decision

1. Preserve `data/facilities.csv` (2,947), `data/facility_departments.csv` (3,831), and the **27 physician-reviewed symptom rules** unchanged.
2. Do not auto-route these two unmatched clinics to symptoms without a verified official department row or a separately justified, manually reviewed service-matching policy.
3. Do not import pharmacies, nursing facilities, laboratories, or other out-of-scope institutions into the outpatient clinic/hospital recommendation engine.
4. Keep the user-visible directory-coverage notice short, bilingual, and precise: it is a snapshot-backed directory, not an exhaustive live list.
5. For new department records, reconcile the current official NHIA datasets by exact **10-character medical institution code**, preserve source code, provider identity, audit date, and associated evidence; rerun regression tests before altering production.

## Additional discrepancy

A prior 2,950-facility extract included three institutions with recorded historical end dates:
- `1502041108` 長春醫院 — 2026-09-30
- `3542012085` 陳皮膚科診所 — 2026-09-30
- `3807330251` 天鴻中醫診所 — 2026-10-07

Their exclusion explains the historical 2,950-versus-2,947 count discrepancy. Do not label them currently closed without a separate live-status check.

## Source evidence (as of audit date)

- NHIA facility/department open dataset: https://data.gov.tw/dataset/168344
- Government record for 維謙耳鼻喉科診所: https://orgws.kcg.gov.tw/001/KcgOrgUploadFiles/463/relfile/77876/479387/03df9bf2-555a-4501-ae75-a18d24761526.pdf
- Clinic-service secondary reference for 美滿診所: https://www.medi-rank.com/clinics/20498-%E7%BE%8E%E6%BB%BF%E8%A8%BA%E6%89%80

The line-by-line audit CSV and workbook were generated separately for the research team. This note contains only the validated summary and retains no personal patient information.

## Change boundary

This audit changes **no clinic recommendations, rule mappings, Google Maps links, geolocation logic, or live facility registry rows**. Patient-facing data notices have been corrected separately in the API and the Streamlit result-card component.

## November 23 current NHIA batch verification — all 339 historical IDs

The read-only GitHub Actions audit [run 45102288299](https://github.com/s23101306/navigo-backend/actions/runs/45102288299) successfully downloaded and parsed **37,385** nationwide NHIA facility master rows using the official CSV URL. **All 339** previously unmatched medical institutions with historical end dates were still present in that feed, and **all 339 continued to show their old end dates unchanged**; zero had a blank end-date field under their **original IDs**.

**This does not show that 339 physical clinic businesses are closed.** New legal operators and institution codes, independent self-pay businesses, or old Maps listings may coexist. The complete status CSV and QA report are available in the GitHub Actions workflow artifact.

Cross-checking the 339 old ID/address/name/telephone records against the retained 2,947-directory snapshot identified **27** same normalized-address records, **40** same-name records, and **61** same-phone records. Altogether **83 historical IDs** have at least one related active-directory identity clue; the matches are leads rather than proof of continuity. These 83 are not automatically added as old-ID records.

**Specific public evidence:**
- `3542012085` 陳皮膚科診所: [first-party closure announcement](https://www.chenskin.com/) gives last consultations 2026-09-30 and closure from 2026-10-01. Do not recommend this historical record.
- `1502041108` 長春醫院: [publicly mirrored cessation announcement](https://www.findhealthclinics.org/TW/Kaohsiung/289183004830561/%E9%95%B7%E6%98%A5%E9%86%AB%E9%99%A2) says operations ceased from 2026-09-30; no new active NHI status under this old ID.
- `0102070020` former 大同醫院 operator: [CNA documented](https://www.cna.com.tw/news/aloc/202410180387.aspx) the 2025 operator transition; current hospital ID `0107340027` is already in the retained 2,947 records.
- `3807330251` 天鴻中醫診所: a Google Maps same-name listing appeared at a **different address** from the historical NHIA source. Do not interpret same name alone as the old institution remaining operational.
- `3507360771` former 沐尚耳鼻喉科診所: the retained `3507360842` 沐任耳鼻喉科診所 shares the normalized original address; public listings corroborate the new name/ID. Do not claim identical legal status without more evidence.

**Production outcome:** Preserve the baseline 2,947 facilities, 3,831 source department relationships and 27 physician-reviewed navigation rules. No historical expired contract code is newly inserted into public recommendation matches. Google Maps lookups are useful *leads* but cannot override direct provider closure announcements, institution identity codes, or official department records.
