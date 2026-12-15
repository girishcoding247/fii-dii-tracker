#!/usr/bin/env python3
"""
Step 2 - Net view: one row per stock per day.

  python scripts/net_view.py

Reads   data/signals/deals_clean.csv   (from clean_deals.py)
Writes  data/signals/deals_net.csv

Only MF, Insurance and FII count as "institutional" (see clean_deals.INSTITUTIONS). Churn trades
(prop / algo / broker / same-day round trips) and related-party transfers are left out of the
buy / sell / net numbers, but they are still counted in gross_cr so you can see how much was noise.

Columns
  date, symbol, company
  inst_buy_cr, inst_sell_cr, net_inst_cr   institutional buying, selling and net, in Rs crore
  inst_buyers, inst_buyer_names            how many different institutions bought, and who
  inst_net_shares, inst_net_pct_equity     net institutional shares, and as % of the company's shares
  sold_by_promoter_pe_cr, sold_by_institution_cr, sold_by_other_cr   who sold (real trades only)
  main_seller_type                          the seller type with the most value sold ("none" if nobody)
  seller_names                              the biggest sellers
  deal_pct_equity                           real shares changing hands (the bigger of bought / sold)
                                            as % of the company's total shares
  delivery_pct, close_change_pct            from NSE's price file for that day
  gross_cr                                  every deal that day, noise included
  churn_share                               share of gross_cr that was a same-day round trip (0-1)
  churn_trader_share                        share of gross_cr done by churn traders (0-1)
  related_party_cr                          value in related-party transfers (left out above)
"""
import os

import pandas as pd

from clean_deals import INSTITUTIONS, normalize_name

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SIG = os.path.join(ROOT, "data", "signals")


def seller_group(kind):
    if kind in INSTITUTIONS or kind == "Other institution":
        return "institution"
    if kind in ("Promoter/PE-VC", "Group entity"):
        return "promoter_pe"
    return "other"


def top_names(rows, n=3):
    """'NAME A (12.3 cr); NAME B (4.0 cr)' for the n biggest investors in these rows."""
    by = rows.groupby("investor")["amount_cr"].sum().sort_values(ascending=False).head(n)
    return "; ".join(f"{k} ({v:.1f} cr)" for k, v in by.items())


def net_view(clean):
    """deals_clean rows (DataFrame) -> one row per date and symbol."""
    df = clean.copy()
    for col in ("churn", "related_party", "round_trip"):
        df[col] = df[col].fillna("").astype(str).eq("yes")
    df["amount_cr"] = pd.to_numeric(df["amount_cr"], errors="coerce").fillna(0)
    df["round_trip_cr"] = pd.to_numeric(df["round_trip_cr"], errors="coerce").fillna(0)
    real = ~df["churn"] & ~df["related_party"]          # trades that say something about a long-term view
    df["is_inst"] = df["investor_type"].isin(INSTITUTIONS) & real
    df["signed_shares"] = df["shares"].where(df["action"] == "BUY", -df["shares"])

    rows = []
    for (date, sym), g in df.groupby(["date", "symbol"], sort=True):
        inst = g[g["is_inst"]]
        ib, isell = inst[inst["action"] == "BUY"], inst[inst["action"] == "SELL"]
        real_g = g[real.loc[g.index]]
        sells = real_g[real_g["action"] == "SELL"].copy()
        sells["who"] = sells["investor_type"].map(seller_group)
        sold = sells.groupby("who")["amount_cr"].sum()
        total = pd.to_numeric(g["total_shares"], errors="coerce").max()
        net_shares = inst["signed_shares"].sum()
        moved = max(real_g.loc[real_g["action"] == "BUY", "shares"].sum(),
                    real_g.loc[real_g["action"] == "SELL", "shares"].sum())
        gross = g["amount_cr"].sum()
        by_type = sells.groupby("investor_type")["amount_cr"].sum()
        rows.append({
            "date": date, "symbol": sym, "company": g["company"].iloc[0],
            "inst_buy_cr": round(ib["amount_cr"].sum(), 2), "inst_sell_cr": round(isell["amount_cr"].sum(), 2),
            "net_inst_cr": round(ib["amount_cr"].sum() - isell["amount_cr"].sum(), 2),
            "inst_buyers": ib["investor_norm"].nunique() if "investor_norm" in ib else ib["investor"].nunique(),
            "inst_buyer_names": top_names(ib, 5),
            "inst_net_shares": int(net_shares),
            "inst_net_pct_equity": round(net_shares / total * 100, 4) if total else None,
            "sold_by_promoter_pe_cr": round(sold.get("promoter_pe", 0), 2),
            "sold_by_institution_cr": round(sold.get("institution", 0), 2),
            "sold_by_other_cr": round(sold.get("other", 0), 2),
            "main_seller_type": by_type.idxmax() if len(by_type) else "none",
            "seller_names": top_names(sells),
            "deal_pct_equity": round(moved / total * 100, 4) if total else None,
            "delivery_pct": pd.to_numeric(g["delivery_pct"], errors="coerce").max(),
            "close_change_pct": pd.to_numeric(g["close_change_pct"], errors="coerce").max(),
            "gross_cr": round(gross, 2),
            "churn_share": round(g["round_trip_cr"].sum() / gross, 3) if gross else 0,
            "churn_trader_share": round(g.loc[g["churn"], "amount_cr"].sum() / gross, 3) if gross else 0,
            "related_party_cr": round(g.loc[g["related_party"], "amount_cr"].sum(), 2),
        })
    return pd.DataFrame(rows)


def main():
    clean = pd.read_csv(os.path.join(SIG, "deals_clean.csv"), low_memory=False, dtype={"churn": str, "related_party": str,
                                                                    "round_trip": str}, keep_default_na=False,
                        na_values=[""])
    clean["investor_norm"] = clean["investor"].map(normalize_name)
    out = net_view(clean)
    out.to_csv(os.path.join(SIG, "deals_net.csv"), index=False)
    inst_days = (out["inst_buyers"] > 0).sum()
    print(f"net_view: {len(out)} stock-days; {inst_days} with institutional buying "
          f"({(out['net_inst_cr'] > 0).sum()} net positive).")


if __name__ == "__main__":
    main()
