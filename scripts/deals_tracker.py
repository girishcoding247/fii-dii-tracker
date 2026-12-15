#!/usr/bin/env python3
"""
Deals tracker: one row per NSE bulk / block deal, saved after every trading day, for download and analysis.

  python scripts/deals_tracker.py                      # add every trading day since the last saved one
  python scripts/deals_tracker.py --from 01-11-2026    # backfill from a date (DD-MM-YYYY), up to today
  python scripts/deals_tracker.py --from 01-11-2026 --to 30-11-2026
  python scripts/deals_tracker.py --no-push            # update the file but don't commit / push

Writes data/deals_history.csv (opens in Excel, Google Sheets, pandas). Columns:

  date, deal_type, symbol, company, investor, investor_type, action, shares, deal_price,
  amount_rs, amount_cr, last_price, prev_day_last_price, last_price_change_pct, close_price,
  prev_close, close_change_pct, total_shares, pct_of_total_shares, day_volume,
  pct_of_day_volume, delivery_pct, remarks

Sources (all NSE, end of day): the bulk / block deal report, the full daily price file
(sec_bhavdata_full, which also has the delivery %), and each company's issued share count
(from its quote page, cached in data/shares_outstanding.json). investor_type (FII / DII /
Other / Individual) is a guess from the investor's name. Run on your own computer: NSE blocks
cloud servers. live_board.py --publish runs this for you every trading evening.
"""
import csv
import datetime as dt
import io
import json
import os
import subprocess
import sys
import time
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fetch_data as F  # noqa: E402
from live_board import group_of, git_identity  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
HISTORY = os.path.join(DATA, "deals_history.csv")
SHARES_CACHE = os.path.join(DATA, "shares_outstanding.json")
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
COLUMNS = ["date", "deal_type", "symbol", "company", "investor", "investor_type", "action", "shares",
           "deal_price", "amount_rs", "amount_cr", "last_price", "prev_day_last_price", "last_price_change_pct",
           "close_price", "prev_close", "close_change_pct", "total_shares", "pct_of_total_shares",
           "day_volume", "pct_of_day_volume", "delivery_pct", "remarks", "source"]
HISTORY_SRC, SAME_DAY_SRC = "NSE history", "NSE same-day list"
CAPPED_SRC = "NSE history (first 70 only)"   # NSE cut the list short; re-checked later
RECHECK_DAYS = 14   # days saved from the same-day list are re-checked against NSE history for this long
TODAY_URL = "https://www.nseindia.com/api/snapshot-capital-market-largedeal"
DEALS_URL = "https://www.nseindia.com/api/historicalOR/bulk-block-short-deals?optionType={}&from={}&to={}"
BHAV_URLS = ["https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_{}.csv",
             "https://archives.nseindia.com/products/content/sec_bhavdata_full_{}.csv"]
QUOTE_URLS = ["https://www.nseindia.com/api/NextApi/apiClient/GetQuoteApi?functionName=getSymbolData"
              "&marketType=N&series={series}&symbol={sym}",
              "https://www.nseindia.com/api/quote-equity?symbol={sym}"]
SHARES_MAX_AGE_DAYS = 60


def num(x):
    try:
        v = float(str(x).replace(",", "").strip())
        return v
    except (TypeError, ValueError):
        return None


def r2(x, d=2):
    return "" if x is None else round(x, d)


def ddmmyyyy(d):
    return d.strftime("%d-%m-%Y")


def is_404(exc):
    return "404" in str(exc)


# ---------- sources ----------
CAP = 70            # NSE's history list returns at most this many rows per request
_csv_ok = None      # does NSE's CSV download (no row limit, we hope) work from this connection?


def deal(kind, sym, company, investor, side, qty, price, remarks, source):
    return {
        "deal_type": kind, "symbol": (sym or "").strip(), "company": (company or "").strip(),
        "investor": " ".join(str(investor or "").split()),
        "action": "BUY" if str(side or "").strip().upper().startswith("B") else "SELL",
        "shares": num(qty), "deal_price": num(price),
        "remarks": "" if str(remarks or "").strip() in ("", "-") else str(remarks).strip(), "source": source,
    }


