# FII & DII Buying and Selling – India

A static site (GitHub Pages) showing:

- **Daily FII and DII cash-market activity** (buy, sell, net in ₹ crore). Net buying is green, net selling is red.
- **Every NSE-listed equity company**, with FII and DII shareholding % from the latest quarter and the change from the previous quarter. Increases are green, decreases are red.

NSE blocks requests from GitHub's servers, so the data is fetched on **your own computer**. `scripts/publish_local.py` fetches the data, commits it to `data/`, and pushes. Each push to `main` redeploys the site through GitHub Pages.

## What the data can and cannot show

- **Daily flows are market-wide.** NSE publishes FII/DII buy and sell totals per day, not per stock.
- **Per-company FII/DII "buying and selling" is quarterly.** Stock-level FII and DII holdings are only disclosed in the quarterly shareholding pattern. The site shows the change in holding % between quarters. It does not show daily per-stock trades, because those are not published for all stocks.
- **BSE** is not wired up at the company level yet (see below).

## Setup

1. Create a GitHub repository and push this folder to it (`main` branch).
2. In **Settings → Pages**, set the source to **GitHub Actions**.
3. Run `python3 scripts/publish_local.py` on your computer once. Its push starts the **Publish site** workflow in the Actions tab.
4. The site appears at `https://<your-user>.github.io/<repo>/`.

Run on your computer (after `git clone` of this repo, with git able to push):

```bash
python3 scripts/publish_local.py    # fetch NSE data, commit, push, redeploy the site
```

Schedule it after market close on weekdays. On macOS/Linux, add this line with `crontab -e` (times are local):

```
30 19 * * 1-5 cd /path/to/fii-dii-tracker && python3 scripts/publish_local.py
```

On Windows, create a Task Scheduler task that runs `python scripts/publish_local.py` in this folder on weekdays at 19:30.

Other local commands:

```bash
python3 scripts/fetch_data.py --check         # 10-second test: can this computer reach NSE? writes nothing
python3 scripts/fetch_data.py                 # all NSE companies, about 35–60 min at 1 request/sec
MAX_COMPANIES=50 python3 scripts/fetch_data.py  # quick test
SYMBOLS=RELIANCE,TCS python3 scripts/fetch_data.py  # only these companies
python3 scripts/inspect_xbrl.py RELIANCE        # show the raw categories in a filing
python3 -m http.server 8000                    # then open http://localhost:8000
```

## Live boards (run on your computer)

Two pages, served by one local script:

- **Institution flows** (`http://localhost:8800`): institutions on the left, grouped as FII, DII and
  other, with green wires to the stocks they bought and red wires to the stocks they sold. Sparks run along each wire in the direction the money moves.
  Stocks on the right are stacked net-bought first (largest at the top, shrinking down), then
  net-sold (smallest first, growing toward the bottom). Hover a name to light up its wires and list
  everything it bought and sold; click to pin it. Built from NSE block and bulk deals, the only live
  source that names the buyer or seller. FII / DII is a guess from the client's name.
- **High-volume movers** (`/volume.html`): the stocks with the most rupees traded today, as boxes
  whose height is the money traded. Rising stocks on top (largest first), falling stocks below
  (smallest first). "Buying" / "selling pressure" means the price rose / fell on heavy trading; it
  does not say who traded. Stocks with FII / DII block or bulk deals are tagged.
- **Most shares traded** (`/shares.html`): the same idea by number of shares instead of rupees, laid out
  like the flow page: stocks on the right (price up on top, most shares first; price down below, fewest
  first), and institutions with block / bulk deals in those stocks on the left, wired green (bought) or
  red (sold). Cheap stocks trade the most shares, so this list leans toward low-priced stocks.
- **Price board** (`/prices.html`): every NSE stock as tiles, rising on top and falling below (top 150
  each, "Show all" for the rest), with the top 3 of each as large cards with intraday charts.

NSE has no single live list of every stock, so each round the script merges five NSE lists: Nifty 500 and
Nifty Microcap 250 (together the ~750 largest stocks), F&O stocks, all SME stocks, and "Permitted to Trade"
(stocks listed on other exchanges, mostly BSE, that also trade on NSE). Together they cover nearly all money
traded on NSE; small mainboard companies outside those indices are not included.
`--check` shows which lists work from your connection.

```bash
python3 scripts/live_board.py --check   # test each data source once
python3 scripts/live_board.py           # start; opens http://localhost:8800
```

