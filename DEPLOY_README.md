# Navigo — small, opt-in student research pilot

This package is a **cloud-deployable copy of the existing v11 backend**, with the four
original endpoints intact and one optional POST endpoint intended for real students.
It does NOT include Tuf's actual frontend, a deployed server, or an account.

## Why two separate websites?
- **Backend:** Render runs this FastAPI code, with 2,947 public-directory facilities
  and 2,697 TGOS-matched building-address coordinate candidates loaded from CSV.
- **Frontend:** Tuf's existing website should be deployed to Vercel (if React/Vite)
  or its appropriate host. Students open the frontend's HTTPS URL on their phones.
- No student needs Tailscale, Python, SQL Server or a laptop running the API.
- No live SQL Server connection or TGOS API key is required by this package.

## A. Test locally in Windows PowerShell
Open a PowerShell window inside the extracted folder:

```powershell
py -m pip install -r requirements-test.txt
py -m pytest -q
py -m uvicorn navigo_api:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000/docs and try POST `/api/recommendations/query`:

```json
{
  "symptom_ids": ["skin_rash", "acne"],
  "lang": "en",
  "page": 1,
  "page_size": 5,
  "origin_latitude": 22.654924,
  "origin_longitude": 120.291698
}
```

Those coordinates are a **demo origin**, not your current location.

## B. Put backend on GitHub
Create a **separate backend repository**. Upload the files in this ZIP to its root.
Do NOT commit passwords, SQL backup, TGOS keys, `.env`, private user data,
or original raw patient responses. The four CSV files under `data/` are required.
The directory should contain `navigo_api.py`, `engine.py`, `requirements.txt`,
`render.yaml`, and `data/`.

## C. Deploy on Render
1. Sign in to https://dashboard.render.com and connect GitHub.
2. Create **New -> Web Service** from the backend repository (or import `render.yaml`
   as a Blueprint).
3. Runtime: Python. Build command: `pip install -r requirements.txt`.
4. Start command: `uvicorn navigo_api:app --host 0.0.0.0 --port $PORT --no-access-log`.
5. Health check path: `/api/health`.
6. Once the HTTPS URL exists, check `https://<your-backend>.onrender.com/api/health`.
7. Add environment variable `NAVIGO_DISABLE_DOCS=1` for a public pilot.
8. Set `NAVIGO_CORS_ORIGINS=https://<TUF-FRONTEND-DOMAIN>` with no trailing slash.
   If frontend has multiple known domains, separate them with commas.
9. Keep the origin exact: an API's CORS setting controls which browser
   origins can read it; **CORS is not authentication**.

Render's free service options and cold starts may change; verify the selected plan
and consider a suitable paid option for reliability if actual test participants
must access Navigo at set times.

## D. Connect Tuf's actual frontend
If Tuf's frontend is Vite/React, add `frontend_handoff/navigoClient.js` to `src/`.
In the Vercel project **Environment Variables**, set:

`VITE_NAVIGO_API_BASE_URL=https://<your-backend>.onrender.com`

Rebuild/redeploy the Vite frontend after changing this variable.
If Tuf is using Next.js, adjust env variable syntax to `NEXT_PUBLIC_...`;
**do not copy the Vite-only file as-is**.

Wire the existing symptom multi-select control to `getNavigoRecommendations`,
using the selected IDs from `getNavigoSymptoms`. For 'Use my location',
call `requestStudentLocation()` **only after an explicit tap/click**; if declined,
send `origin: null` and show results without distance. Do not invent/map precise
entrance pins from TGOS building points. `maps_url` may be just a Google Maps
search requiring the student to select the correct listing.

## E. Pilot checks before students can use it
- Frontend and API must both be HTTPS for real devices.
- Test on a phone on mobile data (not only developer Wi-Fi) and with location
  granted, denied, and unavailable.
- Clearly say this is **research navigation only**, with unreviewed
  symptom-to-department rules, not diagnosis, severity assessment, or triage.
- Include Taiwan emergency service guidance (119 for emergencies), but do NOT
  implement automated severity or urgency classification.
- Check obvious mismatches (e.g. an ENT-only facility under dermatology).
- Review provisional English clinic names and verify displayed Google Maps links.
- Get instructor/research-ethics approval and participant consent if collecting
  study responses. Do not collect medical histories or exact GPS coordinates
  unless essential, explicitly consented to, and safeguarded.
- Coordinate match is an **address-level building estimate**, not an exact
  patient entrance; distances are **straight line**, not routes.
- This version stores no student account, request history, coordinates, or symptoms;
  hosting providers may maintain server/network logs, and third-party maps have
  their own privacy policies. No such logs are controlled by this code.
- Use HTTPS and a deployment access gate for closed pilots; an exposed public
  read-only API is not authenticated or rate limited by this code.

## F. API endpoints
- GET `/api/health`
- GET `/api/symptoms?lang=en`
- GET `/api/departments?lang=en`
- GET `/api/recommendations?....` (legacy Swagger/testing; private values in URL)
- **POST `/api/recommendations/query`** (preferred for live student requests)

POST sample with no location:

```json
{"symptom_ids": ["acne"], "lang": "en"}
```

POST sample with approximate location:

```json
{"symptom_ids": ["acne"], "lang": "en", "origin_latitude": 22.655, "origin_longitude": 120.292}
```

Legacy GET remains functional for Ken's existing Swagger tests.
