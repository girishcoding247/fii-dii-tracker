"""Tests for scripts/score_watchlist.py."""
import os
import sys
import unittest

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import score_watchlist as S  # noqa: E402

CFG = S.load_config()


def clean_row(date, sym, investor, kind, action, cr):
    return {"date": date, "symbol": sym, "investor": investor, "investor_type": kind, "action": action,
            "amount_cr": cr, "churn": "", "related_party": ""}


def net_row(date, sym, net_cr, seller="none"):
    return {"date": date, "symbol": sym, "company": sym, "net_inst_cr": net_cr, "inst_net_pct_equity": 0.5,
            "delivery_pct": 50, "main_seller_type": seller, "sold_by_promoter_pe_cr": 0,
            "sold_by_institution_cr": 0, "sold_by_other_cr": 0}


class Score(unittest.TestCase):
    def test_weights_add_to_100(self):
        self.assertEqual(sum(CFG["weights"].values()), 100)

    def test_score_uses_no_future_deals(self):
        clean = pd.DataFrame([clean_row("2026-12-01", "X", "SBI MUTUAL FUND", "MF", "BUY", 10),
                              clean_row("2026-12-02", "Y", "HDFC MUTUAL FUND", "MF", "BUY", 10),
                              clean_row("2026-12-03", "X", "HDFC MUTUAL FUND", "MF", "BUY", 500)])
        net = pd.DataFrame([net_row("2026-12-01", "X", 10), net_row("2026-12-02", "Y", 10),
                            net_row("2026-12-03", "X", 500)])
        hist = S.score_all(clean, net, CFG).set_index(["date", "symbol"])
        # On 2 Dec, X's score must only know about the 1 Dec deal (1 buyer, 10 cr).
        self.assertEqual(hist.loc[("2026-12-02", "X"), "inst_buyers"], 1)
        self.assertEqual(hist.loc[("2026-12-02", "X"), "net_inst_cr"], 10)
        self.assertEqual(hist.loc[("2026-12-03", "X"), "inst_buyers"], 2)
        self.assertGreater(hist.loc[("2026-12-03", "X"), "score"], hist.loc[("2026-12-02", "X"), "score"])

    def test_churn_and_net_sellers_get_no_score(self):
        clean = pd.DataFrame([clean_row("2026-12-01", "X", "SBI MUTUAL FUND", "MF", "SELL", 10)])
        net = pd.DataFrame([net_row("2026-12-01", "X", -10)])
        self.assertTrue(S.score_all(clean, net, CFG).empty)


if __name__ == "__main__":
    unittest.main()
