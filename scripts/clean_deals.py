#!/usr/bin/env python3
"""
Step 1 - Clean the raw deal log. The raw file (data/deals_history.csv) is never changed.

  python scripts/clean_deals.py

Reads   data/deals_history.csv          (raw, one row per deal as NSE reports it)
        config/investor_map.csv         (who is who; you maintain this)
        data/nse_holidays.json          (optional; written by run_signals.py)
Writes  data/signals/deals_clean.csv            one row per real trade, with fixed labels and flags
        data/signals/churn_entities_detected.csv  investors caught buying AND selling the same stock the same day
        data/signals/unmapped_investors.csv     biggest names that only got a keyword guess (add them to the map)
        data/signals/date_gaps.csv              weekdays with no deals, and why (holiday or missing)

What "cleaning" means here:
  1. Double counting: a big trade can be reported as a Bulk deal AND a Block deal. Rows with the same
     date, symbol, investor, action, shares and price are kept once; `reported_as` says "Bulk+Block".
  2. investor_type is rebuilt from config/investor_map.csv first, then from keyword rules below.
  3. churn = yes for prop desks, algo / HFT firms and brokers, and for anyone who bought AND sold the
     same stock on the same day (a "round trip"). These trades say nothing about long-term views.
  4. related_party = yes when a seller and buyer of the same size look like one promoter family / group
     moving shares between its own pockets (e.g. a promoter selling to a group company).
  5. pct_of_day_volume is blanked for Block deals: block trades happen in a separate window and are not
     part of the day's normal volume, so the % can exceed 100% and means nothing.
"""
import csv
import datetime as dt
import difflib
import json
import os
import re

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "deals_history.csv")
MAP_FILE = os.path.join(ROOT, "config", "investor_map.csv")
HOLIDAYS = os.path.join(ROOT, "data", "nse_holidays.json")
OUT = os.path.join(ROOT, "data", "signals")

TYPES = ["MF", "Insurance", "FII", "Promoter/PE-VC", "Prop/Algo/HFT", "Broker", "Individual/HUF",
         "Group entity", "Other institution", "Other corporate"]
INSTITUTIONS = {"MF", "Insurance", "FII"}            # the only types counted as "institutional" buying
ARMS_LENGTH = INSTITUTIONS | {"Other institution"}   # never treated as a related party

# How many different days an unknown investor must round-trip before we call it a churn entity.
DETECT_MIN_DAYS = 2
# Related-party matches must agree within this fraction (0.005 = 0.5%) and be at least this many shares.
RELATED_TOLERANCE = 0.005
RELATED_MIN_SHARES = 10_000


# ---------------------------------------------------------------- names and types
def normalize_name(name):
    """Upper-case, drop dots / commas / brackets, standardise PVT / LTD, collapse spaces.
    'Jump Trading Financial India Pvt. Ltd.' -> 'JUMP TRADING FINANCIAL INDIA PRIVATE LIMITED'"""
    s = str(name or "").upper()
    s = re.sub(r"[.,()]", " ", s)
    s = re.sub(r"\bPVT\b", "PRIVATE", s)
    s = re.sub(r"\bLTD\b", "LIMITED", s)
    return " ".join(s.split())


