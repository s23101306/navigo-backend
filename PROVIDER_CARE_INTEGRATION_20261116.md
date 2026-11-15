# Navigo — advertised-care pilot integration (2026-11-16)

## Goal and constraints
Retain all 2,947 facility rows, 3,831 facility–department relationships and 27 physician-reviewed individual symptom navigation rules. **Never overwrite the source NHIA CSV with provider claims.** Frontend visual design, bilingual communication card, clinic/hospital type selection, district filtering, maps and map buttons remain.

## Source-linked provider overlay
`data/provider_advertised_care.csv` contains **six first-party provider website records**, keyed by exact 10-character facility ID. A validator rejects duplicate/unknown IDs, employee-only medical offices, missing HTTPS source URLs, mismatched bilingual services and unsupported symptom IDs.

- `3507310477 康仕美診所`: source https://www.healthyskinclinic.com.tw/service_list?tid=1 . Explicitly published skin-care services support a reviewed pilot mapping to `acne`, `skin_rash`, `itchy_skin`. The prior NHIA Family Medicine (`01`) fallback is **suppressed for other symptoms for this exact clinic**, preventing an unsupported Fever listing; this does **not** assert the clinic never sees fever patients. NHIA relationship untouched.
- `3507350864 心糖健康診所`: provider's own care page https://www.jennliang-hsingtang-clinic.com/%E9%97%9C%E6%96%BC%E5%BF%83%E7%B3%96 supports "Internal Medicine & Metabolic Care", diabetes and chronic cardiovascular care; team website identifies exact clinic. The original NHIA department is Pediatrics (04), kept separate. **No new symptom routing** is inferred from diabetes or chronic disease because the 27 rules don't include that symptom.
- Four hospitals have provider website URLs and limited published services/departments; none receives an artificial single main care focus or new symptom routing.

## Current recommendation logic and honesty
- When a facility has a **first-party website plus an explicitly reviewed advertised-symptom match**, it can be included for that symptom and is labeled `PROVIDER_ADVERTISED_SERVICE_MATCH`. Its registered departments stay in `all_listed_specialties`; don't falsely claim the provider specialty is an NHIA registration.
- All other facilities retain the prior **directory-derived match** labeled `NHIA_DIRECTORY_DEPARTMENT_MATCH_NOT_PROVIDER_VERIFIED`. A directory result is not a verified provider treatment/doctor availability claim.
- Listed services and provider focus are bilingual and source-backed. No claims about diagnostic certainty, triage, live hours or appointment availability.
- Employee medical rooms and explicit employee-only clinics are removed from public recommendation indices only; source records are retained.
- Same strict 38-district membership filter before pagination, including Nanzi vs Zuoying/Qiaotou.

## Google Maps and addresses
Use Google Maps listing/navigation when a facility-specific match is established; otherwise use labeled Maps search. **康仕美**: clinic Facebook and Maps show 後昌新路19號; the clinic's website still shows 德民路1017號. Existing NHIA-based Chinese address remains untouched and physical entrance is **not independently verified**. No inferred Place ID.

## Tests and deployment
GitHub Actions backend job compiles code, runs all pytest regressions and offline directory scanner. Local frontend package has passed 62 offline tests. Do not merge/deploy until latest backend workflow succeeds. Then deploy Render first, Tuf's Streamlit code second, and perform live functional checks on phone + desktop. Frontend package: `Navigo_Tuf_Advertised_Care_Integration_2026-11-16.zip` (conversation attachment, not committed here).

## Scope limitations
This is a six-provider source-linked pilot, **not** a claim to have independently verified advertised services for all 2,947. No clinical reviewer has validated a combined-symptom best-department ranking. Do not suppress other 2,941 facilities solely because no provider website was found.