def history_csv(option, kind, d):
    """The same report as NSE's website "Download (.csv)" button. None if that doesn't work here."""
    global _csv_ok
    if _csv_ok is False:
        return None
    try:
        raw = F.get(DEALS_URL.format(option, ddmmyyyy(d), ddmmyyyy(d)) + "&csv=true")
        # F.get returns bytes; decode first (calling .lstrip on bytes raised an error, which silently
        # sent every day to the 70-row JSON list instead).
        text = (raw.decode("utf-8-sig", errors="replace") if isinstance(raw, bytes) else raw).lstrip("\ufeff")
        table = list(csv.reader(io.StringIO(text)))
        head = [h.strip().lower() for h in table[0]] if table else []
        col = lambda *words: next(i for i, h in enumerate(head) if all(w in h for w in words))
        idx = {"sym": col("symbol"), "name": col("security"), "client": col("client"), "side": col("buy"),
               "qty": col("quantity"), "price": col("price"), "remarks": col("remark")}
    except Exception:
        if _csv_ok is None:
            _csv_ok = False
        return None
    _csv_ok = True
    rows = [r for r in table[1:] if len(r) > max(idx.values()) and r[idx["sym"]].strip()]
    return [deal(kind, r[idx["sym"]], r[idx["name"]], r[idx["client"]], r[idx["side"]], r[idx["qty"]],
                 r[idx["price"]], r[idx["remarks"]], HISTORY_SRC) for r in rows]


def history_json(option, kind, d):
    try:
        raw = json.loads(F.get(DEALS_URL.format(option, ddmmyyyy(d), ddmmyyyy(d))))
    except Exception as exc:
        if is_404(exc):
            return []
        raise
    rows = raw.get("data", []) if isinstance(raw, dict) else raw
    src = CAPPED_SRC if len(rows) >= CAP else HISTORY_SRC
    return [deal(kind, r.get("BD_SYMBOL"), r.get("BD_SCRIP_NAME"), r.get("BD_CLIENT_NAME"), r.get("BD_BUY_SELL"),
                 r.get("BD_QTY_TRD"), r.get("BD_TP_WATP"), r.get("BD_REMARKS"), src) for r in rows]


def fetch_deals(start, end, log=print):
    """Bulk and block deals for each weekday in [start, end], grouped by date. One day per request,
    because NSE's history list stops at 70 rows per request."""
    out = {}
    days = [start + dt.timedelta(days=i) for i in range((end - start).days + 1)]
    days = [d for d in days if d.weekday() < 5]
    for n, d in enumerate(days, 1):
        for option, kind in (("bulk_deals", "Bulk"), ("block_deals", "Block")):
            rows = history_csv(option, kind, d)
            if rows is None:
                rows = history_json(option, kind, d)
            if rows:
                out.setdefault(d, []).extend(rows)
            time.sleep(0.7)
        if len(days) > 15 and n % 20 == 0:
            log(f"  …fetched deals for {n} of {len(days)} weekdays")
    try:                                              # the same-day list is complete for the latest day
        add_latest_day(out, start, end)
    except Exception:
        pass
    return out


def add_latest_day(out, start, end):
    """Fill the latest trading day from NSE's same-day deals list when the history doesn't have it yet."""
    raw = json.loads(F.get(TODAY_URL))
    d = dt.datetime.strptime(str(raw.get("as_on_date")).title(), "%d-%b-%Y").date()
    if not (start <= d <= end):
        return
    rows = [deal(kind, r.get("symbol"), r.get("name"), r.get("clientName"), r.get("buySell"), r.get("qty"),
                 r.get("watp"), r.get("remarks"), SAME_DAY_SRC)
            for field, kind in (("BULK_DEALS_DATA", "Bulk"), ("BLOCK_DEALS_DATA", "Block")) for r in raw.get(field) or []]
    have = out.get(d, [])
    if len(rows) > len(have) or any(x["source"] == CAPPED_SRC for x in have) and len(rows) >= len(have):
        out[d] = rows


_bhav = {}


def bhav(d):
    """NSE's full price file for one day: {symbol: row}, or None if there was no trading (holiday / weekend)."""
    if d in _bhav:
        return _bhav[d]
    if d.weekday() >= 5:
        _bhav[d] = None
        return None
    last = None
    for url in BHAV_URLS:
        try:
            text = F.get(url.format(d.strftime("%d%m%Y")), kind="page").decode("utf-8-sig", errors="replace")
            break
        except Exception as exc:
            last = exc
    else:
        if last and is_404(last):
            _bhav[d] = None
            return None
        raise RuntimeError(f"price file for {d}: {last}")
    rows = {}
    for r in csv.DictReader(io.StringIO(text)):
        r = {k.strip().upper(): (v or "").strip() for k, v in r.items() if k}
        sym, series = r.get("SYMBOL"), r.get("SERIES")
        if not sym:
            continue
        # Prefer the regular EQ line when a stock trades in several series.
        if sym not in rows or series == "EQ":
            rows[sym] = r
    _bhav[d] = rows
    time.sleep(0.5)
    return rows