It polls NSE every 30 seconds during market hours (9:15–15:30 IST, Mon–Fri) and every 5 minutes
outside them. It listens on your own computer only (127.0.0.1). "Rising" and "falling" are price
moves, not who traded: only block and bulk deals name the buyer or seller.

### Let other people see the live boards

Run the script with `--publish` on your computer:

```bash
python scripts/live_board.py --publish
```

It does everything the normal board does, and every 3 minutes during market hours (every 30 minutes
after, if anything changed) it pushes a snapshot to this repo's `live-data` branch. Anyone can then open:

- https://girishcoding247.github.io/fii-dii-tracker/live/ (institution flows)
- https://girishcoding247.github.io/fii-dii-tracker/live/volume.html (high-volume movers)
- https://girishcoding247.github.io/fii-dii-tracker/live/shares.html (most shares traded)
- https://girishcoding247.github.io/fii-dii-tracker/live/prices.html (price board)

Visitors' pages check for a new snapshot every 2 minutes, so what they see is 2 to 5 minutes behind
your computer. If your computer is off, they see the last snapshot, marked "publisher offline".

- The push uses your normal `git push` login, so `git push` must already work in this folder.
- Each push replaces the `live-data` branch with a single commit, so the repo does not grow, and your
  `main` branch and working folder are never touched.
- Change the interval with the `LIVE_PUBLISH_SECONDS` environment variable (default 180).
- To start it automatically on weekdays, add a Windows Task Scheduler task (Mon-Fri, 9:00 am) that runs
  `python scripts\live_board.py --publish` with "Start in" set to this folder, and keep the computer
  from sleeping during market hours.

## Deals tracker (daily history you can download)

`data/deals_history.csv` keeps one row for every bulk and block deal on NSE, one entry per trading day.
The page `live/tracker.html` filters it, charts it and downloads it (all of it, or just what you filtered).

Each row has:

| Column | Meaning |
|---|---|
| date, deal_type, symbol, company | Trading day, Bulk or Block, stock |
| investor, investor_type, action | Who traded (FII, DII, Other, Individual / other) and BUY or SELL |
| shares, deal_price, amount_rs, amount_cr | Shares bought or sold, deal price, money in ₹ and ₹ crore |
| last_price, prev_day_last_price, last_price_change_pct | Last traded price that day, the day before, and % change |
| close_price, prev_close, close_change_pct | Official close, previous close and % change |
| total_shares, pct_of_total_shares | Company's total shares and the deal as % of them |
| day_volume, pct_of_day_volume, delivery_pct | Shares traded that day, the deal's share of it, delivery % |
| remarks | NSE remarks |
| source | "NSE history" (official), "NSE same-day list" (used for the latest day; complete) or "NSE history (first 70 only)" (NSE cut the list short, so the day may be missing deals) |

Fill it from your computer (NSE blocks cloud servers):

```bash
python scripts/deals_tracker.py --from 01-11-2026     # backfill from a date (DD-MM-YYYY)
python scripts/deals_tracker.py                        # add the days missing since the last entry
```

It commits and pushes the CSV so the website gets it (add `--no-push` to keep it local). While
`live_board.py --publish` runs, it adds each trading day automatically after 6:30 pm IST, once NSE posts
that day's price file, using NSE's same-day deals list, which is complete.

For past days it asks NSE's history one day at a time. NSE's history list stops at 70 rows per request, so
it first tries NSE's CSV download (what the "Download" button on NSE's website uses), which has no such
limit; the log says whether that worked. A day that still hit the 70-row limit is marked "first 70 only".
Days marked "same-day list" or "first 70 only" are re-checked on each run for 14 days, and a saved day is only
replaced by a fuller or more official one, never by a shorter list. Running `--from` again over saved days
re-fetches them the same way. Company share counts are cached in `data/shares_outstanding.json`.

(Until December 2026 a bug stopped the CSV download from ever being used, so most older days were cut at 70
rows. It is fixed; re-run `--from` over old dates to replace them with the full lists.)

## Signals: from the deal log to a research watchlist

The raw deal log is noisy: the same trade can be reported twice, most of the value is prop desks and algos
trading in and out the same day, and promoters move shares between family members. The signals pipeline cleans
that up, looks for real institutional accumulation, and checks honestly whether it has meant anything.

**This is a watchlist for further research, not buy / sell advice.** No signal here is claimed to predict
returns unless `data/signals/backtest.md` shows it, with enough samples.

Run everything (fetch new deals, rebuild, commit, push), after market close on your computer:

```bash
python scripts/run_signals.py              # the whole daily run
python scripts/run_signals.py --no-fetch   # rebuild from saved deals only (no NSE)
python scripts/run_signals.py --no-push    # don't commit / push
python -m unittest discover tests          # tests for dedupe, churn, related-party, returns, scoring
```

