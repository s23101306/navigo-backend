"""Regression guard for November 2026 NHIA facility-directory reconciliation.

These tests deliberately do not use the 1,537 unmatched records as new
symptom-matching candidates. A provider registry record alone does not
establish a medical department or real-time patient eligibility.
"""
import unittest

import engine
from navigo_api import DATA_NOTICE, health


class DirectoryScopeAuditTests(unittest.TestCase):
    def test_retained_snapshot_and_rules_unchanged(self):
        self.assertEqual(len(engine.FACILITIES), 2947)
        self.assertEqual(len(engine.FACILITY_INDEX), 2947)
        self.assertEqual(len(engine.LINKS), 3831)
        self.assertEqual(len(engine.RULES), 27)

    def test_unmatched_clinics_not_silently_routed(self):
        unmatched = {"3507350668", "3507040069"}
        self.assertTrue(unmatched.isdisjoint(engine.FACILITY_INDEX))
        for ids in engine.DEPT_FACILITIES.values():
            self.assertTrue(unmatched.isdisjoint(ids))

    def test_historical_end_date_records_not_added(self):
        elapsed = {"1502041108", "3542012085", "3807330251"}
        self.assertTrue(elapsed.isdisjoint(engine.FACILITY_INDEX))

    def test_transparent_data_notice_does_not_claim_diagnostic_validation(self):
        notice = DATA_NOTICE.lower()
        self.assertIn("2,947", notice)
        self.assertIn("independently assessed by one physician", notice)
        self.assertIn("not clinical accuracy validation", notice)
        self.assertIn("not every currently operating provider", notice)
        self.assertNotIn("have not been clinically reviewed", notice)

    def test_health_counts_remain_consistent(self):
        result = health()
        self.assertEqual(result["facility_count"], 2947)
        self.assertEqual(result["facility_department_count"], 3831)
        self.assertEqual(result["symptom_rule_count"], 27)


if __name__ == "__main__":
    unittest.main()
