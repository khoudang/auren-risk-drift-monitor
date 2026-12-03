### API Integration Bounty — submission ($25 USDC)

**What it is:** an external, zero-dependency Python agent that calls the live AUREN Risk API (`https://auren-api-8yrq.onrender.com/risk`) for three portfolios on a schedule, stores every response in a local SQLite history, and reports how the risk score / volatility / max drawdown **drift between runs** instead of showing a single one-shot snapshot.

Repo: https://github.com/khoudang/auren-risk-drift-monitor

### Verified against production (not mocked)

Run on 2026-12-03, `period=1y`, 3 portfolios, 1.6 s/run:

| portfolio | score | level | vol | max drawdown | sessions |
|---|---|---|---|---|---|
| AI mega-cap (NVDA/MSFT/AAPL/AMZN/META) | 15 | Low | 25.46% | -21.20% | 251 |
| Crypto heavy (BTC/ETH/SOL) | 100 | High | 41.73% | -47.56% | 366 |
| 60/40 style (MSFT/JNJ/JPM/GLD/TLT) | 20 | Low | 15.15% | -10.90% | 251 |

Second run re-scores the same portfolios against the stored snapshots and reports drift (`= score drift 0 since <timestamp>`), which is the part a one-shot demo cannot show.

### What the agent does

1. `POST /risk` with a named watchlist — no API key, the documented public endpoint.
2. Persists `score, level, volatility, max_drawdown, top_asset, effective_assets` plus the full payload per run in SQLite.
3. Diffs each new snapshot against the previous one and prints the delta.
4. Optional `--html` renders a static dashboard: score, risk reasons from the API, and an indexed performance sparkline per portfolio.

### Reproduction

```bash
git clone https://github.com/khoudang/auren-risk-drift-monitor
cd auren-demo
python auren_risk_monitor.py --html dashboard.html   # stdlib only, no pip install
```

### Notes

- Read-only: only `/risk` is called; no writes, no auth, nothing outside the documented endpoint.
- Standard library only (`urllib`, `sqlite3`), so it runs on a bare Python 3.9+ install.
- Screenshot of the generated dashboard attached in the repo README.
