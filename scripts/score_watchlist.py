#!/usr/bin/env python3
"""
Step 4 - Score stocks 0-100 on institutional accumulation and write a top-20 watchlist.

  python scripts/score_watchlist.py

Reads   data/signals/deals_clean.csv, data/signals/deals_net.csv, config/score_weights.json
Writes  data/signals/scores_history.csv   score of every active stock on every trading day (for the backtest)
        data/signals/watchlist.csv        top 20 on the latest day, each with a one-line reason

THIS IS A WATCHLIST FOR FURTHER RESEARCH, NOT BUY / SELL ADVICE.

How a score is built (for one stock on day D, using only deals from the last `window_trading_days`
trading days up to and including D - nothing later):
  distinct_institutional_buyers  how many different MF / insurer / FII names net-bought
  net_institutional_buy          their net buying in Rs crore (log scale, so 500 cr isn't 100x 5 cr)
  deal_size_pct_of_equity        their net buying as % of the company's total shares
  delivery_pct                   average delivery % on the deal days (high = shares actually changed hands)
  repeat_accumulation            the most days any single institution came back to buy
  seller_type                    who sold to them (see seller_type_points in the config)
Each is scaled to 0-1 with the limits in the config, times its weight; weights add to 100.
Only stocks with net institutional buying above zero in the window get a score.
"""
import json
import math
import os

import pandas as pd

from clean_deals import INSTITUTIONS, normalize_name

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SIG = os.path.join(ROOT, "data", "signals")
CONFIG = os.path.join(ROOT, "config", "score_weights.json")
HEADER = ("# WATCHLIST FOR FURTHER RESEARCH ONLY - NOT BUY/SELL ADVICE. Scores describe recent institutional "
          "block/bulk buying; see data/signals/backtest.md for whether they have meant anything so far.")


def load_config(path=CONFIG):
    with open(path, encoding="utf-8") as fh:
        cfg = json.load(fh)
    total = sum(cfg["weights"].values())
    if abs(total - 100) > 1e-9:
        raise ValueError(f"score_weights.json: weights add up to {total}, not 100")
    return cfg


def clip01(x):
    return max(0.0, min(1.0, x))


def institution_days(clean):
    """Net buying per institution per stock per day, from real (non-churn, non-related) MF/insurer/FII deals."""
    df = clean.copy()
    real = (df["churn"].fillna("") != "yes") & (df["related_party"].fillna("") != "yes")
    df = df[real & df["investor_type"].isin(INSTITUTIONS)].copy()
    sign = df["action"].map({"BUY": 1, "SELL": -1})
    df["net_cr"] = pd.to_numeric(df["amount_cr"], errors="coerce").fillna(0) * sign
    df["investor_norm"] = df["investor"].map(normalize_name)
    return df.groupby(["date", "symbol", "investor_norm"], as_index=False)["net_cr"].sum()


def score_window(net_w, inst_w, cfg):
    """Score one stock from its rows in the window. net_w: deals_net rows; inst_w: institution_days rows.
    Returns None if the stock had no net institutional buying."""
    lim, w = cfg["limits"], cfg["weights"]
    net = net_w["net_inst_cr"].sum()
    if net <= 0:
        return None
    per_inst = inst_w.groupby("investor_norm")["net_cr"].sum()
    buyers = per_inst[per_inst > 0]
    if buyers.empty:
        return None
    buy_days = inst_w[inst_w["net_cr"] > 0].groupby("investor_norm")["date"].nunique()
    repeat = int(buy_days.max()) if len(buy_days) else 0
    pct = net_w["inst_net_pct_equity"].sum(skipna=True)
    deliv = net_w["delivery_pct"].mean(skipna=True)
    sold = pd.Series(dtype=float)
    # Who sold: the main seller type, weighted by the value sold on each day.
    sellers = net_w[net_w["main_seller_type"] != "none"]
    if len(sellers):
        value = sellers[["sold_by_promoter_pe_cr", "sold_by_institution_cr", "sold_by_other_cr"]].sum(axis=1)
        sold = value.groupby(sellers["main_seller_type"]).sum()
    seller = sold.idxmax() if len(sold) and sold.max() > 0 else "none"
    points = cfg["seller_type_points"]

    parts = {
        "distinct_institutional_buyers": clip01(len(buyers) / lim["buyers_for_full_marks"]),
        "net_institutional_buy": clip01(math.log10(1 + net) / math.log10(1 + lim["net_buy_cr_for_full_marks"])),
        "deal_size_pct_of_equity": clip01((pct if pct == pct else 0) / lim["pct_of_equity_for_full_marks"]),
        "delivery_pct": clip01(((deliv if deliv == deliv else 0) - lim["delivery_pct_zero_marks"]) /
                               (lim["delivery_pct_full_marks"] - lim["delivery_pct_zero_marks"])),
        "repeat_accumulation": clip01((repeat - 1) / max(lim["buy_days_for_full_marks"] - 1, 1)),
        "seller_type": points.get(seller, 0.5),
    }
    score = sum(w[k] * v for k, v in parts.items())
    top = buyers.sort_values(ascending=False)
    return {
        "score": round(score, 1), **{f"c_{k}": round(v, 2) for k, v in parts.items()},
        "inst_buyers": len(buyers), "net_inst_cr": round(net, 2), "inst_net_pct_equity": round(pct, 3),
        "avg_delivery_pct": round(deliv, 1) if deliv == deliv else None, "max_buy_days": repeat,
        "main_seller_type": seller, "top_buyers": "; ".join(n for n in top.index[:3]),
        "top_repeat_buyer": buy_days.idxmax() if repeat > 1 else "",
        "deal_days": net_w["date"].nunique(),
    }


