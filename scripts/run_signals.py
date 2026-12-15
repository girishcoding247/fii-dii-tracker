#!/usr/bin/env python3
"""
Step 6 - The whole daily run, in order. Meant for after market close (~7 pm IST), on your computer
(NSE blocks GitHub's servers, so this can't run in GitHub Actions).

  python scripts/run_signals.py              # fetch new deals, rebuild everything, commit and push
  python scripts/run_signals.py --no-fetch   # skip NSE; just rebuild from the saved deals
  python scripts/run_signals.py --no-push    # don't commit / push

Steps (each one is tried even if an earlier optional one failed; failures are written to
data/signals/run_status.json and shown as warnings in summary.md):
  holidays   NSE's trading-holiday list -> data/nse_holidays.json (explains gaps in the history)
  deals      deals_tracker.py: add any new trading days (holidays and weekends are skipped by itself)
  clean      clean_deals.py      -> deals_clean.csv
  net        net_view.py         -> deals_net.csv
  returns    forward_returns.py  -> deals_with_returns.csv
  score      score_watchlist.py  -> scores_history.csv, watchlist.csv
  backtest   backtest.py         -> backtest.md
  summary    daily_summary.py    -> summary.md
Then commits data/deals_history.csv, data/nse_holidays.json, data/shares_outstanding.json and
data/signals/, and pushes (the website redeploys). Exit code 1 if a required step failed.
"""
import datetime as dt
import json
import os
import subprocess
import sys
import time
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
SIG = os.path.join(DATA, "signals")
HOLIDAYS = os.path.join(DATA, "nse_holidays.json")
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
COMMIT_PATHS = ["data/deals_history.csv", "data/shares_outstanding.json", "data/nse_holidays.json", "data/signals"]


def log(msg):
    print(f"{dt.datetime.now(IST):%H:%M:%S} {msg}", flush=True)


# ---------------------------------------------------------------- steps
def update_holidays():
    """Merge NSE's holiday list for this year into data/nse_holidays.json, and mark any older weekday
    missing from the history as closed if NSE has no price file for it."""
    import fetch_data as F
    import deals_tracker as D
    import pandas as pd
    known = {}
    if os.path.exists(HOLIDAYS):
        with open(HOLIDAYS, encoding="utf-8") as fh:
            known = json.load(fh)
    F.warm_up_nse()
    raw = json.loads(F.get("https://www.nseindia.com/api/holiday-master?type=trading"))
    for h in raw.get("CM", []):
        day = dt.datetime.strptime(h["tradingDate"], "%d-%b-%Y").date()
        known[day.isoformat()] = h["description"].rstrip("*").strip()
    dates = set(pd.read_csv(os.path.join(DATA, "deals_history.csv"), usecols=["date"])["date"])
    d, last = dt.date.fromisoformat(min(dates)), dt.date.fromisoformat(max(dates))
    while d <= last:
        if d.weekday() < 5 and d.isoformat() not in dates and d.isoformat() not in known and D.bhav(d) is None:
            known[d.isoformat()] = "Market closed (NSE has no price file for this day)"
        d += dt.timedelta(days=1)
    with open(HOLIDAYS, "w", encoding="utf-8") as fh:
        json.dump(dict(sorted(known.items())), fh, indent=1)
    log(f"holidays: {len(known)} known closed days saved.")


def fetch_deals():
    import deals_tracker
    deals_tracker.update(push=False, log=log)


def run_module(name):
    def step():
        __import__(name).main()
    return step


STEPS = [  # (name, function, required?)  If a required step fails, later steps use yesterday's files.
    ("holidays", update_holidays, False),
    ("deals", fetch_deals, False),
    ("clean", run_module("clean_deals"), True),
    ("net", run_module("net_view"), True),
    ("returns", run_module("forward_returns"), False),
    ("score", run_module("score_watchlist"), True),
    ("backtest", run_module("backtest"), False),
]


# ---------------------------------------------------------------- git
def git(*args):
    from live_board import git_identity            # neutral name/email if git has none configured
    env = {**os.environ, **git_identity()}
    for attempt in range(3):                       # another script may hold git's lock for a moment
        r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=300, env=env)
        if r.returncode == 0:
            return r.stdout.strip()
        if "index.lock" not in (r.stderr or "") or attempt == 2:
            raise RuntimeError((r.stderr or r.stdout).strip()[:400])
        time.sleep(15)


def commit_and_push(push=True):
    paths = [p for p in COMMIT_PATHS if os.path.exists(os.path.join(ROOT, p))]
    git("add", *paths)
    if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=ROOT).returncode == 0:
        log("git: nothing changed.")
        return
    day = dt.datetime.now(IST).date().isoformat()
    git("commit", "-m", f"Signals: daily update {day}")
    if push:
        git("pull", "--rebase", "--autostash", "-q")
        git("push", "-q")
        log("git: pushed. The website redeploys in about a minute.")
    else:
        log("git: committed (not pushed).")


# ---------------------------------------------------------------- main
def main():
    args = sys.argv[1:]
    os.makedirs(SIG, exist_ok=True)
    status = {"started": dt.datetime.now(IST).isoformat(timespec="seconds"), "stages": {}}
    failed_required = False
    for name, fn, required in STEPS:
        if name in ("holidays", "deals") and "--no-fetch" in args:
            continue
        log(f"--- {name}")
        try:
            fn()
            status["stages"][name] = {"ok": True}
        except Exception as exc:
            traceback.print_exc()
            status["stages"][name] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
            log(f"{name} FAILED: {exc}")
            failed_required |= required
    status["finished"] = dt.datetime.now(IST).isoformat(timespec="seconds")
    with open(os.path.join(SIG, "run_status.json"), "w", encoding="utf-8") as fh:
        json.dump(status, fh, indent=1)
    log("--- summary")
    try:
        __import__("daily_summary").main()
    except Exception:
        traceback.print_exc()
    if "--no-push" not in args:
        try:
            commit_and_push(push=True)
        except Exception as exc:
            log(f"git FAILED: {exc}")
            failed_required = True
    sys.exit(1 if failed_required else 0)


if __name__ == "__main__":
    main()
