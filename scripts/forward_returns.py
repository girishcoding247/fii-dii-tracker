#!/usr/bin/env python3
"""
Step 3 - What happened to the price after each deal, so we can test whether any signal works.

  python scripts/forward_returns.py

Reads   data/signals/deals_clean.csv
Writes  data/signals/deals_with_returns.csv   one row per kept deal (not churn, not related-party);
                                              rebuilt on every run, so new prices fill in each day
Cache   data/cache/prices.pkl, data/cache/bhav/  (not committed; safe to delete)

No look-ahead. NSE publishes deals after the market closes, so the earliest anyone could act on a
deal is the NEXT trading day's open. For each deal:
  price_at_deal       the deal price
  close_on_deal_day   that day's close
  entry_date, entry_price   next trading day and its opening price
  ret_1d ... ret_60d  % change from entry_price to the close 1, 5, 20, 60 trading days after the deal
                      (ret_1d = entry day's close vs its open). Blank until that day has happened.
  n500_ret_Nd         Nifty 500 over exactly the same dates (open of entry day -> close of exit day)
  excess_Nd           ret_Nd minus n500_ret_Nd
  price_source        "yfinance" (adjusted for splits / bonuses) or "NSE (not adjusted)" when Yahoo
                      doesn't have the stock. Unadjusted prices can show fake moves across a split.

Prices come from Yahoo Finance via the free yfinance package (SYMBOL.NS, Nifty 500 = ^CRSLDX).
Today's bar is ignored until 4 pm IST, so a half-finished day is never used.
"""
import datetime as dt
import os
import pickle
import sys
import time

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SIG = os.path.join(ROOT, "data", "signals")
CACHE = os.path.join(ROOT, "data", "cache")
PRICE_CACHE = os.path.join(CACHE, "prices.pkl")
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
INDEX = "^CRSLDX"                      # Nifty 500 on Yahoo Finance
HORIZONS = (1, 5, 20, 60)
CHUNK = 100                            # tickers per Yahoo request (smaller = gentler on rate limits)


# ---------------------------------------------------------------- prices
def yahoo(symbols, start):
    """{symbol: DataFrame(Open, Close) indexed by date} from yfinance, in chunks, with retries."""
    import logging
    import yfinance as yf
    logging.getLogger("yfinance").setLevel(logging.CRITICAL)   # hide its "possibly delisted" noise
    out = {}
    tickers = [s + ".NS" for s in symbols] + [INDEX]
    for i in range(0, len(tickers), CHUNK):
        part = tickers[i:i + CHUNK]
        for attempt in range(3):
            try:
                data = yf.download(part, start=start, auto_adjust=True, progress=False, group_by="ticker",
                                   threads=True)
                break
            except Exception as exc:                       # network trouble or rate limit: wait and retry
                print(f"  yfinance chunk {i // CHUNK + 1} failed ({exc}); retrying", file=sys.stderr)
                time.sleep(10 * (attempt + 1))
        else:
            continue
        for t in part:
            try:
                px = data[t][["Open", "Close"]].dropna()
            except KeyError:
                continue
            if len(px):
                px.index = pd.to_datetime(px.index).date
                out[t[:-3] if t.endswith(".NS") else t] = px
        time.sleep(1)
    return out


def nse_fallback(symbols, start):
    """Unadjusted open / close from NSE's daily price files, for stocks Yahoo doesn't have.
    Each day's file is cached in data/cache/bhav/ so it is downloaded only once."""
    import deals_tracker as D                              # reuses its NSE price-file reader
    import fetch_data as F
    folder = os.path.join(CACHE, "bhav")
    os.makedirs(folder, exist_ok=True)
    rows, warmed = [], False
    d, today = start, dt.datetime.now(IST).date()
    while d <= today:
        path = os.path.join(folder, d.isoformat() + ".csv")
        if d.weekday() < 5 and not os.path.exists(path) and d < today:
            if not warmed:
                F.warm_up_nse()
                warmed = True
            try:
                day = D.bhav(d)
            except Exception as exc:
                print(f"  NSE price file {d}: {exc}", file=sys.stderr)
                day = None
            frame = pd.DataFrame([{"symbol": s, "Open": r.get("OPEN_PRICE"), "Close": r.get("CLOSE_PRICE")}
                                  for s, r in (day or {}).items()])
            frame.to_csv(path, index=False)                # an empty file marks a holiday
        if os.path.exists(path) and os.path.getsize(path) > 10:
            f = pd.read_csv(path)
            f = f[f["symbol"].isin(symbols)]
            f["date"] = d
            rows.append(f)
        d += dt.timedelta(days=1)
    if not rows:
        return {}
    allp = pd.concat(rows)
    allp[["Open", "Close"]] = allp[["Open", "Close"]].apply(pd.to_numeric, errors="coerce")
    return {s: g.set_index("date")[["Open", "Close"]].sort_index() for s, g in allp.groupby("symbol")}


