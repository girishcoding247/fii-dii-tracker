#!/usr/bin/env python3
"""
Fetch FII/DII activity and per-company shareholding for NSE-listed companies.

Outputs (written into ../data/):
  daily.json     – daily FII and DII cash-market buy / sell / net (Rs crore), history merged by date
  companies.json – per-company FII and DII holding % and the change vs the previous quarter

Standard library only (plus the system curl as a fallback), no pip install needed.
NSE needs a browser-like session: we first visit NSE pages to get cookies, then call the API.

  python scripts/fetch_data.py --check   # 10-second connection test, writes nothing
"""
import csv
import datetime as dt
import gzip
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from concurrent.futures import ThreadPoolExecutor
from http.cookiejar import CookieJar

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
DELAY = float(os.environ.get("FETCH_DELAY", "0.5"))  # seconds each worker waits after a call
WORKERS = int(os.environ.get("FETCH_WORKERS", "3"))  # parallel company requests
MAX_COMPANIES = int(os.environ.get("MAX_COMPANIES", "0"))  # 0 = all (useful for testing)

# ---------- HTTP layer ----------
# NSE sits behind bot protection that rejects requests which don't look like a real browser.
# We send the same headers Chrome sends, keep cookies between calls, and if Python's own HTTP
# client is still refused (403), fall back to the system curl (built into Windows 10+), whose
# network stack looks different to the server.
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
COMMON = {
    "User-Agent": UA,
    "Accept-Language": "en-IN,en-GB;q=0.9,en-US;q=0.8,en;q=0.7",
    "Accept-Encoding": "gzip, deflate",  # no brotli: the standard library cannot decode it
    "Connection": "keep-alive",
    "sec-ch-ua": '"Google Chrome";v="131", "Chromium";v="131", "Not_A Brand";v="24"',
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": '"Windows"',
}
PAGE = {  # a normal page load (address bar navigation)
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Upgrade-Insecure-Requests": "1",
    "Sec-Fetch-Dest": "document", "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none", "Sec-Fetch-User": "?1",
}
API = {  # a script on an NSE page calling NSE's API
    "Accept": "application/json, text/plain, */*",
    "Referer": "https://www.nseindia.com/reports/fii-dii",
    "X-Requested-With": "XMLHttpRequest",
    "Sec-Fetch-Dest": "empty", "Sec-Fetch-Mode": "cors", "Sec-Fetch-Site": "same-origin",
}

_jar = CookieJar()
_opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(_jar))
_curl = shutil.which("curl.exe") or shutil.which("curl")
_curl_jar = os.path.join(tempfile.gettempdir(), "fii_dii_nse_cookies.txt")
_use_curl = os.environ.get("NSE_USE_CURL") == "1"


class HTTPStatus(Exception):
    def __init__(self, code, url):
        super().__init__(f"HTTP {code} for {url}")
        self.code = code


def _decode(body, encoding):
    if encoding == "gzip":
        return gzip.decompress(body)
    if encoding == "deflate":
        try:
            return zlib.decompress(body)
        except zlib.error:
            return zlib.decompress(body, -zlib.MAX_WBITS)
    return body


def _get_urllib(url, headers):
    req = urllib.request.Request(url, headers={**COMMON, **headers})
    try:
        with _opener.open(req, timeout=30) as r:
            return _decode(r.read(), r.headers.get("Content-Encoding", ""))
    except urllib.error.HTTPError as exc:
        raise HTTPStatus(exc.code, url) from None


_lock = threading.Lock()   # one thread at a time may switch to curl / refresh cookies


def _get_curl(url, headers, save_cookies=None):
    if not _curl:
        raise RuntimeError("curl not found on this computer")
    fd, out = tempfile.mkstemp()
    os.close(fd)
    try:
        cmd = [_curl, "-s", "-L", "--compressed", "--max-time", "30", "-b", _curl_jar, "-o", out, "-w", "%{http_code}"]
        # Only the main thread updates the cookie file; helper threads (parallel downloads) just read it,
        # so several curl processes never write the same file at once.
        if save_cookies or (save_cookies is None and threading.current_thread() is threading.main_thread()):
            cmd += ["-c", _curl_jar]
        for k, v in {**COMMON, **headers}.items():
            if k != "Accept-Encoding":  # --compressed sets it
                cmd += ["-H", f"{k}: {v}"]
        res = subprocess.run(cmd + [url], capture_output=True, text=True)
        code = int((res.stdout or "0").strip() or 0)
        if code != 200:
            raise HTTPStatus(code, url)
        with open(out, "rb") as f:
            return f.read()
    finally:
        os.remove(out)


