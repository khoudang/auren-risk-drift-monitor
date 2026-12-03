#!/usr/bin/env python3
"""AUREN Risk Drift Monitor - external agent demo for the AUREN API Integration bounty.

Calls the live AUREN Risk API (/risk) from outside the project, keeps a local
snapshot history in SQLite, and reports how the risk score drifts between runs.
Standard library only.

Usage:
    python auren_risk_monitor.py                # score the default watchlist once
    python auren_risk_monitor.py --html out.html  # also write a static dashboard
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

API = os.environ.get("AUREN_API", "https://auren-api-8yrq.onrender.com")
DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "risk_history.db")

WATCHLIST = {
    "AI mega-cap": {"NVDA": 30, "MSFT": 25, "AAPL": 20, "AMZN": 15, "META": 10},
    "Crypto heavy": {"BTC": 50, "ETH": 30, "SOL": 20},
    "60/40 style": {"MSFT": 35, "JNJ": 25, "JPM": 20, "GLD": 10, "TLT": 10},
}


def call_risk(weights: dict[str, float], period: str = "1y") -> dict:
    body = json.dumps({"weights": weights, "period": period}).encode()
    req = urllib.request.Request(
        API + "/risk", data=body,
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        raise SystemExit(f"AUREN API {e.code}: {e.read().decode()[:400]}")


def init_db(con: sqlite3.Connection) -> None:
    con.execute("""CREATE TABLE IF NOT EXISTS snapshots (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        portfolio TEXT NOT NULL,
        taken_at TEXT NOT NULL,
        score INTEGER, level TEXT,
        volatility REAL, max_drawdown REAL,
        top_asset TEXT, top_weight REAL, effective_assets REAL,
        payload TEXT NOT NULL)""")


def previous(con: sqlite3.Connection, portfolio: str) -> dict | None:
    row = con.execute(
        "SELECT score, volatility, max_drawdown, taken_at FROM snapshots "
        "WHERE portfolio=? ORDER BY id DESC LIMIT 1", (portfolio,)).fetchone()
    if not row:
        return None
    return {"score": row[0], "volatility": row[1], "max_drawdown": row[2], "taken_at": row[3]}


def save(con: sqlite3.Connection, portfolio: str, d: dict) -> None:
    conc = d.get("concentration", {})
    con.execute(
        "INSERT INTO snapshots (portfolio, taken_at, score, level, volatility, max_drawdown,"
        " top_asset, top_weight, effective_assets, payload) VALUES (?,?,?,?,?,?,?,?,?,?)",
        (portfolio, datetime.now(timezone.utc).isoformat(timespec="seconds"),
         d.get("score"), d.get("level"), d.get("volatility"), d.get("max_drawdown"),
         conc.get("top_asset"), conc.get("top_weight"), conc.get("effective_assets"),
         json.dumps(d)))


def fmt_delta(new: float | None, old: float | None, unit: str = "") -> str:
    if new is None or old is None:
        return "first run"
    d = new - old
    if abs(d) < 1e-9:
        return "no change"
    return f"{d:+.4f}{unit} vs last run"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--html", help="write a static dashboard to this path")
    ap.add_argument("--period", default="1y")
    args = ap.parse_args()

    con = sqlite3.connect(DB)
    init_db(con)
    rows = []
    started = time.time()
    for name, weights in WATCHLIST.items():
        d = call_risk(weights, args.period)
        prev = previous(con, name)
        save(con, name, d)
        con.commit()
        conc = d.get("concentration", {})
        rows.append({
            "portfolio": name,
            "weights": d.get("normalized_weights", weights),
            "score": d.get("score"),
            "level": d.get("level"),
            "volatility": d.get("volatility"),
            "max_drawdown": d.get("max_drawdown"),
            "top_asset": conc.get("top_asset"),
            "effective_assets": conc.get("effective_assets"),
            "reasons": d.get("reasons", []),
            "dates": len(d.get("dates", [])),
            "portfolio_series": d.get("price_series", {}).get("Portfolio", []),
            "drift": {
                "score": None if not prev else d.get("score", 0) - prev["score"],
                "volatility": None if not prev else round((d.get("volatility") or 0) - prev["volatility"], 6),
                "max_drawdown": None if not prev else round((d.get("max_drawdown") or 0) - prev["max_drawdown"], 6),
                "since": None if not prev else prev["taken_at"],
            },
            "deep_pairs": [p for p in d.get("correlated_pairs", []) if len(p) == 3],
        })
        print(f"[{name}] score={d.get('score')} {d.get('level')} "
              f"vol={d.get('volatility'):.4f} mdd={d.get('max_drawdown'):.4f} "
              f"({len(d.get('dates', []))} sessions) | {fmt_delta(d.get('volatility'), prev and prev['volatility'])}")

    print(f"\nAUREN API: {API} | portfolios={len(rows)} | {time.time()-started:.1f}s | db={os.path.basename(DB)}")
    if args.html:
        write_html(args.html, rows)
        print("dashboard:", args.html)
    con.close()
    return 0


def sparkline(series: list[float], w: int = 260, h: int = 46) -> str:
    if len(series) < 2:
        return ""
    lo, hi = min(series), max(series)
    span = (hi - lo) or 1.0
    pts = " ".join(
        f"{i * w / (len(series) - 1):.1f},{h - (v - lo) / span * (h - 4) - 2:.1f}"
        for i, v in enumerate(series))
    return f'<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}"><polyline points="{pts}" fill="none" stroke="#4ade80" stroke-width="1.5"/></svg>'


def write_html(path: str, rows: list[dict]) -> None:
    cards = []
    for r in rows:
        drift = r["drift"]
        arrow = "=" if drift["score"] is None else ("▲" if drift["score"] > 0 else ("▼" if drift["score"] < 0 else "="))
        color = {"Low": "#4ade80", "Medium": "#fbbf24", "High": "#f87171"}.get(r["level"], "#94a3b8")
        reasons = "".join(f"<li>{x}</li>" for x in r["reasons"]) or "<li>No risk rule triggered.</li>"
        cards.append(f"""
    <section class="card">
      <h2>{r['portfolio']}</h2>
      <div class="score" style="color:{color}">{r['score']}<span>/100 · {r['level']}</span></div>
      <div class="meta">vol {r['volatility']:.2%} · max drawdown {r['max_drawdown']:.2%} · top {r['top_asset']}
        · effective assets {r['effective_assets']}</div>
      {sparkline(r['portfolio_series'])}
      <div class="drift">{arrow} score drift {drift['score'] if drift['score'] is not None else 'n/a'}
        {'' if not drift['since'] else 'since ' + drift['since']}</div>
      <ul>{reasons}</ul>
    </section>""")
    html = f"""<!doctype html><meta charset="utf-8">
