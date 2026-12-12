#!/usr/bin/env python3
"""
Live F&O market board, run on YOUR computer (NSE answers home connections, not cloud servers).

  python scripts/live_board.py          # start, then open http://localhost:8800 (flows; /prices.html for prices)
  python scripts/live_board.py --check  # test each data source once and print what it returns
  python scripts/live_board.py --publish  # also push a snapshot to GitHub every few minutes, so anyone
                                          # can open the board on the GitHub Pages site, and save each
                                          # trading day's deals to data/deals_history.csv (deals_tracker.py)

Polls NSE every 30 seconds during market hours (9:15-15:30 IST, Mon-Fri) for every stock in the
F&O list: price, % change, volume and traded value. Also polls NSE's block and bulk deals (large
trades that name the buyer or seller) and Yahoo Finance intraday charts for the top movers.
Listens on 127.0.0.1 only, so nothing is exposed to your network. Standard library only.
"""
import datetime as dt
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fetch_data as F  # noqa: E402  (reuses its browser-like NSE session and curl fallback)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE_DIR = os.path.join(ROOT, "live")
PORT = int(os.environ.get("LIVE_PORT", "8800"))
PUBLISH_EVERY = int(os.environ.get("LIVE_PUBLISH_SECONDS", "180"))   # during market hours
PUBLISH_IDLE = 1800                                                  # outside them, if anything changed
PUBLISH_BRANCH = "live-data"
WATCH = "https://www.nseindia.com/api/NextApi/apiClient/marketWatchApi?functionName=getIndicesData&symbol="
OLD_INDEX = "https://www.nseindia.com/api/equity-stockIndices?index="
OLD_SPECIAL = "https://www.nseindia.com/api/equity-stockIndex?index="
q = urllib.parse.quote
# NSE has no single live list of every stock, so the board merges four lists each round
# (each with a fallback address): together they cover nearly all money traded on NSE.
SOURCES = [
    # Nifty 500 + Nifty Microcap 250 = the 750 stocks of NSE's "Nifty Total Market" (which NSE doesn't serve).
    ("Nifty 500", "NIFTY 500", [WATCH + q("NIFTY 500"), OLD_INDEX + q("NIFTY 500"), OLD_SPECIAL + q("NIFTY 500")]),
    ("Microcap 250", "NIFTY MICROCAP 250",
     [WATCH + q("NIFTY MICROCAP 250"), OLD_INDEX + q("NIFTY MICROCAP 250"), OLD_SPECIAL + q("NIFTY MICROCAP 250")]),
    ("F&O", "SECURITIES IN F&O", [WATCH + q("SECURITIES IN F&O"), OLD_SPECIAL + q("SECURITIES IN F&O")]),
    ("SME", "", ["https://www.nseindia.com/api/live-analysis-emerge"]),
    # "Permitted to Trade" = stocks listed on other exchanges (mostly BSE) that also trade on NSE.
    ("Permitted to trade", "PERMITTED TO TRADE", [WATCH + q("PERMITTED TO TRADE"), OLD_SPECIAL + q("PERMITTED TO TRADE")]),
]
FNO_URL = next(urls[0] for name, _, urls in SOURCES if name == "F&O")
SERIES = {"EQ", "BE", "BZ", "SM", "ST"}   # regular, trade-for-trade and SME equity
DEALS_URL = "https://www.nseindia.com/api/snapshot-capital-market-largedeal"
YAHOO_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{}.NS?interval=5m&range=1d"
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
TRAIL_POINTS = 60          # recent price points kept per stock for tile sparklines
SNAP_TRAIL = 24            # of those, how many go into the published snapshot (keeps it small)
INSTITUTION = re.compile(
    r"FUND|MUTUAL|\bMF\b|INSURANCE|ASSURANCE|\bBANK|PENSION|PROVIDENT|INVESTMENT|ASSET|CAPITAL|SECURITIES|"
    r"TRUST|\bPLC\b|\bPTE\b|\bLLC\b|\bLP\b|\bS\.?A\.?\b|SOCIETE|MORGAN|GOLDMAN|CITIGROUP|BNP|BOFA|MERRILL|"
    r"NOMURA|VANGUARD|BLACKROCK|GOVERNMENT|SOVEREIGN|PORTFOLIO|HOLDINGS|PARTNERS|MASTER|OPPORTUNIT", re.I)
