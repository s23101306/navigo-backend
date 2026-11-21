# Navigo — Code 00 general outpatient frontend handoff (2026-11-17)

This is a **draft implementation only**, not a deployment notice. It uses the existing Render backend API when the draft PR is merged and deployed. Do not replace TUF's existing UI or remove the doctor-reviewed department matches.

## Ready-to-review Streamlit source (no ZIP download)

A proposed updated `navigo_live.py` is staged at:
`frontend_handoff/code00_7symptoms/navigo_live.py`.

This is based on the user's saved **2026-11-16** `navigo_live.py`, NOT verified to be the latest commit in TUF's private frontend repository. **Compare/diff against TUF's current frontend version before replacing anything**, to avoid losing newer changes.

The source groups result cards on each API page (department matches first, additional Code-00 options next), uses the short backend-provided bilingual label, keeps the original Google Maps/route actions, hides the empty unverified advertised-care panel for supplemental Code-00 cards, and avoids claiming a Code-00 directory candidate matches all selected symptoms. It does not alter `navigo_dashboard_connected.py`, `navigo_evidence.py`, CSS branding, or data collection.

**Testing:** Local isolated UI-contract tests: 4 passed. The backend repository's `test_frontend_handoff_code00.py` checks syntax, expected UI controls, grouping and evidence guardrails via GitHub Actions. These are code/offline tests, **not** proof of live Streamlit deployment.

The frontend repository currently belongs to a different GitHub owner and is not accessible through the connected GitHub integration. The staged copy under this backend repository is only a handoff, not an actual frontend repository commit.

## Display logic (no additional file download needed)

Read `items` from `POST /api/recommendations/query` or the existing GET endpoint as before.

- Regular matching facilities: `result_group == "DEPARTMENT_MATCHES"`
- Supplemental general outpatient facilities: `result_group == "GENERAL_OUTPATIENT_OPTIONS"`

For supplemental cards, show only this concise heading:

- English: **General outpatient consultation available**
- 繁體中文: **提供一般門診診療服務**

Use the returned `general_outpatient_display_label` rather than hardcoding text. Keep the existing `maps_url` for the map/directions button and preserve strict `district`, `facility_type`, and location behavior. Never replace `nhia_registered_specialties` (Code 00 must stay Code 00). Do not label a fallback as a doctor-validated specialty recommendation.

## Scope and safeguards

The additional directory discovery appears for **fever, cough, headache, dizziness, abdominal_pain, nasal_congestion, sore_throat** (seven common concerns). The first five retain their physician-reviewed Family Medicine department matches; **nasal congestion and sore throat retain their physician-reviewed ENT matches**. Code-00 general outpatient facilities appear only as additional directory options, from *current NHIA clinic service items*, and are never relabeled Family Medicine or ENT. No broad fallback is added for skin, dental, pregnancy, other ENT concerns, ophthalmology, or other specialties. Existing exact-ID provider evidence mappings remain independent and unchanged. Employee-only and uncertain/restricted institutions are excluded by backend safeguards.

A mixed query (e.g. `fever,skin_rash`) may show a general outpatient result only for `fever`; inspect `general_outpatient_symptom_ids` and never claim it handles the other selected symptom(s). No new patient diagnoses, treatment assurance, or urgency classification.

## Release sequence

1. Review draft PR #3; make sure Backend QA and current NHIA audit both pass.
2. Arrange frontend repository access or let TUF make these small UI adjustments in its existing Streamlit repository.
3. Only after approval, merge and deploy Render backend.
4. Deploy Streamlit frontend separately; test Fever, Sore Throat, Nasal Congestion and Skin Rash in Nanzi, city-district isolation, bilingual label, verified Maps links, and denied-location fallback on phone and desktop.

The research CSV used to prepare the 353 Code-00 care-focus labels is **not a 353-clinic provider-advertising verification dataset**. Do not automatically display research descriptions labeled as provider-verified.
