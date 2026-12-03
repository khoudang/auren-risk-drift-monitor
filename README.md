# AUREN Risk Drift Monitor

An external agent that calls the live [AUREN](https://github.com/Ayush441-python/AUREN) Risk API,
keeps a local snapshot history, and reports **risk drift between runs** — not a one-shot score.

Built as a submission for the AUREN **API Integration Bounty** ($25 USDC).

![dashboard](dashboard.png)

## What it does

- `POST /risk` on `https://auren-api-8yrq.onrender.com` for a named watchlist (no API key: the
  documented public endpoint).
- Persists `score`, `level`, `volatility`, `max_drawdown`, `top_asset`, `effective_assets` and the
  full payload for every run in SQLite (`risk_history.db`, created on first run).
- On each later run, diffs the new snapshot against the previous one and prints the delta, so a
  degrading portfolio shows up as a trend instead of a single number.
- `--html` renders a static dashboard: score per portfolio, the API's own risk reasons, and an
  indexed performance sparkline.

## Run it

```bash
python auren_risk_monitor.py                        # score the watchlist, print drift
python auren_risk_monitor.py --html dashboard.html  # also write the dashboard
```

Standard library only (`urllib`, `sqlite3`) — no `pip install`, Python 3.9+.
Override the API host with `AUREN_API=...` if needed.

## Verified output (2026-12-03, `period=1y`)

| portfolio | score | level | volatility | max drawdown | sessions |
|---|---|---|---|---|---|
| AI mega-cap (NVDA/MSFT/AAPL/AMZN/META) | 15 | Low | 25.46% | -21.20% | 251 |
| Crypto heavy (BTC/ETH/SOL) | 100 | High | 41.73% | -47.56% | 366 |
| 60/40 style (MSFT/JNJ/JPM/GLD/TLT) | 20 | Low | 15.15% | -10.90% | 251 |

Second run against the same snapshots prints `no change`, which is the point: the agent keeps
state between runs instead of starting from zero each time.

## Scope / safety

Read-only. Only the documented `/risk` endpoint is called; nothing is written to AUREN, no
credentials are used, and no other host is contacted.

## Files

- `auren_risk_monitor.py` — the agent
- `SUBMISSION.md` — the bounty submission text
- `dashboard.html` / `dashboard.png` — generated dashboard and its screenshot
- `run.log` — captured run output

Analytics only, not investment advice.