# Deals name the client but not its type, so FII vs DII is a guess from the name: a mutual fund or
# Indian insurer is domestic, then foreign markers win (Norges Bank's pension fund is foreign).
DOMESTIC_FIRST = re.compile(r"MUTUAL FUND|\bMF\b|A/C .*SCHEME|INSURANCE|LIFE INSURANCE CORPORATION", re.I)
DOMESTIC = re.compile(
    r"MUTUAL FUND|\bMF\b|A/C .*SCHEME|INSURANCE|ASSURANCE|PENSION|PROVIDENT|EMPLOYEES|\bLIC\b|"
    r"\bAIF\b|ALTERNATIVE INVESTMENT|\bBANK OF INDIA\b|STATE BANK", re.I)
FOREIGN = re.compile(
    r"\bPTE\b|\bPLC\b|\bLLC\b|\bL\.?P\.?$|\bLP\b|\bINC\b|\bSICAV\b|\bS\.?A\.?\b|\bAG\b|\bGMBH\b|\bN\.?V\.?\b|"
    r"SINGAPORE|MAURITIUS|CAYMAN|LUXEMBOURG|IRELAND|NETHERLANDS|HONG KONG|ABU DHABI|NORGES|FOREIGN|\bFPI\b|"
    r"SOCIETE GENERALE|BNP PARIBAS|MORGAN STANLEY|GOLDMAN SACHS|CITIGROUP|MERRILL|NOMURA|VANGUARD|BLACKROCK|"
    r"JPMORGAN|J\.P\. MORGAN|UBS|BARCLAYS|HSBC GLOBAL|ISHARES|GOVERNMENT OF", re.I)

STATE = {"stocks": {}, "trail": {}, "deals": [], "intraday": {}, "updated": None, "deals_updated": None,
         "error": None, "deals_error": None, "deals_date": None, "totals": None, "rounds": 0,
         "universe": None}
LOCK = threading.Lock()


def market_open(now=None):
    now = now or dt.datetime.now(IST)
    t = now.hour * 60 + now.minute
    return now.weekday() < 5 and 9 * 60 + 15 <= t <= 15 * 60 + 30


def f(x):
    try:
        return float(str(x).replace(",", ""))
    except (TypeError, ValueError):
        return None


def group_of(client):
    """FII, DII, Other (an institution of unclear type) or None (looks like a person or small firm)."""
    if DOMESTIC_FIRST.search(client):
        return "DII"
    if FOREIGN.search(client):
        return "FII"
    if DOMESTIC.search(client):
        return "DII"
    return "Other" if INSTITUTION.search(client) else None


# ---------- data sources ----------
def parse_stocks(d, index_name=""):
    rows = d["data"]["data"] if isinstance(d.get("data"), dict) else d.get("data", [])
    out = {}
    for r in rows:
        sym = r.get("symbol")
        series = r.get("series") or (r.get("meta") or {}).get("series") or "EQ"
        if isinstance(series, list):
            series = series[0] if series else "EQ"
        if not sym or r.get("priority") == 1 or sym.upper() == index_name.upper() or series not in SERIES:
            continue
        name = r.get("companyName") or (r.get("meta") or {}).get("companyName") or sym
        out[sym] = {
            "sym": sym, "name": str(name).title(),
            "ltp": f(r.get("lastPrice")), "pct": f(r.get("pChange")), "chg": f(r.get("change")),
            "prev": f(r.get("previousClose")), "open": f(r.get("open")),
            "high": f(r.get("dayHigh")), "low": f(r.get("dayLow")),
            "volume": f(r.get("totalTradedVolume")) or 0,
            "value_cr": round((f(r.get("totalTradedValue")) or 0) / 1e7, 2),
        }
    return out


_works = {}   # source name -> index of the address that answered last time


def fetch_stocks():
    """Merge every list NSE answers. Returns (stocks, label). Raises only if all lists fail."""
    merged, got, errors = {}, [], []
    for name, index, urls in SOURCES:
        order = sorted(range(len(urls)), key=lambda i: i != _works.get(name, 0))
        last = None
        for i in order:
            try:
                rows = parse_stocks(json.loads(F.get(urls[i])), index)
                if not rows:
                    raise ValueError("empty list")
            except Exception as exc:
                last = f"{name}: {str(exc)[:100]}"
                continue
            _works[name] = i
            for sym, row in rows.items():
                merged.setdefault(sym, row)
            got.append(f"{name} {len(rows)}")
            last = None
            break
        if last:
            errors.append(last)
    if not merged:
        raise RuntimeError(" | ".join(errors))
    fetch_stocks.last = (got, errors)
    return merged, "NSE stocks"


