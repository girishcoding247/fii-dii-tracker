#!/usr/bin/env python3
"""
Print the institutional-holding facts in one NSE shareholding-pattern XBRL filing, so the parser
in fetch_data.py can be matched to the real element and category names.

  python scripts/inspect_xbrl.py RELIANCE          # latest filing for a symbol
  python scripts/inspect_xbrl.py <xbrl url>        # a specific filing
"""
import json
import os
import re
import sys
import urllib.parse
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fetch_data as f  # noqa: E402

KEYWORDS = re.compile(r"Foreign|FPI|Portfolio|Institution|MutualFund|Insurance|Bank|Pension|Provident|"
                      r"Alternative|Venture|Sovereign|Financial|Public|Promoter|Total", re.I)


def local(tag):
    return tag.rsplit("}", 1)[-1]


def main():
    arg = sys.argv[1] if len(sys.argv) > 1 else "RELIANCE"
    f.warm_up_nse()
    url = arg
    if not arg.startswith("http"):
        q = urllib.parse.urlencode({"index": "equities", "symbol": arg})
        rows = json.loads(f.get(f"https://www.nseindia.com/api/corporate-share-holdings-master?{q}"))
        url = rows[0]["xbrl"]
        print("latest filing:", rows[0]["date"], url)
    root = ET.fromstring(f.get(url, kind="page"))

    # context id -> the category names (dimension members) it stands for
    contexts = {}
    for ctx in root.iter():
        if local(ctx.tag) != "context":
            continue
        members = [local(m.text or "").split(":")[-1] for m in ctx.iter() if local(m.tag) == "explicitMember"]
        typed = [(m.text or "").strip() for m in ctx.iter() if local(m.tag) == "typedMember"]
        contexts[ctx.get("id")] = members + [t for t in typed if t]

    facts = [(local(el.tag), el.get("contextRef"), (el.text or "").strip())
             for el in root.iter() if el.get("contextRef")]
    tags = sorted({t for t, _, _ in facts})
    print(f"{len(facts)} facts, {len(contexts)} contexts, {len(tags)} distinct elements")
    print("elements with 'Percentage' or 'Shareholding' in the name:")
    for t in tags:
        if "Percentage" in t or "Shareholding" in t:
            print("  ", t)

    print("\npercentage facts for institutional / public / promoter categories:")
    shown = 0
    for tag, ctx, val in facts:
        if "Percentage" not in tag:
            continue
        cats = contexts.get(ctx, [])
        label = " / ".join(cats) or ctx
        if not KEYWORDS.search(label + " " + ctx):
            continue
        print(f"  {tag} | {label} | {val}")
        shown += 1
        if shown >= 120:
            print("  ... (cut at 120 lines)")
            break


if __name__ == "__main__":
    main()
