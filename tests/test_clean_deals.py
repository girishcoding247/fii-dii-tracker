"""Tests for scripts/clean_deals.py. Run with:  python -m unittest discover tests"""
import os
import sys
import unittest

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import clean_deals as C  # noqa: E402

COLS = ["date", "deal_type", "symbol", "company", "investor", "action", "shares", "deal_price", "amount_cr",
        "total_shares", "pct_of_total_shares", "day_volume", "pct_of_day_volume", "delivery_pct",
        "close_price", "close_change_pct", "remarks", "source", "investor_type"]


def deal(date, kind, sym, investor, action, shares, price, company="Test Ltd", pct_vol=""):
    row = dict.fromkeys(COLS, "")
    row.update(date=date, deal_type=kind, symbol=sym, company=company, investor=investor, action=action,
               shares=str(shares), deal_price=str(price), pct_of_day_volume=str(pct_vol))
    return row


MAP = [  # a tiny investor map, as load_investor_map() would return it
    {"pattern": "JUMP TRADING", "investor_type": "Prop/Algo/HFT", "churn": True, "group": ""},
    {"pattern": "NORGES BANK", "investor_type": "FII", "churn": False, "group": ""},
    {"pattern": "DINESH R AGARWAL", "investor_type": "Promoter/PE-VC", "churn": False, "group": "GALLANTT"},
    {"pattern": "SURYALAXMI INFRACON", "investor_type": "Group entity", "churn": False, "group": "GALLANTT"},
]


def run(rows):
    return C.clean(pd.DataFrame(rows), MAP)[0]


class Dedupe(unittest.TestCase):
    def test_same_trade_as_bulk_and_block_is_kept_once(self):
        # The POONAWALLA example: one 5,000,000-share sale reported under both Bulk and Block.
        out = run([deal("2026-12-14", "Bulk", "POONAWALLA", "MAYANK PODDAR", "SELL", 5000000, 505),
                   deal("2026-12-14", "Block", "POONAWALLA", "MAYANK PODDAR", "SELL", 5000000, 505)])
        self.assertEqual(len(out), 1)
        self.assertEqual(out.iloc[0]["reported_as"], "Block+Bulk")

    def test_name_spelling_differences_still_dedupe(self):
        out = run([deal("2026-12-14", "Bulk", "X", "Acme Pvt. Ltd.", "BUY", 100, 10),
                   deal("2026-12-14", "Block", "X", "ACME PRIVATE LIMITED", "BUY", 100, 10)])
        self.assertEqual(len(out), 1)

    def test_different_size_or_price_or_day_is_not_a_duplicate(self):
        out = run([deal("2026-12-14", "Block", "X", "A FUND", "BUY", 100, 10),
                   deal("2026-12-14", "Block", "X", "A FUND", "BUY", 200, 10),
                   deal("2026-12-14", "Block", "X", "A FUND", "BUY", 100, 11),
                   deal("2026-12-15", "Block", "X", "A FUND", "BUY", 100, 10)])
        self.assertEqual(len(out), 4)

    def test_block_deals_lose_pct_of_day_volume(self):
        out = run([deal("2026-12-14", "Block", "X", "A", "BUY", 100, 10, pct_vol=250),
                   deal("2026-12-14", "Bulk", "Y", "B", "BUY", 100, 10, pct_vol=5)]).set_index("symbol")
        self.assertTrue(pd.isna(out.loc["X", "pct_of_day_volume"]))
        self.assertEqual(out.loc["Y", "pct_of_day_volume"], 5)


class Labels(unittest.TestCase):
    def test_types(self):
        cases = {"JUMP TRADING FINANCIAL INDIA PRIVATE LIMITED": "Prop/Algo/HFT",
                 "NORGES BANK ON ACCOUNT OF THE GOVERNMENT PENSION FUND GLOBAL": "FII",
                 "SBI MUTUAL FUND": "MF", "HSBC MUTUAL FUND": "MF",
                 "SBI LIFE INSURANCE COMPANY LIMITED": "Insurance",
                 "MORGAN STANLEY ASIA SINGAPORE PTE": "FII",
                 "RATHOD MANOJ CHHAGANLAL HUF": "Individual/HUF", "PRAJAL BHANDARI": "Individual/HUF",
                 "DIXON TECHNOLOGIES (INDIA) LIMITED": "Other corporate"}
        for name, want in cases.items():
            self.assertEqual(C.classify(name, "", MAP)[0], want, name)

    def test_same_name_always_gets_same_type(self):
        # Norges Bank was FII in one raw row and DII in another; now the label depends only on the name.
        out = run([deal("2026-12-01", "Bulk", "X", "NORGES BANK ON ACCOUNT OF THE GOVERNMENT PENSION FUND GLOBAL", "BUY", 1, 1),
                   deal("2026-12-02", "Bulk", "Y", "Norges Bank On Account Of The Government Pension Fund Global", "BUY", 1, 1)])
        self.assertEqual(set(out["investor_type"]), {"FII"})

    def test_group_company_by_shared_name(self):
        self.assertEqual(C.classify("GALLANTT METAL LIMITED", "Gallantt Ispat Limited", [])[0], "Group entity")