def fetch_fno():
    return parse_stocks(json.loads(F.get(FNO_URL)), "SECURITIES IN F&O")


def fetch_deals():
    """Block and bulk deals reported today: large trades that name the client. Returns (deals, as-of date)."""
    d = json.loads(F.get(DEALS_URL))
    date = next((str(v) for k, v in d.items() if "date" in k.lower() and isinstance(v, (str, int))), None)
    out = []
    for key, kind in (("BLOCK_DEALS_DATA", "Block"), ("BULK_DEALS_DATA", "Bulk")):
        for r in d.get(key) or []:
            client = (r.get("clientName") or r.get("client_name") or "").strip()
            side = str(r.get("buySell") or r.get("buy_sell") or "").upper()
            qty, price = f(r.get("qty") or r.get("quantity")), f(r.get("watp") or r.get("price"))
            out.append({
                "kind": kind, "sym": r.get("symbol"), "name": (r.get("name") or "").title(),
                "client": client, "side": "BUY" if side.startswith("B") else "SELL" if side.startswith("S") else side,
                "qty": qty, "price": price,
                "value_cr": round(qty * price / 1e7, 2) if qty and price else None,
                "institution": bool(INSTITUTION.search(client)), "group": group_of(client),
            })
    out.sort(key=lambda x: x["value_cr"] or 0, reverse=True)
    return out, date


def fetch_totals():
    """Today's provisional FII and DII cash-market totals (NSE publishes them in the evening)."""
    days = F.fetch_daily()
    if not days:
        return None
    date = max(days, key=lambda d: dt.datetime.strptime(d, "%d-%b-%Y"))
    return {"date": date, **days[date]}


def fetch_intraday(sym):
    d = json.loads(F.get(YAHOO_URL.format(urllib.parse.quote(sym)), kind="page"))
    res = d["chart"]["result"][0]
    closes = res["indicators"]["quote"][0]["close"]
    return [[t, c] for t, c in zip(res["timestamp"], closes) if c is not None]


# ---------- polling loop ----------
def say(msg):
    print(f"{dt.datetime.now(IST):%H:%M:%S} {msg}", flush=True)


def report(label, err, seen={}):
    """Print a source's status when it changes, so problems show in this window."""
    if seen.get(label, "unset") != err:
        say(f"{label}: {'OK' if err is None else 'FAILED - ' + err}")
        seen[label] = err


def poll_forever():
    last_deals = last_warm = last_totals = 0
    while True:
        now = time.time()
        try:
            if now - last_warm > 600:
                F.warm_up_nse()
                last_warm = now
            stocks, universe = fetch_stocks()
            stamp = int(now)
            with LOCK:
                STATE["stocks"], STATE["universe"] = stocks, universe
                for s, v in stocks.items():
                    trail = STATE["trail"].setdefault(s, [])
                    if v["ltp"] is not None and (not trail or trail[-1][1] != v["ltp"]):
                        trail.append([stamp, v["ltp"]])
                        del trail[:-TRAIL_POINTS]
                STATE["updated"] = stamp
                STATE["error"] = None
            got, missed = fetch_stocks.last
            report(f"NSE prices: {len(stocks)} stocks ({', '.join(got)}"
                   + (f"; no answer for {', '.join(m.split(':')[0] for m in missed)}" if missed else "") + ")", None)
        except Exception as exc:
            with LOCK:
                STATE["error"] = str(exc)[:200]
            report("NSE prices", STATE["error"])
            last_warm = 0  # re-warm cookies on the next round
        if now - last_deals > 120:
            try:
                deals, date = fetch_deals()
                with LOCK:
                    STATE["deals"], STATE["deals_date"] = deals, date
                    STATE["deals_updated"], STATE["deals_error"] = int(now), None
                report(f"NSE block/bulk deals ({len(deals)} today)", None)
            except Exception as exc:
                with LOCK:
                    STATE["deals_error"] = str(exc)[:200]
                report("NSE block/bulk deals", STATE["deals_error"])
            last_deals = now
        if now - last_totals > 600:
            try:
                totals = fetch_totals()
                with LOCK:
                    STATE["totals"] = totals
                report("NSE FII/DII totals", None)
            except Exception as exc:
                report("NSE FII/DII totals", str(exc)[:200])
            last_totals = now
        refresh_intraday()
        with LOCK:
            STATE["rounds"] += 1
        time.sleep(30 if market_open() else 300)


