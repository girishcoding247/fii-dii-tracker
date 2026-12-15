#!/usr/bin/env python3
"""
Fetch FII/DII activity and per-company shareholding for NSE-listed companies.

Outputs (written into ../data/):
  daily.json     – daily FII and DII cash-market buy / sell / net (Rs crore), history merged by date
  companies.json – per-company FII and DII holding % and the change vs the previous quarter

Standard library only, so it runs on a bare GitHub Actions runner with no pip install.
NSE needs a browser-like session: we first load the homepage to get cookies, then call the API.
"""
import csv
import datetime as dt
import io
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from http.cookiejar import CookieJar

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
DELAY = float(os.environ.get("FETCH_DELAY", "0.3"))  # seconds each worker waits after a call
WORKERS = int(os.environ.get("FETCH_WORKERS", "4"))  # parallel NSE requests
MAX_COMPANIES = int(os.environ.get("MAX_COMPANIES", "0"))  # 0 = all (useful for testing)

opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))
opener.addheaders = [("User-Agent", UA), ("Accept", "application/json, text/plain, */*"),
                     ("Accept-Language", "en-US,en;q=0.9"), ("Referer", "https://www.nseindia.com/")]


def get(url, retries=3):
    last = None
    for attempt in range(retries):
        try:
            with opener.open(url, timeout=30) as r:
                return r.read()
        except Exception as exc:  # network / 401 / 403 from NSE
            last = exc
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"GET failed {url}: {last}")


def warm_up_nse():
    get("https://www.nseindia.com/")
    time.sleep(1)


def num(x):
    try:
        return float(str(x).replace(",", "").strip())
    except (TypeError, ValueError):
        return None


# ---------- 1. Daily FII / DII totals ----------
def fetch_daily():
    rows = json.loads(get("https://www.nseindia.com/api/fiidiiTradeReact"))
    day = {}
    for r in rows:
        cat = str(r.get("category", "")).upper()
        key = "fii" if "FII" in cat or "FPI" in cat else "dii" if "DII" in cat else None
        if not key:
            continue
        day.setdefault(r.get("date"), {})[key] = {
            "buy": num(r.get("buyValue")), "sell": num(r.get("sellValue")),
            "net": num(r.get("netValue")),
        }
    return day


def merge_daily(new):
    path = os.path.join(DATA, "daily.json")
    hist = {}
    if os.path.exists(path):
        with open(path) as f:
            hist = {row["date"]: row for row in json.load(f).get("rows", [])}
    for date, v in new.items():
        hist[date] = {"date": date, **v}
    rows = sorted(hist.values(), key=lambda r: dt.datetime.strptime(r["date"], "%d-%b-%Y"))
    with open(path, "w") as f:
        json.dump({"updated": dt.datetime.utcnow().isoformat() + "Z", "rows": rows}, f, indent=1)
    print(f"daily.json: {len(rows)} trading days")


# ---------- 2. Listed companies ----------
def fetch_company_list():
    # Official NSE equity master list (EQ series = regular equity shares)
    raw = get("https://archives.nseindia.com/content/equities/EQUITY_L.csv").decode("utf-8-sig")
    out = []
    for row in csv.DictReader(io.StringIO(raw)):
        row = {k.strip(): (v or "").strip() for k, v in row.items()}
        if row.get(" SERIES", row.get("SERIES", "")) != "EQ":
            continue
        out.append({"symbol": row["SYMBOL"], "name": row["NAME OF COMPANY"], "exchange": "NSE"})
    return out


# ---------- 3. Shareholding pattern per company ----------
def fetch_shareholding(symbol):
    """Returns the most recent two quarters of FII (FPI) and DII holding percentages."""
    q = urllib.parse.urlencode({"index": "equities", "symbol": symbol})
    data = json.loads(get(f"https://www.nseindia.com/api/corporate-share-holdings-master?{q}"))
    quarters = []
    for item in data if isinstance(data, list) else data.get("data", []):
        fii = num(item.get("pr_fii") or item.get("fii") or item.get("FII"))
        dii = num(item.get("pr_dii") or item.get("dii") or item.get("DII"))
        date = item.get("date") or item.get("period") or item.get("quarter")
        if date is None or (fii is None and dii is None):
            continue
        quarters.append({"quarter": date, "fii": fii, "dii": dii})
    if not quarters:
        return None
    # Keep the two most recent quarters, newest first
    quarters.sort(key=lambda q: q["quarter"], reverse=True)
    return quarters[:2]


def fetch_one(c):
    """Fetch one company's shareholding and build its output row. Runs in a worker thread."""
    try:
        qs = fetch_shareholding(c["symbol"])
    except Exception as exc:
        print(f"  skip {c['symbol']}: {exc}", file=sys.stderr)
        qs = None
    entry = {**c, "latest": None, "previous": None, "fii_change": None, "dii_change": None}
    if qs:
        entry["latest"] = qs[0]
        if len(qs) > 1:
            entry["previous"] = qs[1]
            if qs[0]["fii"] is not None and qs[1]["fii"] is not None:
                entry["fii_change"] = round(qs[0]["fii"] - qs[1]["fii"], 2)
            if qs[0]["dii"] is not None and qs[1]["dii"] is not None:
                entry["dii_change"] = round(qs[0]["dii"] - qs[1]["dii"], 2)
    time.sleep(DELAY)  # per-worker pause keeps the combined request rate polite
    return entry


def build_companies(company_list):
    total = len(company_list)
    # ex.map keeps results in the same order as company_list
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        out = []
        for i, entry in enumerate(pool.map(fetch_one, company_list), 1):
            out.append(entry)
            if i % 100 == 0:
                print(f"  {i}/{total} companies")
    return out


def main():
    os.makedirs(DATA, exist_ok=True)
    warm_up_nse()

    merge_daily(fetch_daily())

    companies = fetch_company_list()
    if MAX_COMPANIES:
        companies = companies[:MAX_COMPANIES]
    print(f"NSE equity list: {len(companies)} companies")
    rows = build_companies(companies)
    with_data = sum(1 for r in rows if r["latest"])
    with open(os.path.join(DATA, "companies.json"), "w") as f:
        json.dump({"updated": dt.datetime.utcnow().isoformat() + "Z",
                   "count": len(rows), "with_shareholding": with_data, "rows": rows}, f)
    print(f"companies.json: {with_data}/{len(rows)} with shareholding data")


if __name__ == "__main__":
    main()
