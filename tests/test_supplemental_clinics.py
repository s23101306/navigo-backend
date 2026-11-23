"""Regression tests for seven integrated, evidence-linked non-TCM clinics."""
import unittest
import engine
import navigo_api
import supplemental_clinics
from district_filter import registered_district


class SupplementalClinicsTests(unittest.TestCase):
    def test_unique_and_outside_baseline(self):
        self.assertEqual(len(supplemental_clinics.EXTRAS), 7)
        self.assertEqual(len(set(supplemental_clinics.SUPPLEMENT_IDS)), 7)
        self.assertFalse(set(supplemental_clinics.SUPPLEMENT_IDS) & set(engine.FACILITY_INDEX))
        self.assertEqual(len(engine.FACILITIES), 2947)
        self.assertEqual(len(engine.RULES), 27)
        self.assertNotIn("3507301763", supplemental_clinics.SUPPLEMENT_IDS) # Maps permanently closed
        for clinic in supplemental_clinics.EXTRAS:
            self.assertNotIn("中醫", clinic["name"])
            self.assertTrue(clinic["source"].startswith("https://"))
            self.assertRegex(clinic["id"], r"^\d{10}$")
            for symptom in clinic["symptoms"]:
                self.assertIn(symptom, engine.SYMPTOMS)

    def test_category_and_district_strict(self):
        checks = [
            ("fever", "林園區", "3507050145"),
            ("toothache", "楠梓區", "3707310257"),
            ("toothache", "左營區", "3707300564"),
            ("eye_redness", "鳥松區", "3507100042"),
            ("sore_throat", "苓雅區", "3507350668"),
            ("sore_throat", "美濃區", "3507040069"),
            ("movement_rehabilitation", "三民區", "3507321881"),
        ]
        for symptom, district, fid in checks:
            with self.subTest(fid=fid):
                r = navigo_api.recommendations(
                    symptoms=symptom, lang="en", search="",
                    district=district, facility_type="clinic",
                    page=1, page_size=100,
                    origin_latitude=None, origin_longitude=None)
                results = [x["facility_id"] for x in r["items"]]
                self.assertIn(fid, results)
                self.assertTrue(r["district_filter_enabled"])
                self.assertTrue(all(x["district_zh"] == district for x in r["items"]))
                self.assertTrue(all(x["facility_type"] == "clinic" for x in r["items"]))

    def test_new_clinics_use_normal_card_contract(self):
        matches = supplemental_clinics.candidates(
            ["fever","sore_throat"], engine.SYMPTOMS, engine.FACILITY_INDEX)
        self.assertEqual({x["facility"]["facility_id"] for x in matches},
                         {"3507050145","3507040069","3507350668"})
        for row in matches:
            card = navigo_api._localize_supplemental(row, "en")
            self.assertIsInstance(card["all_listed_specialties"], list)
            self.assertIsInstance(card["matched_symptom_ids"], list)
            self.assertIsInstance(card["matched_department_codes"], list)
            self.assertEqual(card["facility_type"], "clinic")
            self.assertFalse(card["distance_ranking_eligible"])
            self.assertIsNone(card["distance_km"])
            self.assertEqual(card["district_zh"], registered_district(row["facility"]))
            self.assertTrue(card["maps_url"].startswith("https://"))
        general = next(row for row in matches
                       if row["facility"]["facility_id"] == "3507040069")
        card = navigo_api._localize_supplemental(general, "en")
        self.assertEqual(card["result_group"], "GENERAL_OUTPATIENT_OPTIONS")
        self.assertEqual(card["all_listed_specialties"], [])
        self.assertEqual(card["matched_department_codes"], [])

    def test_pagination_and_nearest_first_without_invented_coordinates(self):
        r = navigo_api.recommendations(
            symptoms="fever", lang="en", search="", district=None,
            facility_type="all", page=1, page_size=100,
            origin_latitude=22.6, origin_longitude=120.3)
        self.assertEqual(r["ranking_method"],
                         "straight_line_distance_ascending_then_symptom_coverage")
        distances = [f["distance_km"] for f in r["items"] if f["distance_km"] is not None]
        self.assertEqual(distances, sorted(distances))
        self.assertEqual(len(r["items"]), min(r["total"], 100))


if __name__ == "__main__":
    unittest.main()
