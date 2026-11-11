/* Navigo public pilot API client — safe for Vite/React and plain JS.
   VITE_NAVIGO_API_BASE_URL must be the exact deployed HTTPS Render backend URL.
   Vite env vars are public; put ONLY a nonsecret API base URL in this variable.
*/
const API_BASE = (import.meta.env.VITE_NAVIGO_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/$/, "");

export function requestStudentLocation() {
  return new Promise((resolve, reject) => {
    if (!navigator.geolocation) {
      reject(new Error("Location is not available on this device"));
      return;
    }
    // Trigger only when student explicitly clicks "Use my location".
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => resolve({
        // ~100 m resolution; enough for approximate neighborhood ordering,
        // and avoids sending more precise coordinates than this pilot requires.
        origin_latitude: Number(coords.latitude.toFixed(3)),
        origin_longitude: Number(coords.longitude.toFixed(3)),
      }),
      reject,
      { enableHighAccuracy: false, timeout: 10000, maximumAge: 300000 }
    );
  });
}

export async function getNavigoSymptoms(lang = "en") {
  const r = await fetch(`${API_BASE}/api/symptoms?lang=${encodeURIComponent(lang)}`, {
    cache: "no-store", referrerPolicy: "no-referrer"
  });
  if (!r.ok) throw new Error(`Symptom request failed: ${r.status}`);
  return (await r.json()).items;
}

export async function getNavigoRecommendations({
  symptomIds, lang = "en", origin = null, district = null, page = 1, pageSize = 25, search = ""
}) {
  if (!Array.isArray(symptomIds) || !symptomIds.length) {
    throw new Error("Choose at least one symptom.");
  }
  const r = await fetch(`${API_BASE}/api/recommendations/query`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    credentials: "omit",
    cache: "no-store",
    referrerPolicy: "no-referrer",
    body: JSON.stringify({
      symptom_ids: symptomIds,
      lang,
      search,
      ...(district ? { district } : {}),
      page,
      page_size: pageSize,
      ...(origin ? origin : {})
    })
  });
  if (!r.ok) throw new Error(`Recommendation request failed: ${r.status}`);
  return r.json();
}
