#!/usr/bin/env python3
"""
Step 5 - Honest backtest: did higher scores come before better returns?

  python scripts/backtest.py

Reads   data/signals/scores_history.csv, data/signals/deals_net.csv, data/signals/deals_with_returns.csv,
        config/score_weights.json
Writes  data/signals/backtest.md    (readable report)
        data/signals/backtest.csv   (the same numbers as a table)

What is tested
  A "signal" is a stock on a day when institutions (MF / insurer / FII) were net buyers in block/bulk deals.
  Its score uses only deals up to that day. The trade is entered at the NEXT day's open (deals come out
  after the close) and held 5, 20 or 60 trading days. Every number is also shown against Nifty 500 over
  exactly the same days ("excess"), because a rising market lifts everything.

  hit rate      share of signals whose return beat Nifty 500 (excess > 0)
  avg / median  of the stock's return, and of the excess return, in %
  n             number of signals with a known return for that holding period

Honesty rules
  * Weights are fixed in config/score_weights.json and are not tuned here.
  * Periods: "development" (older signals), "held-out" (the most recent HOLDOUT_SHARE of signal days,
    reported separately), and "after weights were frozen" (signals after frozen_on: the only truly
    out-of-sample test). Judge the score on the last two.
  * Fewer than MIN_RELIABLE signals in a cell = marked NOT RELIABLE.
  * Signals on the same stock a few days apart overlap, so they are not independent; real uncertainty
    is larger than the counts suggest.
"""
import datetime as dt
import json
import os

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SIG = os.path.join(ROOT, "data", "signals")
CONFIG = os.path.join(ROOT, "config", "score_weights.json")
HORIZONS = (5, 20, 60)
BUCKETS = [0, 20, 40, 60, 80, 100.01]
LABELS = ["0-20", "20-40", "40-60", "60-80", "80-100"]
HOLDOUT_SHARE = 0.25
MIN_RELIABLE = 100


def signals(scores, net, returns):
    """One row per stock-day with net institutional buying, its score, and its forward returns."""
    fresh = net.loc[net["net_inst_cr"] > 0, ["date", "symbol"]]
    s = scores.merge(fresh, on=["date", "symbol"])
    cols = ["date", "symbol"] + [f"{k}_{n}d" for n in HORIZONS for k in ("ret", "excess")]
    r = returns[cols].drop_duplicates(["date", "symbol"])      # same stock + day = same returns
    s = s.merge(r, on=["date", "symbol"], how="left")
    s["bucket"] = pd.cut(s["score"], BUCKETS, labels=LABELS, right=False)
    return s


def summarise(sig, label):
    rows = []
    for n in HORIZONS:
        for bucket in LABELS + ["all"]:
            g = sig if bucket == "all" else sig[sig["bucket"] == bucket]
            g = g.dropna(subset=[f"ret_{n}d", f"excess_{n}d"])
            k = len(g)
            rows.append({
                "period": label, "hold_days": n, "score_bucket": bucket, "n": k,
                "hit_rate_pct": round((g[f"excess_{n}d"] > 0).mean() * 100, 1) if k else None,
                "avg_ret_pct": round(g[f"ret_{n}d"].mean(), 2) if k else None,
                "median_ret_pct": round(g[f"ret_{n}d"].median(), 2) if k else None,
                "avg_excess_pct": round(g[f"excess_{n}d"].mean(), 2) if k else None,
                "median_excess_pct": round(g[f"excess_{n}d"].median(), 2) if k else None,
                "reliable": "yes" if k >= MIN_RELIABLE else "NOT RELIABLE" if k else "no data",
            })
    return rows


def split(sig, frozen_on):
    days = sorted(sig["date"].unique())
    cut = days[int(len(days) * (1 - HOLDOUT_SHARE))] if len(days) >= 4 else None
    parts = [("development (older signals)", sig[sig["date"] < cut] if cut else sig.iloc[0:0]),
             ("held-out (most recent signals)", sig[sig["date"] >= cut] if cut else sig),
             (f"after weights were frozen ({frozen_on})", sig[sig["date"] > frozen_on])]
    return parts, cut


def to_markdown(table, sig, cut, frozen_on):
    lines = [
        "# Backtest: institutional accumulation score",
        "",
        f"_Generated {dt.date.today().isoformat()}. Signals from {sig['date'].min()} to {sig['date'].max()}: "
        f"{len(sig)} stock-days with net institutional buying, {sig['symbol'].nunique()} stocks._",
        "",
        "**Not investment advice.** This tests whether past scores came before better returns. Enter at the next "
        "day's open, hold 5 / 20 / 60 trading days, compare with Nifty 500 over the same days. Hit rate = % of "
        "signals that beat Nifty 500.",
        "",
    ]
    total = table[(table["score_bucket"] == "all")]
    if (total["n"] < MIN_RELIABLE).all():
        lines += ["> **⚠ NOT RELIABLE.** Every period has fewer than "
                  f"{MIN_RELIABLE} signals with a known return. Nothing below shows that the score predicts "
                  "returns. Treat it as a progress report until enough history builds up.", ""]
    lines += [f"Held-out period starts {cut}. Weights frozen on {frozen_on}; only signals after that date are a "
              "true out-of-sample test.", ""]
    for period, g in table.groupby("period", sort=False):
        lines += [f"## {period}", ""]
        for n, h in g.groupby("hold_days"):
            lines += [f"**Hold {n} trading days**", "",
                      "| score | n | hit rate | avg return | median return | avg vs Nifty 500 | median vs Nifty 500 | reliable? |",
                      "|---|---:|---:|---:|---:|---:|---:|---|"]
            fmt = lambda v, pct=True: "–" if v is None or v != v else (f"{v:+.2f}%" if pct else f"{v:.1f}%")
            for _, r in h.iterrows():
                lines.append(f"| {r['score_bucket']} | {r['n']} | {fmt(r['hit_rate_pct'], False)} | "
                             f"{fmt(r['avg_ret_pct'])} | {fmt(r['median_ret_pct'])} | {fmt(r['avg_excess_pct'])} | "
                             f"{fmt(r['median_excess_pct'])} | {r['reliable']} |")
            lines.append("")
    lines += ["## Caveats", "",
              "- Signals on the same stock a few days apart overlap, so they are not independent.",
              "- Only block and bulk deals are seen; institutions also buy quietly in the open market.",
              "- Some old days may be incomplete (see `source` in deals_history.csv and date_gaps.csv).",
              "- Returns ignore costs, slippage and taxes.", ""]
    return "\n".join(lines)


def main():
    with open(CONFIG, encoding="utf-8") as fh:
        frozen_on = json.load(fh)["frozen_on"]
    scores = pd.read_csv(os.path.join(SIG, "scores_history.csv"))
    net = pd.read_csv(os.path.join(SIG, "deals_net.csv"))
    returns = pd.read_csv(os.path.join(SIG, "deals_with_returns.csv"))
    sig = signals(scores, net, returns)
    parts, cut = split(sig, frozen_on)
    table = pd.DataFrame([row for label, part in parts for row in summarise(part, label)])
    table.to_csv(os.path.join(SIG, "backtest.csv"), index=False)
    with open(os.path.join(SIG, "backtest.md"), "w", encoding="utf-8") as fh:
        fh.write(to_markdown(table, sig, cut, frozen_on))
    a = table[(table["score_bucket"] == "all") & (table["hold_days"] == 20)]
    print("backtest: " + "; ".join(f"{r['period'].split(' (')[0]} n={r['n']} at 20d" for _, r in a.iterrows()))


if __name__ == "__main__":
    main()
