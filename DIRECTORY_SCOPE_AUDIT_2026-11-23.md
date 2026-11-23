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
