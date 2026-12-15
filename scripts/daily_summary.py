#!/usr/bin/env python3
"""
Step 7 - A short daily report: data/signals/summary.md

  python scripts/daily_summary.py

Sections: top accumulation stocks (from the watchlist), exits being absorbed (promoters / PE-VC /
others selling while institutions buy), and data-quality warnings. Not investment advice.
"""
import datetime as dt
import json
import os

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
SIG = os.path.join(DATA, "signals")
STATUS = os.path.join(SIG, "run_status.json")        # written by run_signals.py
RECENT_DAYS = 5                                       # "exits being absorbed" looks at this many trading days


def read(name, **kw):
    path = os.path.join(SIG, name)
    return pd.read_csv(path, **kw) if os.path.exists(path) else pd.DataFrame()


def accumulation_section(watch):
    lines = ["## Top accumulation stocks", ""]
    if watch.empty:
        return lines + ["_No stock had net institutional buying in the window._", ""]
    lines += ["| # | stock | score | why |", "|---:|---|---:|---|"]
    for _, r in watch.head(10).iterrows():
        lines.append(f"| {r['rank']} | **{r['symbol']}** {r['company']} | {r['score']:.0f} | {r['reason']} |")
    return lines + ["", "_Full top 20: `data/signals/watchlist.csv`._", ""]


def exits_section(net):
    lines = ["## Exits being absorbed", "",
             f"Promoters, PE / VC funds or others selling while institutions bought, last {RECENT_DAYS} trading days:", ""]
    if net.empty:
        return lines + ["_No data._", ""]
    days = sorted(net["date"].unique())[-RECENT_DAYS:]
    sold = net["sold_by_promoter_pe_cr"] + net["sold_by_other_cr"]
    x = net[net["date"].isin(days) & (net["net_inst_cr"] > 0) & (sold > 0)].copy()
    if x.empty:
        return lines + ["_None._", ""]
    x["sold_cr"] = sold[x.index]
    x = x.sort_values("sold_cr", ascending=False).head(10)
    lines += ["| date | stock | sold by | sold (Rs cr) | institutions bought (Rs cr) | buyers |",
              "|---|---|---|---:|---:|---:|"]
    for _, r in x.iterrows():
        lines.append(f"| {r['date']} | **{r['symbol']}** | {r['main_seller_type']}: {r['seller_names']} | "
                     f"{r['sold_cr']:,.0f} | {r['inst_buy_cr']:,.0f} | {r['inst_buyers']} |")
    return lines + [""]


def warnings_section(raw, net, returns, gaps, unmapped, status):
    w = []
    for stage, info in (status.get("stages") or {}).items():
        if info.get("ok") is False:
            w.append(f"Step **{stage}** failed this run: {info.get('error', '')[:200]}. Results may be stale.")
    if not raw.empty:
        last = raw["date"].max()
        recent = raw[raw["date"] >= (dt.date.fromisoformat(last) - dt.timedelta(days=30)).isoformat()]
        capped = sorted(recent.loc[recent["source"].astype(str).str.contains("first 70"), "date"].unique())
        if capped:
            w.append(f"{len(capped)} recent day(s) may be incomplete (NSE list cut at 70 rows): {', '.join(capped[-5:])}.")
        same_day = sorted(raw.loc[raw["source"] == "NSE same-day list", "date"].unique())
        if same_day:
            w.append(f"Latest day(s) {', '.join(same_day)} come from NSE's same-day list; they are re-checked "
                     "against official history over the next days.")
        today = dt.date.today()
        age = (today - dt.date.fromisoformat(last)).days
        if age > 4:
            w.append(f"Newest deals are from {last} ({age} days old). Is the daily run working?")
    if not gaps.empty:
        missing = gaps[gaps["reason"].str.startswith("missing")]
        if len(missing):
            w.append(f"{len(missing)} weekday(s) with no deals and no known holiday: "
                     f"{', '.join(missing['date'].tail(5))} (see date_gaps.csv).")
    if not returns.empty:
        nop = returns.loc[returns["price_source"] == "no prices found", "symbol"].nunique()
        nse = returns.loc[returns["price_source"] == "NSE (not adjusted)", "symbol"].nunique()
        if nop:
            w.append(f"{nop} stock(s) have no prices, so no returns.")
        if nse:
            w.append(f"{nse} stock(s) use NSE prices not adjusted for splits / bonuses; their returns can jump.")
    if not net.empty:
        last = net[net["date"] == net["date"].max()]
        gross = last["gross_cr"].sum()
        if gross:
            share = (last["churn_trader_share"] * last["gross_cr"]).sum() / gross
            w.append(f"{share:.0%} of the latest day's deal value was churn (prop / algo / brokers / round trips) "
                     "and was left out.")
    if not unmapped.empty:
        # "MUTUAL FUND" / "INSURANCE" in a name is a safe rule; flag the uncertain guesses only.
        unsure = unmapped[~unmapped["guessed_type"].isin(["MF", "Insurance"])]
        big = unsure[unsure["total_cr"] >= 500].head(5)
        if len(big):
            w.append("Big investors labelled by keyword guess only (add them to config/investor_map.csv): " +
                     "; ".join(f"{r['investor']} → {r['guessed_type']}" for _, r in big.iterrows()) + ".")
    return ["## Data-quality warnings", ""] + ([f"- {x}" for x in w] or ["- None."]) + [""]


def main():
    status = {}
    if os.path.exists(STATUS):
        with open(STATUS, encoding="utf-8") as fh:
            status = json.load(fh)
    raw = pd.read_csv(os.path.join(DATA, "deals_history.csv"), dtype=str, keep_default_na=False)
    watch = read("watchlist.csv", comment="#")
    net = read("deals_net.csv")
    returns = read("deals_with_returns.csv", usecols=["symbol", "price_source"])
    gaps = read("date_gaps.csv")
    unmapped = read("unmapped_investors.csv")
    day = net["date"].max() if not net.empty else "n/a"
    lines = [f"# Deals summary for {day}", "",
             "_Watchlist for further research only, **not buy/sell advice**. Built from NSE block and bulk deals; "
             "MF, insurance and FII count as institutions; churn and related-party trades are left out. "
             "Whether the score has meant anything: see [backtest.md](backtest.md)._", ""]
    lines += accumulation_section(watch)
    lines += exits_section(net)
    lines += warnings_section(raw, net, returns, gaps, unmapped, status)
    with open(os.path.join(SIG, "summary.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    print(f"daily_summary: wrote data/signals/summary.md for {day}.")


if __name__ == "__main__":
    main()