Needs `pip install -r requirements.txt` (pandas, yfinance; both free). A Windows Task Scheduler task runs it on
weekdays at 7 pm. It can't run in GitHub Actions because NSE blocks GitHub's servers; Actions only republishes
the site after each push.

| Step | Script | Output in `data/signals/` | What it does |
|---|---|---|---|
| 1 Clean | `clean_deals.py` | `deals_clean.csv` (local only), `churn_entities_detected.csv`, `unmapped_investors.csv`, `date_gaps.csv` | Drops double-reported trades (same trade as Bulk and Block). Rebuilds `investor_type` from `config/investor_map.csv`, then keyword rules. Flags churn (prop / algo / brokers, same-day buy+sell, and anyone who round-trips on 2+ days) and related-party transfers (equal-size sell/buy between people or companies with linked names). Blanks `pct_of_day_volume` for block deals. Explains date gaps with NSE's holiday list. |
| 2 Net view | `net_view.py` | `deals_net.csv` | Per stock per day: net institutional buying (MF, insurance, FII only), distinct institutional buyers, who sold, deal size % of equity, delivery %, `churn_share`. |
| 3 Returns | `forward_returns.py` | `deals_with_returns.csv` | For every kept deal: price at deal, entry at the next day's open (deals come out after the close), returns after 1 / 5 / 20 / 60 trading days, and the same vs Nifty 500. Prices from yfinance (adjusted for splits); NSE price files if Yahoo lacks a stock. |
| 4 Score | `score_watchlist.py` | `scores_history.csv`, `watchlist.csv` | 0-100 score from six inputs over the last 20 trading days; weights in `config/score_weights.json`. Top 20 with a one-line reason. |
| 5 Backtest | `backtest.py` | `backtest.md`, `backtest.csv` | Hit rate (beat Nifty 500), average and median return, and count, per score bucket, for development, held-out and after-weights-frozen periods. Under 100 signals = NOT RELIABLE. |
| 7 Summary | `daily_summary.py` | `summary.md` | Top accumulation stocks, exits being absorbed, data-quality warnings. |

### Investor types

`MF`, `Insurance`, `FII` (these three are "institutions"), `Promoter/PE-VC`, `Prop/Algo/HFT`, `Broker`,
`Individual/HUF`, `Group entity` (a promoter-group company), `Other institution` (AIF, PMS, banks, pension
funds) and `Other corporate` (an operating company buying or selling a stake).

**Keep `config/investor_map.csv` up to date.** The first row whose pattern appears in an investor's name wins.
Each day, look at `unmapped_investors.csv` (big names that only got a keyword guess) and
`churn_entities_detected.csv` (newly spotted in-and-out traders), and add any that are wrong.

### Score

For a stock on day D, using only deals from the 20 trading days up to D:

| Input | Weight | Full marks at |
|---|---:|---|
| Distinct institutional buyers | 25 | 5 institutions |
| Net institutional buy (log scale) | 20 | Rs 500 cr |
| Net buy as % of company's shares | 15 | 2% |
| Average delivery % on deal days | 10 | 70% (0 at 30%) |
| Repeat accumulation (most days one institution bought) | 20 | 3 days |
| Who sold (none best; institutions selling to each other weakest) | 10 | see config |

The weights were set by judgment on 15 Dec 2026, before looking at any returns (`frozen_on` in the config).
Don't tune them to make the backtest look good: only signals after `frozen_on` are a true test.

## Known limits

- The fetch has not been tested against live NSE from a home connection yet. Run it once and check the output.
- NSE's website blocks many non-browser clients and its API paths change from time to time. If the daily run fails, check the logs for HTTP 401/403 and update the headers or endpoints in `scripts/fetch_data.py`.
- Company FII/DII % comes from each quarter's shareholding-pattern XBRL filing on NSE. FII = foreign portfolio investors (Category I + II); DII = all domestic institutions. The first full run downloads about 2 GB and takes a few hours; parsed filings are cached in `data/shp_cache.json`, so later runs only fetch new quarters.
- BSE daily flows and BSE company shareholding are not fetched yet.
- The live board's block/bulk deals source has not been checked against a live NSE response yet; run `live_board.py --check`.
- The signals only see block and bulk deals; institutions also buy quietly in the open market, which no free daily source shows per stock.
- Returns use yfinance (Yahoo Finance) prices; a few small stocks fall back to NSE prices that are not adjusted for splits or bonuses.

Not investment advice.