def refresh_intraday():
    """Yahoo 5-minute charts for the current top 3 gainers and losers (cached 2 minutes)."""
    with LOCK:
        ranked = sorted((v for v in STATE["stocks"].values() if v["pct"] is not None), key=lambda v: v["pct"])
    leaders = [v["sym"] for v in ranked[-3:]] + [v["sym"] for v in ranked[:3]]
    for sym in leaders:
        with LOCK:
            cached = STATE["intraday"].get(sym)
        if cached and time.time() - cached["at"] < 120:
            continue
        try:
            series = fetch_intraday(sym)
        except Exception:
            series = None
        with LOCK:
            STATE["intraday"][sym] = {"at": time.time(), "series": series}


def snapshot(trail=TRAIL_POINTS):
    with LOCK:
        stocks = []
        for s, v in STATE["stocks"].items():
            row = dict(v)
            row["trail"] = [p[1] for p in STATE["trail"].get(s, [])][-trail:]
            intr = STATE["intraday"].get(s)
            if intr and intr["series"]:
                row["intraday"] = intr["series"]
            stocks.append(row)
        return {"updated": STATE["updated"], "market_open": market_open(), "error": STATE["error"],
                "stocks": stocks, "deals": STATE["deals"], "deals_updated": STATE["deals_updated"],
                "deals_error": STATE["deals_error"], "deals_date": STATE["deals_date"], "totals": STATE["totals"],
                "universe": STATE["universe"]}


# ---------- local web server ----------
TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css", ".js": "text/javascript",
         ".csv": "text/csv; charset=utf-8", ".json": "application/json"}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, code, body, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urllib.parse.urlparse(self.path).path
        if path == "/api/board":
            return self.send(200, json.dumps(snapshot()).encode(), "application/json")
        name = "index.html" if path in ("/", "") else os.path.basename(path)
        folder = os.path.join(ROOT, "data") if path.startswith("/data/") else PAGE_DIR
        file = os.path.join(folder, name)
        ext = os.path.splitext(name)[1]
        if ext not in TYPES or not os.path.isfile(file):
            return self.send(404, b"not found", "text/plain")
        with open(file, "rb") as fh:
            self.send(200, fh.read(), TYPES[ext])


# ---------- publishing to GitHub ----------
BRANCH_README = b"""# live-data

Written automatically by `python scripts/live_board.py --publish` on the publishing computer.
Each push replaces this branch with one commit holding the latest `live.json`, so it never grows.
The live pages on the GitHub Pages site read it from here. Do not commit to this branch.
"""


def git(args, data=None, env=None):
    r = subprocess.run(["git", *args], cwd=ROOT, input=data, capture_output=True, timeout=180,
                       env={**os.environ, **(env or {})})
    if r.returncode:
        raise RuntimeError((r.stderr or r.stdout).decode(errors="replace").strip()[:300])
    return r.stdout.decode().strip()


def git_identity():
    """commit-tree needs a name and email; fall back to a neutral one if git has none configured."""
    env = {}
    for key, var, default in (("user.name", "NAME", "live-board"), ("user.email", "EMAIL", "live-board@localhost")):
        try:
            if git(["config", key]):
                continue
        except RuntimeError:
            pass
        env[f"GIT_AUTHOR_{var}"] = env[f"GIT_COMMITTER_{var}"] = default
    return env


def push_snapshot(snap, identity):
    """Replace the live-data branch with a single commit holding live.json. Leaves your checkout alone."""
    body = json.dumps(snap, separators=(",", ":")).encode()
    blob = git(["hash-object", "-w", "--stdin"], body)
    readme = git(["hash-object", "-w", "--stdin"], BRANCH_README)
    tree = git(["mktree"], f"100644 blob {readme}\tREADME.md\n100644 blob {blob}\tlive.json\n".encode())
    stamp = dt.datetime.now(IST).strftime("%d %b %Y %H:%M IST")
    commit = git(["commit-tree", tree, "-m", f"Live board snapshot {stamp}"], env=identity)
    git(["push", "--force", "--quiet", "origin", f"{commit}:refs/heads/{PUBLISH_BRANCH}"])
    return len(body)


def tracker_forever():
    """Deals tracker (deals_tracker.py): catch up once at start, then every trading evening from 6:30 pm
    IST until that day's deals are saved, and push them to GitHub."""
    import deals_tracker
    done_for = None
    first = True
    while True:
        now = dt.datetime.now(IST)
        evening = now.weekday() < 5 and now.hour * 60 + now.minute >= 18 * 60 + 30
        if first or (evening and done_for != now.date()):
            try:
                added = deals_tracker.update(log=say)
                if now.date() in added or (evening and now.hour >= 23):
                    done_for = now.date()
            except Exception as exc:
                say(f"Deals tracker FAILED - {str(exc)[:200]}")
            first = False
        time.sleep(1800)


