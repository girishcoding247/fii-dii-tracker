# FII & DII Buying and Selling – India

A static site (GitHub Pages) showing:

- **Daily FII and DII cash-market activity** (buy, sell, net in ₹ crore). Net buying is green, net selling is red.
- **Every NSE-listed equity company**, with FII and DII shareholding % from the latest quarter and the change from the previous quarter. Increases are green, decreases are red.

A GitHub Action runs on weekdays after market close, fetches the data, commits it to `data/`, and redeploys the site.

## What the data can and cannot show

- **Daily flows are market-wide.** NSE publishes FII/DII buy and sell totals per day, not per stock.
- **Per-company FII/DII "buying and selling" is quarterly.** Stock-level FII and DII holdings are only disclosed in the quarterly shareholding pattern. The site shows the change in holding % between quarters. It does not show daily per-stock trades, because those are not published for all stocks.
- **BSE** is not wired up at the company level yet (see below).

## Setup

1. Create a GitHub repository and push this folder to it (`main` branch).
2. In **Settings → Pages**, set the source to **GitHub Actions**.
3. In **Actions**, run **Update FII/DII data and publish** once with *Run workflow*.
4. The site appears at `https://<your-user>.github.io/<repo>/`.

Run locally:

```bash
python3 scripts/fetch_data.py                 # all NSE companies, about 35–60 min at 1 request/sec
MAX_COMPANIES=50 python3 scripts/fetch_data.py  # quick test
python3 -m http.server 8000                    # then open http://localhost:8000
```

## Known limits

- NSE's website blocks many non-browser clients and its API paths change from time to time. If the daily run fails, check the logs for HTTP 401/403 and update the headers or endpoints in `scripts/fetch_data.py`.
- The shareholding field names in `fetch_shareholding()` are best guesses and must be checked against a live response before relying on the company table.
- BSE daily flows and BSE company shareholding are not fetched yet.

Not investment advice.
