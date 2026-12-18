import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))
import sam  # noqa: E402

TODAY = date(2026, 12, 18)


def row(**kw):
    base = {"NoticeId": "abc123", "Title": "Replace Windows Bldg 4", "Sol#": "36C1",
            "Department/Ind.Agency": "VA", "Sub-Tier": "VHA", "PostedDate": "2026-12-01 09:00:00",
            "Type": "Solicitation", "ResponseDeadLine": "2027-01-15T14:00:00-06:00",
            "NaicsCode": "238150", "ClassificationCode": "Y1AA", "PopCity": "Saint Cloud",
            "PopState": "MN", "PopZip": "56303", "Active": "Yes", "Award$": "",
            "Awardee": "", "SetASide": "Total Small Business", "Description": "Windows.",
            "Link": "https://sam.gov/workspace/contract/opp/abc123/view",
            "PopStreetAddress": "", "City": "SAINT CLOUD", "State": "MN"}
    base.update(kw)
    return base


class SamTest(unittest.TestCase):
    def test_open_solicitation_is_bidding_with_direct_link(self):
        [r] = sam.select_records([row()], TODAY)
        self.assertEqual(r["stage"], "bidding")
        self.assertEqual(r["bid_url"], "https://sam.gov/opp/abc123/view")
        self.assertEqual(r["source"], "SAM.gov (federal MN + 200 mi)")
        self.assertIn("sam.gov", r["trades"])
        self.assertIn("windows", r["trades"])
        self.assertIsNone(r["value"])  # never invented
        self.assertEqual(r["closing_date"], "2027-01-15")

    def test_amendments_collapse_to_latest(self):
        rows = [row(NoticeId="old", PostedDate="2026-11-01 09:00:00"),
                row(NoticeId="new", PostedDate="2026-12-10 09:00:00")]
        [r] = sam.select_records(rows, TODAY)
        self.assertIn("new", r["bid_url"])

    def test_award_value_published_and_post_bid(self):
        [r] = sam.select_records([row(Type="Award Notice", ResponseDeadLine="",
                                       **{"Award$": "4242500.00", "Awardee": "ACME"})], TODAY)
        self.assertEqual((r["stage"], r["value"]), ("post-bid", 4242500.0))

    def test_filters_out_far_non_construction_stale_cancelled(self):
        rows = [row(PopState="WI", PopCity="Milwaukee"),  # >200 mi
                row(PopState="ND", PopCity="Minot"),      # >200 mi
                row(NaicsCode="621111", ClassificationCode="Q522"),
                row(PostedDate="2022-08-10 09:00:00"),
                row(Title="SOLICITATION CANCELLED: Replace Windows Bldg 4"),
                row(ResponseDeadLine="2025-08-27T16:00:00-05:00")]
        self.assertEqual(sam.select_records(rows, TODAY), [])

    def test_neighbour_state_within_200mi_labelled(self):
        [r] = sam.select_records([row(PopState="WI", PopCity="Tomah",
                                      City="TOMAH", State="WI")], TODAY)
        self.assertEqual(r["city"], "Tomah, WI")
        self.assertEqual(r["state"], "WI")
        self.assertTrue(140 < r["distance_mi"] < 165)
        self.assertIn("wi", r["trades"])

    def test_cleaning_light_duty(self):
        rows = [row(Title="Custodial Services - Federal Building",
                    NaicsCode="561720", ClassificationCode="S201"),
                row(NoticeId="x2", Title="Light Duty Cleaner Services",
                    NaicsCode="", ClassificationCode=""),
                row(NoticeId="x3", Title="Sewer Cleaning and Televising",
                    NaicsCode="", ClassificationCode="")]
        recs = sam.select_records(rows, TODAY)
        self.assertEqual(len(recs), 2)
        for r in recs:
            self.assertIn("cleaning", r["trades"])
            self.assertIn("light-duty-cleaner", r["trades"])
            self.assertIn("janitorial", r["trades"])

    def test_closed_and_award_windows_labelled_post_bid(self):
        closed = row(ResponseDeadLine="2026-08-01T14:00:00-05:00")
        award = row(NoticeId="a1", Title="Roof Award", Type="Award Notice",
                    ResponseDeadLine="", PostedDate="2025-06-01 09:00:00",
                    **{"Award$": "1000", "AwardDate": "2025-06-01"})
        recs = sam.select_records([closed, award], TODAY)
        self.assertEqual([r["status"] for r in recs], ["closed", "award"])
        self.assertTrue(all(r["stage"] == "post-bid" for r in recs))

    def test_open_sorts_first(self):
        rows = [row(NoticeId="c", Title="Closed Roof",
                    ResponseDeadLine="2026-12-01T14:00:00-06:00"),
                row(NoticeId="o", Title="Open Roof")]
        self.assertEqual(sam.select_records(rows, TODAY)[0]["status"], "open")

    def test_sources_sought_is_planning_and_city_fallback(self):
        [r] = sam.select_records([row(Type="Sources Sought", PopCity="", City="LITTLE FALLS",
                                       NaicsCode="", Title="MN MATOC 28")], TODAY)
        self.assertEqual((r["stage"], r["city"]), ("planning", "Little Falls"))


if __name__ == "__main__":
    unittest.main()
