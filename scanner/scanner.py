"""
scanner/scanner.py
Run every morning 08:30–09:00 IST.
Scans the F&O universe, classifies regime per instrument,
ranks by trend quality, outputs an HTML report.

Usage:  python scanner/scanner.py
        python scanner/scanner.py --lot 300   (tighter lot filter)
        python scanner/scanner.py --top 10    (show top N per direction)
"""
import argparse
import math
import sys
import os
import webbrowser
from datetime import datetime

import numpy as np
import pandas as pd
import yfinance as yf

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from research.indicators import add_indicators, classify_regime
from scanner.fno_universe import get_fno_universe

# ----------------------------------------------------------------- config
DEFAULT_LOT   = 500
DEFAULT_TOP   = 8
PERIOD_DAILY  = "1y"
ADX_TREND_MIN = 25
VIX_EVENT_MAX = 22
ATR_MULT_STOP = 1.5
ATR_MULT_TGT  = 2.5
OUT_FILE      = "scanner_report.html"

# ---------------------------------------------------------------- scoring
def score_instrument(df_daily):
    """
    Runs a quick 1y trend-follow backtest on daily data.
    Returns (profit_factor, win_rate, trade_count, avg_rr).
    Simple entry: EMA5x20 cross while regime=TRENDING.
    Exit: 1.5xATR stop / 2.5xATR target (next day open fill).
    """
    df = add_indicators(df_daily)
    label = classify_regime(df_daily)
    cross_up = (df["EMA5x20_Cross"]==1).shift(1).fillna(False)  # previous bar signal
    cross_dn = (df["EMA5x20_Cross"]==-1).shift(1).fillna(False)
    adx_ok   = df["ADX_14"].shift(1) > 20

    trades, pos = [], None
    for i in range(1, len(df)):
        row = df.iloc[i]; prev = df.iloc[i-1]; t = df.index[i]
        regime = label.get(t.normalize() if hasattr(t,'normalize') else t, "CHOP_OR_EVENT")
        if pos is None:
            s = (1 if cross_up.iloc[i] and adx_ok.iloc[i] and regime=="TRENDING_UP"
                 else (-1 if cross_dn.iloc[i] and adx_ok.iloc[i] and regime=="TRENDING_DOWN"
                 else 0))
            if s:
                e = row["Open"]
                pos = dict(side=s, entry=e,
                           stop=e - s*ATR_MULT_STOP*prev["ATR_14"],
                           tgt=e  + s*ATR_MULT_TGT *prev["ATR_14"])
        else:
            s = pos["side"]
            hs = row["Low"]<=pos["stop"] if s==1 else row["High"]>=pos["stop"]
            ht = row["High"]>=pos["tgt"] if s==1 else row["Low"]<=pos["tgt"]
            if hs or ht:
                ex = pos["stop"] if hs else pos["tgt"]
                trades.append(s*(ex-pos["entry"]))
                pos = None

    if len(trades) < 3:
        return 0.0, 0.0, len(trades), 0.0
    t = pd.Series(trades)
    wins = t[t>0]; loss = t[t<0]
    pf = wins.sum() / max(1e-9, -loss.sum())
    wr = (t>0).mean()
    avg_rr = wins.mean() / max(1e-9, -loss.mean()) if len(loss) else 0.0
    return round(pf,2), round(wr,2), len(t), round(avg_rr,2)