def previous_session(d):
    for back in range(1, 12):
        p = d - dt.timedelta(days=back)
        if bhav(p):
            return p
    return None


def load_shares_cache():
    try:
        with open(SHARES_CACHE) as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def total_shares(sym, series, cache):
    """Issued share count, from NSE's quote page, cached for SHARES_MAX_AGE_DAYS."""
    hit = cache.get(sym)
    today = dt.date.today().isoformat()
    if hit and (dt.date.today() - dt.date.fromisoformat(hit["at"])).days < SHARES_MAX_AGE_DAYS:
        return hit["shares"]
    for url in QUOTE_URLS:
        try:
            q = json.loads(F.get(url.format(sym=urllib.parse.quote(sym), series=urllib.parse.quote(series or "EQ"))))
        except Exception:
            continue
        if "equityResponse" in q:
            q = q["equityResponse"][0] if q["equityResponse"] else {}
        size = num((q.get("tradeInfo") or {}).get("issuedSize") or (q.get("securityInfo") or {}).get("issuedSize"))
        if size:
            cache[sym] = {"shares": size, "at": today}
            time.sleep(0.4)
            return size
    return hit["shares"] if hit else None


# ---------- build rows ----------
def rows_for_day(d, deals, cache):
    today_px = bhav(d)
    if not today_px:
        return None                          # no price file (yet): not a trading day, or too early
    prev_day = previous_session(d)
    prev_px = bhav(prev_day) if prev_day else {}
    out = []
    for x in deals:
        p = today_px.get(x["symbol"], {})
        pp = (prev_px or {}).get(x["symbol"], {})
        last, prev_last = num(p.get("LAST_PRICE")), num(pp.get("LAST_PRICE"))
        close, prev_close = num(p.get("CLOSE_PRICE")), num(p.get("PREV_CLOSE"))
        vol = num(p.get("TTL_TRD_QNTY"))
        shares, price = x["shares"], x["deal_price"]
        amount = shares * price if shares and price else None
        total = total_shares(x["symbol"], p.get("SERIES"), cache)
        out.append({
            "date": d.isoformat(), "deal_type": x["deal_type"], "symbol": x["symbol"], "company": x["company"],
            "investor": x["investor"], "investor_type": group_of(x["investor"]) or "Individual / other",
            "action": x["action"], "shares": int(shares) if shares else "", "deal_price": r2(price),
            "amount_rs": r2(amount), "amount_cr": r2(amount / 1e7 if amount else None, 4),
            "last_price": r2(last), "prev_day_last_price": r2(prev_last),
            "last_price_change_pct": r2((last - prev_last) / prev_last * 100 if last and prev_last else None, 3),
            "close_price": r2(close), "prev_close": r2(prev_close),
            "close_change_pct": r2((close - prev_close) / prev_close * 100 if close and prev_close else None, 3),
            "total_shares": int(total) if total else "",
            "pct_of_total_shares": r2(shares / total * 100 if shares and total else None, 4),
            "day_volume": int(vol) if vol else "",
            "pct_of_day_volume": r2(shares / vol * 100 if shares and vol else None, 3),
            "delivery_pct": r2(num(p.get("DELIV_PER"))), "remarks": x["remarks"],
            "source": x.get("source", HISTORY_SRC),
        })
    out.sort(key=lambda r: -(r["amount_rs"] or 0))
    return out


def key(r):
    return (r["date"], r["deal_type"], r["symbol"], r["investor"], r["action"], str(r["shares"]), str(r["deal_price"]))