def load_prices(symbols, start):
    """Fresh prices if possible; the last saved prices if the download fails (e.g. no internet)."""
    try:
        prices = yahoo(sorted(symbols), start)
        source = {s: "yfinance" for s in prices}
        missing = sorted(set(symbols) - set(prices))
        if missing:
            print(f"  {len(missing)} stocks not on Yahoo; using NSE price files for them")
            extra = nse_fallback(set(missing), start)
            prices.update(extra)
            source.update({s: "NSE (not adjusted)" for s in extra})
        if INDEX not in prices:
            raise RuntimeError("Nifty 500 prices missing")
        os.makedirs(CACHE, exist_ok=True)
        with open(PRICE_CACHE, "wb") as fh:
            pickle.dump((prices, source), fh)
    except Exception as exc:
        if not os.path.exists(PRICE_CACHE):
            raise
        print(f"  price download failed ({exc}); using saved prices from the last run", file=sys.stderr)
        with open(PRICE_CACHE, "rb") as fh:
            prices, source = pickle.load(fh)
    # Drop today's bar until the market has closed and settled.
    now = dt.datetime.now(IST)
    if now.hour < 16:
        prices = {s: p[p.index < now.date()] for s, p in prices.items()}
    return prices, source


# ---------------------------------------------------------------- returns
def forward(px, index_px, deal_date, horizons=HORIZONS):
    """Returns for one deal. px / index_px: DataFrame(Open, Close) by date. Uses only bars AFTER deal_date."""
    out = {"close_on_deal_day": None, "entry_date": None, "entry_price": None}
    if px is None or px.empty:
        return out
    if deal_date in px.index:
        out["close_on_deal_day"] = round(float(px.loc[deal_date, "Close"]), 2)
    after = px[px.index > deal_date]
    if after.empty:
        return out
    entry_day, entry = after.index[0], float(after["Open"].iloc[0])
    if not entry or entry != entry:                          # 0 or NaN open: can't compute
        return out
    out.update(entry_date=entry_day.isoformat(), entry_price=round(entry, 2))
    for n in horizons:
        if len(after) < n:
            continue                                         # that day hasn't happened yet
        exit_day, exit_px = after.index[n - 1], float(after["Close"].iloc[n - 1])
        r = (exit_px / entry - 1) * 100
        out[f"ret_{n}d"] = round(r, 2)
        if index_px is not None and entry_day in index_px.index and exit_day in index_px.index:
            ir = (float(index_px.loc[exit_day, "Close"]) / float(index_px.loc[entry_day, "Open"]) - 1) * 100
            out[f"n500_ret_{n}d"] = round(ir, 2)
            out[f"excess_{n}d"] = round(r - ir, 2)
    return out


KEEP = ["date", "symbol", "company", "investor", "investor_type", "action", "shares", "amount_cr",
        "reported_as", "churn", "related_party"]


def with_returns(clean, prices, source):
    cols = ["price_at_deal", "close_on_deal_day", "entry_date", "entry_price"] + \
           [f"{k}_{n}d" for n in HORIZONS for k in ("ret", "n500_ret", "excess")] + ["price_source"]
    index_px = prices.get(INDEX)
    cache = {}                                               # same stock + same day -> same returns
    rows = []
    for r in clean.itertuples(index=False):
        k = (r.symbol, r.date)
        if k not in cache:
            cache[k] = forward(prices.get(r.symbol), index_px, dt.date.fromisoformat(r.date))
        row = {c: getattr(r, c) for c in KEEP}
        row.update(cache[k])
        row["price_at_deal"] = r.deal_price
        row["price_source"] = source.get(r.symbol, "no prices found")
        rows.append(row)
    return pd.DataFrame(rows).reindex(columns=KEEP + cols)


def main():
    clean = pd.read_csv(os.path.join(SIG, "deals_clean.csv"), low_memory=False, keep_default_na=False, na_values=[""])
    # "Kept" deals only: churn (prop / algo / broker / round trips) and related-party transfers carry no
    # view on the stock, and leaving them out keeps this file about 4x smaller.
    clean = clean[(clean["churn"] != "yes") & (clean["related_party"] != "yes")]
    start = dt.date.fromisoformat(clean["date"].min()) - dt.timedelta(days=7)
    print(f"forward_returns: prices for {clean['symbol'].nunique()} stocks since {start}…")
    prices, source = load_prices(set(clean["symbol"]), start)
    out = with_returns(clean, prices, source)
    out.to_csv(os.path.join(SIG, "deals_with_returns.csv"), index=False)
    have = {n: out[f"ret_{n}d"].notna().sum() for n in HORIZONS}
    print(f"forward_returns: {len(out)} deals; returns known for " +
          ", ".join(f"{n}d: {v}" for n, v in have.items()) +
          f"; no prices for {(out['price_source'] == 'no prices found').sum()} deals.")


if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    main()