# ------------------------------------------------------------------ scan
def scan_universe(universe_df, vix_close):
    rows = []
    n = len(universe_df)
    for i, inst in universe_df.iterrows():
        ticker = inst["yf_ticker"]
        sym    = inst["symbol"]
        print(f"  [{i+1}/{n}] {sym:<14}", end=" ", flush=True)
        try:
            raw = yf.download(ticker, period=PERIOD_DAILY, interval="1d",
                              auto_adjust=False, progress=False)
            if isinstance(raw.columns, pd.MultiIndex):
                raw.columns = raw.columns.get_level_values(0)
            raw = raw.dropna(subset=["Close"])
            if len(raw) < 60:
                print("skip (insufficient data)"); continue

            df = add_indicators(raw)
            vix_s = pd.Series(vix_close, index=[vix_close.index[-1]])
            label = classify_regime(raw, vix_series=vix_s.reindex(raw.index, method="ffill"))
            today_regime = label.iloc[-1]

            # current state
            last = df.iloc[-1]
            adx_val  = round(last["ADX_14"], 1)
            atr_val  = round(last["ATR_14"], 2)
            close    = round(last["Close"], 1)
            pct_ema200 = round((close / last["EMA_200"] - 1) * 100, 1)
            rsi_val  = round(last["RSI_14"], 1)

            # ATR-based stop and target in points
            stop_pts = round(ATR_MULT_STOP * atr_val, 1)
            tgt_pts  = round(ATR_MULT_TGT  * atr_val, 1)

            # quick backtest quality score (1y daily)
            pf, wr, tc, avg_rr = score_instrument(raw)

            rows.append(dict(
                symbol=sym, name=inst["name"], lot=inst["lot_size"],
                is_index=inst["is_index"],
                regime=today_regime, close=close,
                adx=adx_val, rsi=rsi_val,
                pct_ema200=pct_ema200,
                atr=atr_val, stop_pts=stop_pts, tgt_pts=tgt_pts,
                pf_1y=pf, win_rate=wr, trades_1y=tc, avg_rr=avg_rr,
                score=round(pf * wr * min(tc/5, 1.0), 3)  # composite: PF × WR × trade-count weight
            ))
            print(f"regime={today_regime:<15} ADX={adx_val:>5} PF={pf}")
        except Exception as e:
            print(f"ERROR: {e}")
    return pd.DataFrame(rows)

