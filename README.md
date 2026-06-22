# Nifty/FNO Directional Options System

## Philosophy
Regime first, strategy second, instrument third.
Classify market state → identify trending instruments → deploy one narrow
trend-follow strategy → Fyers executes. Stand down in chop/event conditions.

## Project Structure
```
nifty_system/
├── README.md                   ← this file
│
├── research/                   ← OFFLINE: run once to validate, not during trading hours
│   ├── indicators.py           ← multi-timeframe indicator engine (all instruments)
│   ├── backtest_v4.py          ← regime-first backtester (Nifty/BankNifty)
│   └── fno_backtest.py         ← batch backtester across F&O universe
│
├── scanner/                    ← DAILY PRE-MARKET: run 08:30–09:00 each morning
│   ├── fno_universe.py         ← pulls NSE F&O list, applies lot-size filter
│   ├── regime_classifier.py    ← daily regime label per instrument
│   ├── scanner.py              ← orchestrates universe → regime → rank → report
│   └── report_template.html    ← Jinja2 HTML report template
│
├── pine/                       ← RUNTIME: runs live in TradingView
│   ├── signal_universal.pine   ← works on any instrument (Nifty, BankNifty, stocks)
│   └── WIRING.md               ← step-by-step Fyers Automate webhook setup
│
└── docs/
    └── WORKFLOW.md             ← daily operating procedure (pre-market → trade → review)
```

## Daily Workflow (see docs/WORKFLOW.md for full detail)
1. 08:30  Run `python scanner/scanner.py` → opens `scanner_report.html`
2. 08:45  Review report, pick 1-2 instruments with clearest regime
3. 09:00  Load chosen instrument on TradingView 15m chart, Pine script active
4. 09:15  Market opens — Pine watches for entry signal, fires webhook on trigger
5. Live   Fyers Automate places order, manages stop/target/trail/EOD square-off
6. 15:30  Download Fyers trade log, update trade journal

## Architecture — Who Owns What
| Layer          | Tool              | Responsibility                              |
|----------------|-------------------|---------------------------------------------|
| Research       | Python (offline)  | Backtest, validate, tune parameters         |
| Morning scan   | Python (08:30)    | Universe filter, regime rank, HTML report   |
| Signal         | PineScript (live) | Entry trigger, trail calc, alert payload    |
| Execution      | Fyers Automate    | Order placement, stop, target, EOD exit     |
| Compliance     | Fyers             | SEBI Algo-ID, audit trail                   |

## Install
```bash
pip install yfinance pandas numpy openpyxl jinja2 requests
```