def load_history():
    if not os.path.exists(HISTORY):
        return []
    with open(HISTORY, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def save_history(rows):
    rows.sort(key=lambda r: (r["date"], -(num(r["amount_rs"]) or 0)))
    os.makedirs(DATA, exist_ok=True)
    tmp = HISTORY + ".tmp"
    with open(tmp, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, HISTORY)


def better(new, old):
    """Should freshly fetched rows for a day replace the saved ones?"""
    if not old:
        return True
    if len(new) != len(old):
        return len(new) > len(old)                   # more rows = fewer missed deals
    rank = {CAPPED_SRC: 0, SAME_DAY_SRC: 1, HISTORY_SRC: 2}
    return rank.get(new[0]["source"], 2) > min(rank.get(r.get("source") or HISTORY_SRC, 2) for r in old)


def update(start=None, end=None, push=True, log=print):
    """Fetch every trading day in [start, end] (default: from the day after the last saved day to today) and
    save it, replacing a saved day only when the new fetch is fuller or more official. Days saved from NSE's
    same-day list, or cut short by NSE, are re-checked for RECHECK_DAYS. Returns the dates added or changed."""
    history = load_history()
    done_days = {r["date"] for r in history}
    today = dt.datetime.now(IST).date()
    end = end or today
    if start is None:
        last = max(done_days) if done_days else None
        start = dt.date.fromisoformat(last) + dt.timedelta(days=1) if last else end - dt.timedelta(days=6)
    recheck = sorted({dt.date.fromisoformat(r["date"]) for r in history
                      if r.get("source") in (SAME_DAY_SRC, CAPPED_SRC)
                      and dt.date.fromisoformat(r["date"]) >= today - dt.timedelta(days=RECHECK_DAYS)
                      and not start <= dt.date.fromisoformat(r["date"]) <= end})
    if start > end and not recheck:
        log("Deals tracker: already up to date.")
        return []
    F.warm_up_nse()
    by_day = {}
    if start <= end:
        log(f"Deals tracker: fetching deals {ddmmyyyy(start)} to {ddmmyyyy(end)}…")
        by_day.update(fetch_deals(start, end, log))
    if recheck:
        log(f"Deals tracker: re-checking {', '.join(d.isoformat() for d in recheck)}…")
        for d in recheck:
            by_day.update(fetch_deals(d, d, log))
    if _csv_ok is not None:
        log("  NSE's CSV download " + ("worked (complete lists)." if _csv_ok else
                                       "didn't work here; using NSE's list, which stops at 70 rows a day."))
    cache = load_shares_cache()
    changed_days, added, replaced = [], 0, 0
    for d in sorted(by_day):
        iso = d.isoformat()
        old = [r for r in history if r["date"] == iso]
        rows = rows_for_day(d, by_day[d], cache)
        if rows is None:
            log(f"  {d}: deals found but NSE's price file isn't out yet; will retry later")
            continue
        if not rows or not better(rows, old):
            if old and start <= d <= end:
                log(f"  {d}: {len(rows)} deals; kept the {len(old)} already saved")
            continue
        history = [r for r in history if r["date"] != iso] + [{k: str(v) for k, v in r.items()} for r in rows]
        changed_days.append(d)
        if old:
            replaced += 1
        else:
            added += len(rows)
        src = rows[0]["source"]
        note = ("  [NSE's same-day list; re-checked later]" if src == SAME_DAY_SRC else
                "  [NSE stopped at 70; this day may be incomplete, re-checked later]" if any(
                    r["source"] == CAPPED_SRC for r in rows) else "")
        log(f"  {d}: {len(rows)} deals" + (f" (was {len(old)})" if old else "") + note)
    os.makedirs(DATA, exist_ok=True)
    with open(SHARES_CACHE, "w") as fh:
        json.dump(cache, fh, indent=0, sort_keys=True)
    if added or replaced:
        save_history(history)
        log(f"Deals tracker: saved {added} new rows" + (f", updated {replaced} saved day(s)" if replaced else "")
            + f" in data/deals_history.csv ({len(history)} in total).")
    else:
        log("Deals tracker: nothing new.")
    if push and os.path.exists(HISTORY):              # also pushes rows saved by an earlier run that failed to push
        days = ", ".join(d.isoformat() for d in changed_days[-3:]) or "catch-up"
        commit_and_push(f"Deals tracker: {days}", log)
    return changed_days


def git(*args):
    env = {**os.environ, **git_identity()}             # works even if git has no name/email set
    r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=300, env=env)
    if r.returncode:
        raise RuntimeError((r.stderr or r.stdout).strip()[:300])
    return r.stdout.strip()


def commit_and_push(message, log=print):
    git("add", "data/deals_history.csv", "data/shares_outstanding.json")
    if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=ROOT).returncode == 0:
        return
    git("commit", "-m", message)
    git("pull", "--rebase", "--autostash", "-q")
    git("push", "-q")
    log("Deals tracker: pushed to GitHub. The website's tracker page updates in about a minute.")


def parse_date(s):
    return dt.datetime.strptime(s, "%d-%m-%Y").date()


def main():
    args = sys.argv[1:]
    start = parse_date(args[args.index("--from") + 1]) if "--from" in args else None
    end = parse_date(args[args.index("--to") + 1]) if "--to" in args else None
    update(start, end, push="--no-push" not in args)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"Deals tracker FAILED: {exc}", file=sys.stderr)
        sys.exit(1)
