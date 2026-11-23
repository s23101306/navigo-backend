"""Current NHIA contract-date alert regression without changing 2,947 baseline."""
import unittest
import engine
from navigo_api import CURRENT_NHIA_END_DATES, _localize_facility, health

class CurrentNHIAContractAlertTests(unittest.TestCase):
    def test_only_eight_source_ids_flagged(self):
        self.assertEqual(set(CURRENT_NHIA_END_DATES),{
            "1502110064","3502042116","3502054723","3507330675",
            "3702040125","3707280012","3807280032","3807320291"})
        self.assertEqual(len(engine.FACILITIES),2947)
        self.assertEqual(len(engine.LINKS),3831)
        self.assertEqual(len(engine.RULES),27)
    def test_flag_does_not_claim_closed_or_remove_data(self):
        f=engine.FACILITY_INDEX["3502042116"]
        result=_localize_facility(f,"en",[],[])
        self.assertTrue(result["nhia_current_contract_end_reported"])
        self.assertEqual(result["nhia_current_contract_end_date"],"20261031")
        self.assertIn("https://info.nhi.gov.tw/",result["nhia_current_contract_status_source"])
        other=_localize_facility(next(x for x in engine.FACILITIES
                                    if x["facility_id"] not in CURRENT_NHIA_END_DATES),"en",[],[])
        self.assertFalse(other["nhia_current_contract_end_reported"])
        self.assertIsNone(other["nhia_current_contract_end_date"])
        self.assertEqual(health()["facility_count"],2947)

if __name__=="__main__":unittest.main()