class Churn(unittest.TestCase):
    def test_known_prop_firm_is_churn(self):
        out = run([deal("2026-12-14", "Bulk", "X", "JUMP TRADING FINANCIAL INDIA PVT LTD", "BUY", 100, 10)])
        self.assertEqual(out.iloc[0]["churn"], "yes")

    def test_buy_and_sell_same_stock_same_day_is_a_round_trip(self):
        out = run([deal("2026-12-14", "Bulk", "X", "SOME TRADER", "BUY", 1000, 10),
                   deal("2026-12-14", "Bulk", "X", "SOME TRADER", "SELL", 600, 10),
                   deal("2026-12-14", "Bulk", "Y", "SOME TRADER", "BUY", 1000, 10)])
        x = out[out["symbol"] == "X"]
        self.assertTrue((x["round_trip"] == "yes").all())
        self.assertTrue((x["churn"] == "yes").all())
        # 600 went out and came back: 2 x 600 x 10 = 12,000 rupees of round-trip value out of 16,000 gross.
        self.assertAlmostEqual(x["round_trip_cr"].sum() * 1e7, 12000, places=3)
        # The same trader's one-way buy in Y on a single day is not churn.
        self.assertEqual(out[out["symbol"] == "Y"].iloc[0]["churn"], "")

    def test_round_trips_on_several_days_make_a_churn_entity(self):
        rows = []
        for d in ("2026-12-01", "2026-12-02"):
            rows += [deal(d, "Bulk", "X", "NEW ALGO DESK", "BUY", 100, 10),
                     deal(d, "Bulk", "X", "NEW ALGO DESK", "SELL", 100, 10)]
        rows.append(deal("2026-12-03", "Bulk", "Z", "NEW ALGO DESK", "BUY", 100, 10))   # one-way, but churn entity
        out, detected, _, _ = C.clean(pd.DataFrame(rows), MAP)
        self.assertIn("NEW ALGO DESK", list(detected["investor"]))
        self.assertEqual(out[out["symbol"] == "Z"].iloc[0]["churn"], "yes")

    def test_fund_house_round_trip_does_not_make_it_a_churn_entity(self):
        rows = []
        for d in ("2026-12-01", "2026-12-02"):
            rows += [deal(d, "Bulk", "X", "SBI MUTUAL FUND", "BUY", 100, 10),
                     deal(d, "Bulk", "X", "SBI MUTUAL FUND", "SELL", 100, 10)]
        rows.append(deal("2026-12-03", "Bulk", "Z", "SBI MUTUAL FUND", "BUY", 100, 10))
        out, detected, _, _ = C.clean(pd.DataFrame(rows), MAP)
        self.assertNotIn("SBI MUTUAL FUND", list(detected["investor"]))
        self.assertEqual(out[out["symbol"] == "Z"].iloc[0]["churn"], "")


class RelatedParty(unittest.TestCase):
    def test_promoter_to_group_company_split_across_buys(self):
        # Gallantt 2026-11-17: promoter sells 3,000,000; a group company buys it in four pieces.
        rows = [deal("2026-11-17", "Block", "GALLANTT", "DINESH R AGARWAL", "SELL", 3000000, 527)]
        rows += [deal("2026-11-17", "Block", "GALLANTT", "SURYALAXMI INFRACON PRIVATE LIMITED", "BUY", q, 527)
                 for q in (1190000, 750000, 585000, 475000)]
        out = run(rows)
        self.assertTrue((out["related_party"] == "yes").all())

    def test_family_members_with_spelling_variant(self):
        out = run([deal("2026-11-12", "Block", "G", "DINESH R AGARWAL", "SELL", 4000000, 503),
                   deal("2026-11-12", "Block", "G", "SANTOSH KUMAR AGRAWAL", "BUY", 4000000, 503)])
        self.assertTrue((out["related_party"] == "yes").all())

    def test_equal_size_between_strangers_is_not_related(self):
        out = run([deal("2026-11-04", "Block", "AJMERA", "VALUEQUEST INVESTMENT ADVISORS PRIVATE LIMITED", "SELL", 2500000, 100),
                   deal("2026-11-04", "Block", "AJMERA", "CELLO PENS AND STATIONERY PRIVATE LIMITED", "BUY", 2500000, 100)])
        self.assertTrue((out["related_party"] == "").all())

    def test_institution_buyer_is_never_related(self):
        out = run([deal("2026-11-04", "Block", "X", "RAMESH KUMAR PODDAR", "SELL", 500000, 100),
                   deal("2026-11-04", "Block", "X", "PODDAR MUTUAL FUND", "BUY", 500000, 100)])
        self.assertTrue((out["related_party"] == "").all())


class Gaps(unittest.TestCase):
    def test_holiday_and_missing_day(self):
        gaps = C.date_gaps(["2026-11-23", "2026-11-26"], {"2026-11-24": "Gurunanak Jayanti"})
        self.assertEqual(list(gaps["date"]), ["2026-11-24", "2026-11-25"])
        self.assertIn("holiday", gaps.iloc[0]["reason"])
        self.assertIn("missing", gaps.iloc[1]["reason"])


if __name__ == "__main__":
    unittest.main()