def publish_forever():
    identity = git_identity()
    last_at, last_sig = 0, None
    while True:
        time.sleep(10)
        with LOCK:
            ready = STATE["rounds"] > 0
        if not ready:
            continue
        snap = snapshot(SNAP_TRAIL)
        sig = json.dumps([snap["deals"], snap["totals"], snap["error"], snap["deals_error"],
                          [(x["sym"], x["ltp"]) for x in snap["stocks"]]])
        due = PUBLISH_EVERY if market_open() else PUBLISH_IDLE
        if time.time() - last_at < due or (sig == last_sig and not market_open() and last_at):
            continue
        snap["published"] = int(time.time())
        try:
            size = push_snapshot(snap, identity)
            last_at, last_sig = time.time(), sig
            say(f"Published to GitHub ({size // 1024} KB, {len(snap['deals'])} deals, {len(snap['stocks'])} stocks). "
                f"Next in {due // 60} min.")
        except Exception as exc:
            last_at = time.time() - due + 60   # retry in a minute
            say(f"Publish to GitHub FAILED - {exc}")
            say("  Check that  git push  works in this folder (it may ask you to sign in to GitHub once).")


def check():
    F.warm_up_nse()
    for label, index, urls in SOURCES:
        for url in urls:
            try:
                got = parse_stocks(json.loads(F.get(url)), index)
                ex = next(iter(got.values()), "-")
                print(f"{label} via {url.split('/api/')[1][:45]}: OK, {len(got)} stocks. Example: {ex}")
            except Exception as exc:
                print(f"{label} via {url.split('/api/')[1][:45]}: FAILED ({str(exc)[:150]})")
    for key in ("gainers", "loosers"):   # NSE spells it "loosers"; checking for an all-stocks view
        try:
            raw = json.loads(F.get(f"https://www.nseindia.com/api/live-analysis-variations?index={key}"))
            print(f"Variations {key}:", {k: len(v.get("data", [])) for k, v in raw.items() if isinstance(v, dict)})
        except Exception as exc:
            print(f"Variations {key}: FAILED ({str(exc)[:100]})")
    for label, fn in (("Block/bulk deals", lambda: fetch_deals()[0]),
                      ("FII/DII totals", lambda: [fetch_totals()])):
        try:
            data = fn()
            items = list(data.values()) if isinstance(data, dict) else data
            print(f"{label}: OK, {len(items)} rows. Example: {items[0] if items else '-'}")
        except Exception as exc:
            print(f"{label}: FAILED ({exc})")
    try:
        raw = json.loads(F.get(DEALS_URL))
        print("Deals response keys:", list(raw)[:12])
        for k, v in raw.items():
            if not isinstance(v, (list, dict)):
                print(f"  {k} = {str(v)[:60]}")
        for k, v in raw.items():
            if isinstance(v, list) and v:
                print(f"  {k}[0] fields:", sorted(v[0]))
    except Exception as exc:
        print("Deals raw: FAILED", exc)
    try:
        pts = fetch_intraday("RELIANCE")
        print(f"Yahoo intraday: OK, {len(pts)} points, last {pts[-1] if pts else '-'}")
    except Exception as exc:
        print(f"Yahoo intraday: FAILED ({exc})")


def main():
    if "--check" in sys.argv:
        return check()
    threading.Thread(target=poll_forever, daemon=True).start()
    if "--publish" in sys.argv:
        try:
            remote = git(["remote", "get-url", "origin"])
        except Exception as exc:
            sys.exit(f"--publish needs this folder to be a git clone with an 'origin' remote ({exc})")
        print(f"Publishing a snapshot to the '{PUBLISH_BRANCH}' branch of {remote} every "
              f"{PUBLISH_EVERY // 60} min during market hours (every {PUBLISH_IDLE // 60} min after, if changed).")
        threading.Thread(target=publish_forever, daemon=True).start()
        threading.Thread(target=tracker_forever, daemon=True).start()
        print("Deals tracker: saves every trading day's bulk / block deals to data/deals_history.csv after 6:30 pm.")
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    url = f"http://localhost:{PORT}"
    print(f"Live board running at {url}  (Ctrl+C to stop)")
    if "--no-browser" not in sys.argv and "--publish" not in sys.argv:
        threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
