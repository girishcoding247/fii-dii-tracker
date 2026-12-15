"""Tests for scripts/forward_returns.py: returns must only use prices AFTER the deal day."""
import datetime as dt
import os
import sys
import unittest

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import forward_returns as R  # noqa: E402

D = dt.date


def bars(rows):
    """[(date, open, close), ...] -> DataFrame like the price loader returns."""
    return pd.DataFrame([{"Open": o, "Close": c} for _, o, c in rows], index=[d for d, _, _ in rows])


class Forward(unittest.TestCase):
    px = bars([(D(2026, 12, 9), 90, 95),     # before the deal: must never be used
               (D(2026, 12, 10), 100, 105),  # deal day
               (D(2026, 12, 11), 110, 121),  # entry day (next open = 110)
               (D(2026, 12, 14), 120, 99)])
    idx = bars([(D(2026, 12, 10), 1000, 1000), (D(2026, 12, 11), 1000, 1010), (D(2026, 12, 14), 1010, 1020)])

    def test_entry_is_next_days_open(self):
        out = R.forward(self.px, self.idx, D(2026, 12, 10), horizons=(1, 2))
        self.assertEqual(out["close_on_deal_day"], 105)
        self.assertEqual(out["entry_date"], "2026-12-11")
        self.assertEqual(out["entry_price"], 110)
        self.assertEqual(out["ret_1d"], 10.0)                  # 121 / 110 - 1
        self.assertEqual(out["ret_2d"], -10.0)                 # 99 / 110 - 1
        self.assertEqual(out["n500_ret_2d"], 2.0)              # 1020 / 1000 - 1
        self.assertEqual(out["excess_2d"], -12.0)

    def test_future_horizon_is_blank_not_guessed(self):
        out = R.forward(self.px, self.idx, D(2026, 12, 10), horizons=(5,))
        self.assertNotIn("ret_5d", out)

    def test_deal_on_last_known_day_has_no_returns(self):
        out = R.forward(self.px, self.idx, D(2026, 12, 14), horizons=(1,))
        self.assertIsNone(out["entry_price"])
        self.assertNotIn("ret_1d", out)


if __name__ == "__main__":
    unittest.main()