<title>AUREN Risk Drift Monitor</title>
<style>
 body{{background:#0b1120;color:#e2e8f0;font:15px/1.5 ui-sans-serif,system-ui,sans-serif;margin:0;padding:28px}}
 h1{{font-size:20px;margin:0 0 4px}} .sub{{color:#94a3b8;font-size:13px;margin-bottom:20px}}
 .grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:16px}}
 .card{{background:#111c33;border:1px solid #1e293b;border-radius:12px;padding:16px}}
 .card h2{{font-size:14px;margin:0 0 8px;color:#cbd5e1;font-weight:600}}
 .score{{font-size:34px;font-weight:700}} .score span{{font-size:13px;color:#94a3b8;font-weight:400}}
 .meta{{color:#94a3b8;font-size:12px;margin:6px 0 10px}}
 .drift{{color:#7dd3fc;font-size:12px;margin-top:6px}}
 ul{{margin:8px 0 0;padding-left:18px;color:#fca5a5;font-size:12px}}
 footer{{color:#64748b;font-size:12px;margin-top:18px}}
</style>
<h1>AUREN Risk Drift Monitor</h1>
<div class="sub">Live snapshots from {API}/risk · {len(rows)} portfolios · generated {datetime.now(timezone.utc).isoformat(timespec='seconds')}</div>
<div class="grid">{''.join(cards)}</div>
<footer>External agent demo: calls the public AUREN Risk API, stores local SQLite history, reports score drift. Analytics only, not investment advice.</footer>
"""
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)


if __name__ == "__main__":
    sys.exit(main())