def get(url, kind="api", retries=3):
    """GET a URL like a browser would. kind='page' for HTML pages, 'api' for NSE's JSON API."""
    global _use_curl
    headers = PAGE if kind == "page" else API
    last = None
    for attempt in range(retries):
        try:
            if _use_curl:
                return _get_curl(url, headers)
            return _get_urllib(url, headers)
        except HTTPStatus as exc:
            last = exc
            if exc.code == 404:
                break
            if exc.code in (401, 403) and _curl:
                with _lock:                          # parallel threads: only the first one switches
                    if not _use_curl:
                        print(f"  Python's HTTP client got {exc.code}; switching to curl", file=sys.stderr)
                        _use_curl = True
                        warm_up_nse()
                if attempt == 0:
                    continue
        except Exception as exc:  # network errors, timeouts
            last = exc
        time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"GET failed {url}: {last}")


def warm_up_nse():
    """Visit pages the way a person would, to collect NSE's session cookies. Failures are not fatal."""
    for page in ("https://www.nseindia.com/", "https://www.nseindia.com/reports/fii-dii"):
        try:
            if _use_curl:
                _get_curl(page, PAGE, save_cookies=True)
            else:
                _get_urllib(page, PAGE)
        except Exception as exc:
            print(f"  warm-up {page}: {exc}", file=sys.stderr)
        time.sleep(1)


def check():
    """Quick connection test: does NSE answer, and which method works? Writes nothing."""
    global _use_curl
    url = "https://www.nseindia.com/api/fiidiiTradeReact"
    methods = [("python", False)] + ([("curl", True)] if _curl else [])
    ok = False
    for name, flag in methods:
        _use_curl = flag
        warm_up_nse()
        try:
            rows = json.loads((_get_curl if flag else _get_urllib)(url, API))
            print(f"{name}: OK, {len(rows)} rows. Example: {rows[0] if rows else '-'}")
            ok = True
        except Exception as exc:
            print(f"{name}: FAILED ({exc})")
    if not _curl:
        print("curl: not installed, not tried")
    sys.exit(0 if ok else 1)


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
    raw = get("https://archives.nseindia.com/content/equities/EQUITY_L.csv", kind="page").decode("utf-8-sig")
    out = []
    for row in csv.DictReader(io.StringIO(raw)):
        row = {k.strip(): (v or "").strip() for k, v in row.items()}
        if row.get("SERIES", "") != "EQ":
            continue
        out.append({"symbol": row["SYMBOL"], "name": row["NAME OF COMPANY"], "exchange": "NSE"})
    return out


# ---------- 3. Shareholding pattern per company ----------
# NSE's shareholding API only gives promoter and public totals. The FII and DII split is in each
# quarter's XBRL filing (about 500 KB). Parsed filings are cached in data/shp_cache.json, keyed by
# filing URL, so each filing is downloaded once; later runs only fetch new quarters.
CACHE_PATH = os.path.join(DATA, "shp_cache.json")
CACHE_LOCK = threading.Lock()  # guards cache and used while workers run in parallel
PCT = "ShareholdingAsAPercentageOfTotalNumberOfShares"  # stored as a fraction, e.g. 0.1598
FPI_MEMBERS = ("InstitutionsForeignPortfolioInvestorCategoryOneMember",
               "InstitutionsForeignPortfolioInvestorCategoryTwoMember")
FOREIGN_TOTAL = "InstitutionsForeignMember"   # fallback when a filing has no FPI rows
DOMESTIC_TOTAL = "InstitutionsDomesticMember"
PROMOTER = "ShareholdingOfPromoterAndPromoterGroupMember"
PUBLIC = "PublicShareholdingMember"


def _local(tag):
    return tag.rsplit("}", 1)[-1]


def parse_shp_xbrl(xml_bytes):
    """FII, DII, promoter and public holding (in %) from one shareholding-pattern XBRL filing."""
    import xml.etree.ElementTree as ET
    root = ET.fromstring(xml_bytes)
    members = {}  # context id -> category names
    for ctx in root.iter():
        if _local(ctx.tag) == "context":
            members[ctx.get("id")] = [(m.text or "").strip().split(":")[-1]
                                      for m in ctx.iter() if _local(m.tag) == "explicitMember"]
    by_member = {}
    for el in root.iter():
        if _local(el.tag) != PCT or not el.get("contextRef"):
            continue
        mem = members.get(el.get("contextRef"), [])
        if len(mem) == 1 and mem[0] not in by_member:  # one category, the summary row
            by_member[mem[0]] = num(el.text)

    def pct(*names):
        vals = [by_member[n] for n in names if by_member.get(n) is not None]
        return round(sum(vals) * 100, 2) if vals else None

    fii = pct(*FPI_MEMBERS)
    if fii is None:
        fii = pct(FOREIGN_TOTAL)
    return {"fii": fii, "dii": pct(DOMESTIC_TOTAL),
            "promoter": pct(PROMOTER), "public": pct(PUBLIC)}