def load_investor_map(path=MAP_FILE):
    """List of dicts from config/investor_map.csv, in file order. Lines starting with # are skipped."""
    rows = []
    with open(path, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            pattern = (r.get("pattern") or "").strip()
            if not pattern or pattern.startswith("#"):
                continue
            kind = (r.get("investor_type") or "").strip()
            if kind not in TYPES:
                raise ValueError(f"investor_map.csv: unknown investor_type '{kind}' for '{pattern}'")
            rows.append({"pattern": normalize_name(pattern), "investor_type": kind,
                         "churn": (r.get("churn") or "").strip().lower() == "yes",
                         "group": (r.get("group") or "").strip().upper()})
    return rows


# Keyword rules for names that are not in the map. Checked top to bottom; the first match wins.
RULES = [
    ("MF", r"MUTUAL FUND|\bMF\b|A/C .*SCHEME"),
    ("Insurance", r"INSURANCE|ASSURANCE"),
    # PE / VC funds and strategic (FDI) holders sell big blocks; check them before the generic foreign rule.
    ("Promoter/PE-VC", r"VENTURE CAPITAL|PRIVATE EQUITY|\bPE FUND\b|PROMOTER|\bTOPCO\b|\bFDI\b|-FDI\b|"
                       r"PARTNERS INVESTMENTS|BETEILIGUNG"),
    ("FII", r"\bPTE\b|\bPLC\b|\bLLC\b|\bL ?P$|\bLP\b|\bINC\b|\bSICAV\b|\bS ?A$|\bAG$|\bGMBH\b|\bN ?V$|\bB ?V$|\bSE\b|"
            r"SINGAPORE|MAURITIUS|CAYMAN|LUXEMBOURG|IRELAND|NETHERLANDS|HONG KONG|ABU DHABI|FOREIGN|\bFPI\b|"
            r"\bODI\b|MASTER FUND|GOVERNMENT OF|MORGAN STANLEY|GOLDMAN SACHS|CITIGROUP|MERRILL|NOMURA|"
            r"VANGUARD|BLACKROCK|JPMORGAN|J P MORGAN|\bUBS\b|BARCLAYS|ISHARES"),
    ("Other institution", r"\bBANK\b|PENSION|PROVIDENT|\bAIF\b|ALTERNATIVE INVESTMENT|PORTFOLIO|"
                          r"INVESTMENT MANAGERS|INVESTMENT ADVISORS|ASSET MANAGEMENT|\bFUND\b|\bSCHEME\b"),
    ("Prop/Algo/HFT", r"QUANT|ALGO|\bHFT\b|RESEARCH CAPITAL|RESEARCH TECH|\bTRADING\b"),
    ("Broker", r"SECURITIES|BROKING|BROKERS|STOCK ?BROKER|SHARES? (AND|&) STOCK|CAPITAL MARKETS?\b|"
               r"COMMODITIES|FINSOL|\bSHARES\b"),
    ("Other corporate", r"\bLIMITED\b|\bLLP\b|\bPRIVATE\b|CORPORATION|\bCOMPANY\b|\bTRUST\b|ENTERPRISES|"
                        r"VENTURES|HOLDINGS|INVESTMENTS?\b|\bINC\b"),
]
RULES = [(kind, re.compile(rx)) for kind, rx in RULES]
CHURN_TYPES = {"Prop/Algo/HFT", "Broker"}

# Words too common to link an investor to a company ("INDIA", "LIMITED", ...).
GENERIC = {"INDIA", "INDIAN", "LIMITED", "PRIVATE", "LLP", "THE", "AND", "COMPANY", "CORPORATION", "GROUP",
           "INDUSTRIES", "HOLDINGS", "INVESTMENTS", "INVESTMENT", "CAPITAL", "FINANCE", "FINANCIAL", "SERVICES",
           "ENTERPRISES", "TRUST", "INFRA", "INFRASTRUCTURE", "TECHNOLOGIES", "TECHNOLOGY", "SOLUTIONS",
           "INTERNATIONAL", "GLOBAL", "VENTURES", "PROJECTS", "POWER", "ENERGY", "STEEL", "MOTORS", "BANK",
           "PHARMA", "PHARMACEUTICALS", "CHEMICALS", "TEXTILES", "FOODS", "AGRO", "PRODUCTS", "SYSTEMS",
           "TRADING", "SECURITIES", "INFRACON", "ISPAT", "LIFE", "MUTUAL", "FUND", "NEW", "SHREE", "SHRI", "SRI"}


def classify(investor, company="", investor_map=None):
    """Return (investor_type, churn, how). `how` is 'map', 'group-name', 'rule' or 'default'."""
    name = normalize_name(investor)
    for row in investor_map or []:
        if row["pattern"] in name:
            return row["investor_type"], row["churn"], "map"
    for kind, rx in RULES:
        if rx.search(name):
            # A company that shares a distinctive word with the traded company is likely in its group,
            # e.g. "GALLANTT METAL LIMITED" trading GALLANTT ISPAT.
            if kind == "Other corporate" and shares_word(name, company):
                return "Group entity", False, "group-name"
            return kind, kind in CHURN_TYPES, "rule"
    if re.search(r"\bHUF\b", name):
        return "Individual/HUF", False, "rule"
    return "Individual/HUF", False, "default"


def map_group(investor, investor_map):
    """The `group` column of the first map row that matches this investor ('' if none)."""
    name = normalize_name(investor)
    return next((r["group"] for r in investor_map or [] if r["pattern"] in name), "")


def shares_word(investor_norm, company):
    words = lambda s: {w for w in re.findall(r"[A-Z]{4,}", s) if w not in GENERIC}
    return bool(words(investor_norm) & words(normalize_name(company)))


# ---------------------------------------------------------------- the three cleaning steps
KEY = ["date", "symbol", "investor_norm", "action", "shares", "deal_price"]


def dedupe(df):
    """Collapse rows that are the same trade. `reported_as` lists every deal type it was reported under."""
    df = df.copy()
    df["investor_norm"] = df["investor"].map(normalize_name)
    kinds = df.groupby(KEY, dropna=False)["deal_type"].agg(lambda s: "+".join(sorted(set(s))))
    out = df.drop_duplicates(KEY, keep="first").drop(columns=["reported_as"], errors="ignore")
    out = out.merge(kinds.rename("reported_as"), left_on=KEY, right_index=True, how="left")
    return out.reset_index(drop=True)


def mark_round_trips(df):
    """round_trip = yes when the same investor bought AND sold the same stock on the same day.
    Also returns the investors who did this on DETECT_MIN_DAYS or more different days."""
    df = df.copy()
    side = df.pivot_table(index=["date", "symbol", "investor_norm"], columns="action", values="amount_cr",
                          aggfunc="sum", fill_value=0)
    for col in ("BUY", "SELL"):
        if col not in side:
            side[col] = 0.0
    trips = side[(side["BUY"] > 0) & (side["SELL"] > 0)]
    trip_keys = set(trips.index)
    df["round_trip"] = [(d, s, i) in trip_keys for d, s, i in zip(df["date"], df["symbol"], df["investor_norm"])]
    # Round-trip value: the part that went out AND came back, counted on both legs.
    df["round_trip_cr"] = 0.0
    for (d, s, i), r in trips.iterrows():
        both = 2 * min(r["BUY"], r["SELL"])
        rows = (df["date"] == d) & (df["symbol"] == s) & (df["investor_norm"] == i)
        gross = df.loc[rows, "amount_cr"].sum()
        df.loc[rows, "round_trip_cr"] = df.loc[rows, "amount_cr"] * (both / gross if gross else 0)
    days = trips.reset_index().groupby("investor_norm")["date"].nunique()
    detected = days[days >= DETECT_MIN_DAYS].sort_values(ascending=False)
    return df, detected


def similar(a, b):
    """Same word allowing small spelling differences: AGARWAL ~ AGRAWAL, PODDAR = PODDAR."""
    return a == b or (len(a) >= 5 and len(b) >= 5 and difflib.SequenceMatcher(None, a, b).ratio() >= 0.8)


def name_words(name):
    return {w for w in re.findall(r"[A-Z]{4,}", name) if w not in GENERIC}


def linked(sellers, buyers, group_of=None):
    """True if some seller and some buyer look like one family or one group:
    they share a distinctive name word (usually the surname), or the map puts both in the same group."""
    group_of = group_of or {}
    for s in sellers:
        for b in buyers:
            if group_of.get(s) and group_of.get(s) == group_of.get(b):
                return True
            if any(similar(x, y) for x in name_words(s) for y in name_words(b)):
                return True
    return False


def mark_related_party(df, group_of=None):
    """related_party = yes for equal-size sell/buy pairs between non-institutions in one stock on one day.

    Checked per stock per day, using each investor's total shares (one buyer can take a sale in parts):
      a) one seller's total equals one buyer's total, or
      b) one seller's total equals all such buyers together (2+ buyers), or the reverse,
    AND the names are linked (see linked()). group_of maps investor name -> group from the map.
    "Equal" means within RELATED_TOLERANCE. Mutual funds, insurers, FIIs, other institutions and churn
    traders are never part of a related-party pair."""
    df = df.copy()
    df["related_party"] = False
    df["related_note"] = ""
    pool = df[~df["investor_type"].isin(ARMS_LENGTH) & ~df["churn"]]
    close = lambda a, b: a >= RELATED_MIN_SHARES and b >= RELATED_MIN_SHARES and abs(a - b) <= RELATED_TOLERANCE * max(a, b)
    for (d, sym), g in pool.groupby(["date", "symbol"]):
        sells = g[g["action"] == "SELL"].groupby("investor_norm")["shares"].sum()
        buys = g[g["action"] == "BUY"].groupby("investor_norm")["shares"].sum()
        if sells.empty or buys.empty:
            continue
        pairs = [([s], [b]) for s, sq in sells.items() for b, bq in buys.items() if close(sq, bq)]
        if not pairs and len(buys) > 1:
            pairs = [([s], list(buys.index)) for s, sq in sells.items() if close(sq, buys.sum())]
        if not pairs and len(sells) > 1:
            pairs = [(list(sells.index), [b]) for b, bq in buys.items() if close(bq, sells.sum())]
        for sellers, buyers in pairs:
            # Equal size alone is not enough: negotiated block trades between strangers are often equal
            # too. Also require a link between the names (same family name, or same group in the map).
            if not linked(sellers, buyers, group_of):
                continue
            rows =(df["date"] == d) & (df["symbol"] == sym) & (
                ((df["action"] == "SELL") & df["investor_norm"].isin(sellers)) |
                ((df["action"] == "BUY") & df["investor_norm"].isin(buyers)))
            df.loc[rows, "related_party"] = True
            df.loc[rows, "related_note"] = " + ".join(sellers) + " -> " + " + ".join(buyers)
    return df


# ---------------------------------------------------------------- gaps and holidays
def load_holidays(path=HOLIDAYS):
    """{'2026-11-24': 'Gurunanak Jayanti', ...} from NSE's holiday list, if run_signals.py saved it."""
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def date_gaps(dates, holidays):
    """Every weekday between the first and last saved day that has no deals, with the reason."""
    have = set(dates)
    first, last = dt.date.fromisoformat(min(have)), dt.date.fromisoformat(max(have))
    rows = []
    d = first
    while d <= last:
        iso = d.isoformat()
        if d.weekday() < 5 and iso not in have:
            reason = f"NSE holiday: {holidays[iso]}" if iso in holidays else \
                "missing - not a known NSE holiday; re-run deals_tracker.py --from for this date"
            rows.append({"date": iso, "weekday": d.strftime("%A"), "reason": reason})
        d += dt.timedelta(days=1)
    return pd.DataFrame(rows, columns=["date", "weekday", "reason"])


# ---------------------------------------------------------------- main
COLUMNS = ["date", "symbol", "company", "investor", "investor_type", "type_from", "action", "shares",
           "deal_price", "amount_cr", "reported_as", "total_shares", "pct_of_total_shares", "day_volume",
           "pct_of_day_volume", "delivery_pct", "close_price", "close_change_pct", "churn", "churn_reason",
           "round_trip", "round_trip_cr", "related_party", "related_note", "remarks", "source"]


def clean(raw, investor_map, holidays=None):
    """Raw rows (DataFrame) -> (clean DataFrame, detected churn investors, unmapped list, gaps)."""
    df = raw.copy()
    for col in ("shares", "deal_price", "amount_cr", "total_shares", "pct_of_total_shares", "day_volume",
                "pct_of_day_volume", "delivery_pct", "close_price", "close_change_pct"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df["amount_cr"] = df["amount_cr"].fillna(df["shares"] * df["deal_price"] / 1e7)
    df = dedupe(df)

    typed = [classify(i, c, investor_map) for i, c in zip(df["investor"], df["company"])]
    df["investor_type"] = [t for t, _, _ in typed]
    df["churn"] = [c for _, c, _ in typed]
    df["type_from"] = [h for _, _, h in typed]
    df["churn_reason"] = ["known prop / algo / broker" if c else "" for c in df["churn"]]

    df, detected = mark_round_trips(df)
    # Anyone who round-trips on several days is treated as a churn trader, even if not in the map yet.
    # (Mutual funds, insurers and FIIs are left out: a fund house can buy in one scheme and sell in another.)
    detected = detected[[classify(n, "", investor_map)[0] not in ARMS_LENGTH for n in detected.index]]
    newly = df["investor_norm"].isin(detected.index) & ~df["churn"]
    df.loc[newly, "churn_reason"] = "round-trips on several days"
    df.loc[df["round_trip"] & ~df["churn"] & ~newly, "churn_reason"] = "bought and sold same day"
    df["churn"] = df["churn"] | newly | df["round_trip"]

    group_of = {n: map_group(n, investor_map) for n in df["investor_norm"].unique()}
    df = mark_related_party(df, {n: g for n, g in group_of.items() if g})
    df.loc[df["reported_as"].str.contains("Block"), "pct_of_day_volume"] = float("nan")

    flags = {"churn": "yes", "round_trip": "yes", "related_party": "yes"}
    out = df.copy()
    for col in flags:
        out[col] = out[col].map({True: "yes", False: ""})
    out = out.sort_values(["date", "amount_cr"], ascending=[True, False])[COLUMNS]

    det = detected.rename("days_with_round_trips").reset_index().rename(columns={"investor_norm": "investor"})
    det["already_in_map"] = det["investor"].map(lambda n: classify(n, "", investor_map)[2] == "map")
    guessed = df[df["type_from"].isin(["rule", "default", "group-name"])]
    unmapped = (guessed.groupby(["investor_norm", "investor_type"])["amount_cr"]
                .agg(["sum", "count"]).reset_index()
                .rename(columns={"investor_norm": "investor", "investor_type": "guessed_type",
                                 "sum": "total_cr", "count": "deals"})
                .sort_values("total_cr", ascending=False).head(200))
    gaps = date_gaps(df["date"].unique(), holidays or {})
    return out, det, unmapped, gaps


def main():
    raw = pd.read_csv(RAW, dtype=str, keep_default_na=False)
    out, detected, unmapped, gaps = clean(raw, load_investor_map(), load_holidays())
    os.makedirs(OUT, exist_ok=True)
    out.to_csv(os.path.join(OUT, "deals_clean.csv"), index=False, float_format="%.4f")
    detected.to_csv(os.path.join(OUT, "churn_entities_detected.csv"), index=False)
    unmapped.to_csv(os.path.join(OUT, "unmapped_investors.csv"), index=False, float_format="%.2f")
    gaps.to_csv(os.path.join(OUT, "date_gaps.csv"), index=False)
    dup = len(raw) - len(out)
    print(f"clean_deals: {len(raw)} raw rows -> {len(out)} trades ({dup} double-reported removed); "
          f"{(out['churn'] == 'yes').sum()} churn, {(out['related_party'] == 'yes').sum()} related-party; "
          f"{len(detected)} round-trip investors detected; {len(gaps)} date gaps.")


if __name__ == "__main__":
    main()