# ---------------------------------------------------------------- report
HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>FNO Morning Scanner — {date}</title>
<style>
  body{{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;
        background:#0f1117;color:#e0e0e0;margin:0;padding:24px}}
  h1{{color:#fff;margin-bottom:4px;font-size:1.4rem}}
  .meta{{color:#888;font-size:.85rem;margin-bottom:24px}}
  h2{{font-size:1rem;margin:28px 0 8px;color:#aaa;text-transform:uppercase;letter-spacing:.06em}}
  table{{width:100%;border-collapse:collapse;font-size:.82rem;margin-bottom:32px}}
  th{{background:#1e2130;color:#aaa;padding:8px 10px;text-align:left;
      border-bottom:1px solid #2a2d3e;font-weight:500}}
  td{{padding:7px 10px;border-bottom:1px solid #1a1d28}}
  tr:hover td{{background:#1a1d28}}
  .bull{{color:#26c281}} .bear{{color:#e05c5c}} .neutral{{color:#aaa}}
  .badge{{display:inline-block;padding:2px 8px;border-radius:4px;font-size:.76rem;font-weight:600}}
  .badge-bull{{background:#1a3a2a;color:#26c281}}
  .badge-bear{{background:#3a1a1a;color:#e05c5c}}
  .badge-chop{{background:#2a2a1a;color:#aaa}}
  .warn{{background:#2a1f00;border-left:3px solid #f0a500;padding:10px 14px;
         border-radius:4px;font-size:.83rem;margin-bottom:20px;color:#f0c040}}
  .idx-tag{{font-size:.72rem;color:#5b8dd9;margin-left:6px}}
</style>
</head>
<body>
<h1>FNO Morning Scanner</h1>
<div class="meta">Generated {datetime} IST &nbsp;|&nbsp; VIX: {vix:.2f} &nbsp;|&nbsp;
Universe: {total} instruments &nbsp;|&nbsp; Lot filter: ≤ {lot_filter}</div>

<div class="warn">⚠ Regime and score are based on DAILY data as of previous close.
Verify on TradingView before placing any trade. This is a shortlist, not a recommendation.</div>

<h2>🟢 Trending Up — Call candidates</h2>
{table_up}

<h2>🔴 Trending Down — Put candidates</h2>
{table_dn}

<h2>⬜ Standing Down (Chop / Event)</h2>
{table_chop}

<p style="color:#555;font-size:.78rem;margin-top:40px">
Columns: ADX = trend strength (>25 = trending) | PF = 1y backtest profit factor |
WR = win rate | Trades = backtest trade count | Stop = 1.5×ATR pts | Tgt = 2.5×ATR pts |
Score = PF × WR × trade-weight (higher = cleaner setup, not a guarantee)
</p>
</body></html>"""

def make_table(df, direction):
    if df.empty:
        return "<p style='color:#555'>None today.</p>"
    cols = ["symbol","name","lot","close","adx","rsi","pct_ema200",
            "stop_pts","tgt_pts","pf_1y","win_rate","trades_1y","score"]
    heads = ["Symbol","Name","Lot","Close","ADX","RSI","vs EMA200%",
             "Stop pts","Tgt pts","PF 1y","Win%","Trades","Score"]
    html = ["<table><tr>" + "".join(f"<th>{h}</th>" for h in heads) + "</tr>"]
    for _, r in df.iterrows():
        idx_tag = '<span class="idx-tag">[INDEX]</span>' if r.get("is_index") else ""
        cells = [
            f'<b>{r["symbol"]}</b>{idx_tag}', r["name"], r["lot"],
            f'{r["close"]:,.0f}',
            f'<span class="{"bull" if r["adx"]>25 else "neutral"}">{r["adx"]}</span>',
            f'{r["rsi"]}',
            f'<span class="{"bull" if r["pct_ema200"]>0 else "bear"}">{r["pct_ema200"]:+.1f}%</span>',
            r["stop_pts"], r["tgt_pts"],
            f'<b class="{"bull" if r["pf_1y"]>1.2 else ("bear" if r["pf_1y"]<0.9 else "neutral")}">{r["pf_1y"]}</b>',
            f'{r["win_rate"]:.0%}', r["trades_1y"],
            f'<b>{r["score"]:.3f}</b>'
        ]
        html.append("<tr>" + "".join(f"<td>{c}</td>" for c in cells) + "</tr>")
    html.append("</table>")
    return "\n".join(html)

# ------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lot", type=int, default=DEFAULT_LOT)
    ap.add_argument("--top", type=int, default=DEFAULT_TOP)
    args = ap.parse_args()

    print(f"FNO Scanner — {datetime.now():%Y-%m-%d %H:%M}")
    print(f"Lot filter: ≤{args.lot}  |  Top N per side: {args.top}")

    print("\nFetching India VIX ...")
    vix_raw = yf.download("^INDIAVIX", period="5d", interval="1d",
                          auto_adjust=False, progress=False)
    if isinstance(vix_raw.columns, pd.MultiIndex):
        vix_raw.columns = vix_raw.columns.get_level_values(0)
    vix_close = vix_raw["Close"].dropna()
    vix_today = float(vix_close.iloc[-1])
    print(f"VIX: {vix_today:.2f}")

    if vix_today > VIX_EVENT_MAX:
        print(f"⚠ VIX {vix_today:.1f} > {VIX_EVENT_MAX} — event/stress regime. "
              f"Scanner will show chop for most instruments. Consider standing down.")

    print("\nFetching F&O universe ...")
    universe = get_fno_universe(max_lot_size=args.lot)
    print(f"Universe: {len(universe)} instruments after lot filter\n")

    print("Scanning ...")
    results = scan_universe(universe, vix_close)

    if results.empty:
        print("No results — check connectivity."); return

    up   = results[results["regime"]=="TRENDING_UP"].sort_values("score", ascending=False).head(args.top)
    dn   = results[results["regime"]=="TRENDING_DOWN"].sort_values("score", ascending=False).head(args.top)
    chop = results[results["regime"]=="CHOP_OR_EVENT"].sort_values("adx", ascending=False)

    html = HTML_TEMPLATE.format(
        date=datetime.now().strftime("%Y-%m-%d"),
        datetime=datetime.now().strftime("%Y-%m-%d %H:%M"),
        vix=vix_today, total=len(results), lot_filter=args.lot,
        table_up=make_table(up, "up"),
        table_dn=make_table(dn, "dn"),
        table_chop=make_table(chop, "chop"),
    )

    with open(OUT_FILE, "w") as f:
        f.write(html)
    print(f"\n✓ Report → {OUT_FILE}")
    print(f"  TRENDING_UP: {len(up)}  TRENDING_DOWN: {len(dn)}  CHOP: {len(chop)}")
    webbrowser.open(OUT_FILE)

    # Telegram push (silent no-op if tokens not set)
    from scanner.notify import send, format_report
    msg = format_report(up, dn, vix_today, datetime.now().strftime("%Y-%m-%d"))
    if send(msg):
        print("Telegram notification sent")
    else:
        print("(Telegram not configured — set TELEGRAM_BOT_TOKEN + TELEGRAM_CHAT_ID to enable)")

if __name__ == "__main__":
    main()