def _quarter_date(item):
    try:
        return dt.datetime.strptime(item["date"], "%d-%b-%Y")
    except (KeyError, TypeError, ValueError):
        return None


def _broadcast(item):
    try:
        return dt.datetime.strptime(item.get("broadcastDate") or "", "%d-%b-%Y %H:%M:%S")
    except ValueError:
        return dt.datetime.min


def fetch_shareholding(symbol, cache, used):
    """The two most recent quarters of FII and DII holding %, newest first, or None."""
    q = urllib.parse.urlencode({"index": "equities", "symbol": symbol})
    data = json.loads(get(f"https://www.nseindia.com/api/corporate-share-holdings-master?{q}"))
    items = [i for i in (data if isinstance(data, list) else data.get("data", []))
             if _quarter_date(i) and i.get("xbrl")]
    # Newest quarter first; within a quarter, the latest (possibly revised) filing first
    items.sort(key=lambda i: (_quarter_date(i), _broadcast(i)), reverse=True)
    picked, seen = [], set()
    for i in items:
        if _quarter_date(i) not in seen:
            seen.add(_quarter_date(i))
            picked.append(i)
        if len(picked) == 2:
            break
    quarters = []
    for i in picked:
        url = i["xbrl"]
        with CACHE_LOCK:
            parsed = cache.get(url)
        if parsed is None:
            # Two workers may fetch the same filing at once; the result is identical, so that is harmless
            parsed = parse_shp_xbrl(get(url, kind="page"))
            time.sleep(DELAY)
            with CACHE_LOCK:
                cache[url] = parsed
        with CACHE_LOCK:
            used.add(url)
        quarters.append({"quarter": _quarter_date(i).strftime("%d-%b-%Y"), **parsed})
    return quarters or None


def _load_cache():
    try:
        with open(CACHE_PATH) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _save_cache(cache, keep=None):
    if keep is not None:
        cache = {k: v for k, v in cache.items() if k in keep}
    with open(CACHE_PATH, "w") as f:
        json.dump(cache, f, separators=(",", ":"))


def build_companies(company_list, prune=False):
    cache, used = _load_cache(), set()
    total = len(company_list)
    started = time.time()

    def one(c):
        try:
            qs = fetch_shareholding(c["symbol"], cache, used)
        except Exception as exc:
            print(f"  skip {c['symbol']}: {exc}", file=sys.stderr)
            qs = None
        entry = {**c, "latest": None, "previous": None, "fii_change": None, "dii_change": None}
        if qs:
            entry["latest"] = qs[0]
            if len(qs) > 1:
                entry["previous"] = qs[1]
                for k in ("fii", "dii"):
                    if qs[0][k] is not None and qs[1][k] is not None:
                        entry[f"{k}_change"] = round(qs[0][k] - qs[1][k], 2)
        time.sleep(DELAY)
        return entry

    out = []
    # pool.map yields results in company order, so the output order is unchanged
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        for i, entry in enumerate(pool.map(one, company_list), 1):
            out.append(entry)
            if i % 50 == 0 or i == total:
                mins = (time.time() - started) / 60
                print(f"  {i}/{total} companies, {mins:.0f} min")
                with CACHE_LOCK:
                    _save_cache(cache)  # progress survives an interrupted run
    with CACHE_LOCK:
        _save_cache(cache, keep=used if prune else None)  # full runs drop filings no longer needed
    return out


def main():
    os.makedirs(DATA, exist_ok=True)
    warm_up_nse()

    merge_daily(fetch_daily())

    companies = fetch_company_list()
    only = [s.strip().upper() for s in os.environ.get("SYMBOLS", "").split(",") if s.strip()]
    if only:
        companies = [c for c in companies if c["symbol"] in only]
    if MAX_COMPANIES:
        companies = companies[:MAX_COMPANIES]
    print(f"NSE equity list: {len(companies)} companies")
    rows = build_companies(companies, prune=not (only or MAX_COMPANIES))
    with_data = sum(1 for r in rows if r["latest"])
    with open(os.path.join(DATA, "companies.json"), "w") as f:
        json.dump({"updated": dt.datetime.utcnow().isoformat() + "Z",
                   "count": len(rows), "with_shareholding": with_data, "rows": rows}, f)
    print(f"companies.json: {with_data}/{len(rows)} with shareholding data")


if __name__ == "__main__":
    if "--check" in sys.argv:
        check()
    main()