def reason(r, window):
    """One plain-English line for the watchlist."""
    s = (f"{r['inst_buyers']} institution{'s' if r['inst_buyers'] != 1 else ''} ({r['top_buyers']}) net bought "
         f"Rs {r['net_inst_cr']:,.0f} cr")
    if r["inst_net_pct_equity"]:
        s += f" ({r['inst_net_pct_equity']:.2f}% of the company)"
    s += f" in the last {window} trading days"
    if r["max_buy_days"] > 1:
        s += f"; {r['top_repeat_buyer']} bought on {r['max_buy_days']} different days"
    s += "; sellers: " + ("none in block/bulk deals" if r["main_seller_type"] == "none" else
                          f"mostly {r['main_seller_type']}")
    if r["avg_delivery_pct"] is not None:
        s += f"; delivery {r['avg_delivery_pct']:.0f}%"
    return s + "."


def score_all(clean, net, cfg):
    """Score every stock that had any deal in the window, for every trading day. Uses no future data."""
    window = cfg["window_trading_days"]
    inst = institution_days(clean)
    calendar = sorted(net["date"].unique())
    rows = []
    for i, day in enumerate(calendar):
        start = calendar[max(0, i - window + 1)]
        net_w = net[(net["date"] >= start) & (net["date"] <= day)]
        inst_w = inst[(inst["date"] >= start) & (inst["date"] <= day)]
        today = set(net.loc[net["date"] == day, "symbol"])
        for sym, g in net_w.groupby("symbol"):
            r = score_window(g, inst_w[inst_w["symbol"] == sym], cfg)
            if r:
                r.update(date=day, symbol=sym, company=g["company"].iloc[-1], dealt_today=sym in today)
                rows.append(r)
    cols = ["date", "symbol", "company", "score", "dealt_today"]
    out = pd.DataFrame(rows)
    return out[cols + [c for c in out.columns if c not in cols]] if len(out) else out


def main():
    cfg = load_config()
    clean = pd.read_csv(os.path.join(SIG, "deals_clean.csv"), low_memory=False, keep_default_na=False, na_values=[""])
    net = pd.read_csv(os.path.join(SIG, "deals_net.csv"))
    hist = score_all(clean, net, cfg)
    hist.to_csv(os.path.join(SIG, "scores_history.csv"), index=False)
    last = hist[hist["date"] == hist["date"].max()].sort_values("score", ascending=False).head(20).copy()
    last.insert(0, "rank", range(1, len(last) + 1))
    last["reason"] = [reason(r, cfg["window_trading_days"]) for _, r in last.iterrows()]
    cols = ["rank", "date", "symbol", "company", "score", "reason", "inst_buyers", "net_inst_cr",
            "inst_net_pct_equity", "avg_delivery_pct", "max_buy_days", "main_seller_type"]
    with open(os.path.join(SIG, "watchlist.csv"), "w", newline="", encoding="utf-8") as fh:
        fh.write(HEADER + "\n")
        last[cols].to_csv(fh, index=False)
    print(f"score_watchlist: {len(hist)} stock-day scores; watchlist for {hist['date'].max()} "
          f"has {len(last)} stocks (top score {last['score'].max() if len(last) else 0}).")


if __name__ == "__main__":
    main()
