import math
import unittest

from engine import (
    FACILITIES, DEPARTMENTS, LINKS, RULES, FACILITY_INDEX, DEPT_INDEX,
    COORDINATE_ELIGIBLE_FACILITY_COUNT, COORDINATE_UNAVAILABLE_FACILITY_COUNT,
    get_facility_coordinates, haversine_km, recommend, recommend_multiple,
)


class NavigoDataTests(unittest.TestCase):
    def test_counts_and_unique_ids(self):
        self.assertEqual(len(FACILITIES), 2947)
        self.assertEqual(len(FACILITY_INDEX), len(FACILITIES))
        self.assertEqual(len(LINKS), 3831)
        self.assertEqual(len(DEPARTMENTS), 38)
        self.assertEqual(len(RULES), 27)

    def test_foreign_keys_and_unique_relationships(self):
        pairs = {(x["facility_id"], x["department_code"]) for x in LINKS}
        self.assertEqual(len(pairs), len(LINKS))
        for fid, dep in pairs:
            self.assertIn(fid, FACILITY_INDEX)
            self.assertIn(dep, DEPT_INDEX)

    def test_rules_join_to_real_facilities(self):
        for rule in RULES:
            self.assertIn(rule["department_code"], DEPT_INDEX)
            actual_rule, rows, count = recommend(rule["symptom_id"], limit=3000)
            self.assertGreater(count, 0, rule["symptom_id"])
            self.assertEqual(count, len(rows))
            self.assertEqual(actual_rule["symptom_id"], rule["symptom_id"])

    def test_maps_link_presence(self):
        for facility in FACILITIES:
            self.assertTrue(facility["google_maps_url"].startswith("https://"))

    def test_coordinate_staging_counts_and_flags(self):
        self.assertEqual(COORDINATE_ELIGIBLE_FACILITY_COUNT, 2697)
        self.assertEqual(COORDINATE_UNAVAILABLE_FACILITY_COUNT, 250)
        for facility in FACILITIES:
            coords = get_facility_coordinates(facility)
            if facility["location_ranking_eligible"] == "YES":
                self.assertIsNotNone(coords)
                self.assertEqual(facility["coordinates_status"], "ADDRESS_MATCHED_BUILDING_CANDIDATE")
                self.assertEqual(facility.get("physical_entrance_verified", "NO"), "NO")
            else:
                self.assertIsNone(coords)

    def test_only_pinay_uses_app_dermatology_override(self):
        from engine import DEPT_FACILITIES, FACILITY_DEPT_CODES
        pinay = "3507310235"
        self.assertIn(pinay, DEPT_FACILITIES["11"])
        self.assertNotIn(pinay, DEPT_FACILITIES["01"])
        self.assertEqual(FACILITY_DEPT_CODES[pinay], {"11"})
        self.assertEqual(
            [r for r in LINKS if r["facility_id"] == pinay],
            [{"facility_id": pinay, "department_code": "11", "department_name_zh": "皮膚科"}],
        )

    def test_hsing_tang_registered_pediatrics_not_internal_medicine(self):
        # Audit: official NHIA extract 2026-10-07 (institution 3507350864)
        # and Nov-2026 NHIA-derived listings both say 04 Pediatrics.
        # Advertised cardiology/metabolism services are NOT registry codes.
        from engine import FACILITY_DEPT_CODES, DEPT_FACILITIES
        fid = "3507350864"
        self.assertIn(fid, FACILITY_INDEX)
        self.assertEqual(FACILITY_DEPT_CODES[fid], {"04"})
        self.assertIn(fid, DEPT_FACILITIES["04"])
        self.assertNotIn(fid, DEPT_FACILITIES["02"])
        self.assertEqual(
            [r for r in LINKS if r["facility_id"] == fid],
            [{"facility_id": fid, "department_code": "04", "department_name_zh": "兒科"}],
        )
        from navigo_api import _localize_facility
        detail = _localize_facility(FACILITY_INDEX[fid], "en", [], [])
        self.assertEqual([x["department_code"] for x in detail["all_listed_specialties"]], ["04"])
        self.assertEqual(len(detail["provider_advertised_services"]), 5)
        self.assertEqual(detail["provider_clinical_focus"]["name_en"], "Internal Medicine & Metabolic Care")
        self.assertEqual(detail["provider_website_url"], "https://www.jennliang-hsingtang-clinic.com/team")
        self.assertEqual(
            detail["provider_clinical_focus"]["evidence_type"],
            "PROVIDER_WEBSITE_ADVERTISED_NOT_NHIA_REGISTERED",
        )
        self.assertIn("provider-published services", detail["provider_services_notice"].lower())
        self.assertEqual(detail["provider_services_review_date"], "2026-11-16")
        # Clinic-advertised care is NOT an extra NHIA-listed specialty or routing code.
        self.assertEqual([x["department_code"] for x in detail["all_listed_specialties"]], ["04"])

    def test_pinay_registered_specialty_is_distinguished_from_manual_navigo_category(self):
        from navigo_api import _localize_facility
        fid = "3507310235"
        detail = _localize_facility(FACILITY_INDEX[fid], "en", [], [])
        self.assertEqual([x["department_code"] for x in detail["all_listed_specialties"]], ["11"])
        self.assertEqual([x["department_code"] for x in detail["nhia_registered_specialties"]], ["01"])
        self.assertEqual(detail["specialty_evidence_level"],
                         "NAVIGO_MANUAL_CATEGORY_OVERRIDE_NOT_NHIA_REGISTERED_SPECIALTY")

    def test_employee_office_not_in_public_recommendations(self):
        from engine import DEPT_FACILITIES
        self.assertIn("3402040512", FACILITY_INDEX)  # source data preserved
        self.assertTrue(all("3402040512" not in ids for ids in DEPT_FACILITIES.values()))

    def test_haversine_distance(self):
        self.assertAlmostEqual(haversine_km(22.0, 120.0, 22.0, 120.0), 0.0, places=8)
        # One degree of latitude is approximately 111.2 km.
        self.assertAlmostEqual(haversine_km(0.0, 0.0, 1.0, 0.0), 111.195, delta=0.2)

    def test_distance_ordering_with_origin(self):
        acne_facility = next(
            FACILITY_INDEX[fid]
            for fid in sorted(__import__("engine").DEPT_FACILITIES[
                next(rule["department_code"] for rule in RULES if rule["symptom_id"] == "acne")
            ])
            if get_facility_coordinates(FACILITY_INDEX[fid]) is not None
        )
        origin = get_facility_coordinates(acne_facility)
        _, rows, total = recommend_multiple(
            ["acne"], origin_latitude=origin[0], origin_longitude=origin[1]
        )
        self.assertEqual(total, len(rows))
        distances = [row["distance_km"] for row in rows if row["distance_km"] is not None]
        self.assertTrue(distances)
        self.assertEqual(distances, sorted(distances))
        self.assertAlmostEqual(rows[0]["distance_km"], 0.0, places=6)
        self.assertEqual(rows[0]["facility"]["facility_id"], acne_facility["facility_id"])

    def test_unlocated_facilities_stay_in_results_but_sort_last(self):
        # Choose a real symptom and use a Kaohsiung origin.
        _, rows, total = recommend_multiple(
            ["acne"], origin_latitude=22.627, origin_longitude=120.301
        )
        self.assertEqual(total, len(rows))
        first_unlocated = next(
            (i for i, row in enumerate(rows) if row["distance_km"] is None), None
        )
        if first_unlocated is not None:
            self.assertTrue(all(row["distance_km"] is not None for row in rows[:first_unlocated]))
            self.assertTrue(all(row["distance_km"] is None for row in rows[first_unlocated:]))

    def test_origin_pair_required_and_validated(self):
        with self.assertRaises(ValueError):
            recommend_multiple(["acne"], origin_latitude=22.6)
        with self.assertRaises(ValueError):
            recommend_multiple(["acne"], origin_latitude=91, origin_longitude=120.3)

    def test_filter_and_limit(self):
        rule = RULES[0]
        _, rows, total = recommend(rule["symptom_id"], limit=1)
        self.assertEqual(len(rows), min(total, 1))
        _, rows, total = recommend(rule["symptom_id"], search_text="NONEXISTENT_87493")
        self.assertEqual((rows, total), ([], 0))


if __name__ == "__main__":
    unittest.main()
