# Daily Workflow & Fyers Automate Wiring Guide

## Pre-Market (08:30–09:10 IST)

### Step 1 — Run the scanner
```bash
python scanner/scanner.py              # default lot ≤500, top 8 per side
python scanner/scanner.py --lot 300   # tighter capital requirement
```
Opens `scanner_report.html` automatically.

### Step 2 — Read the report (5 minutes)
Look for instruments where:
- Regime = TRENDING_UP or TRENDING_DOWN  (not CHOP_OR_EVENT)
- ADX > 25  (confirmed trend strength)
- PF 1y > 1.2  (historical edge present)
- Score is highest in its direction

Pick at most 2 instruments — one long candidate, one short.
If nothing clears these bars, **stand down for the day**. This is correct behaviour.

### Step 3 — Load on TradingView (09:00–09:10)
- Open NSE:{SYMBOL} on 15m chart
- Apply `pine/signal_universal.pine`
- Confirm the debug table shows correct regime, reasonable ADX/ATR
- Check that the regime background tint (green/red) matches the scanner output

---

## During Market Hours (09:15–15:15)

Pine watches the chart automatically. You do not manage entries manually.

**When a signal fires:**
- A triangle appears on the chart
- Pine fires the webhook alert to Fyers Automate
- Fyers places the option order and sets stop + target
- The yellow trail line updates each bar close — Pine fires TRAIL alerts
  when the trail moves meaningfully (>0.25×ATR) and Automate adjusts the stop

**What you watch:**
- Automate dashboard to confirm order was placed correctly
- That the option type (CE/PE) matches the signal direction
- Nothing else — do not manually intervene unless there is an obvious system failure

**When to manually override (rare):**
- Exchange circuit breaker / trading halt
- Fyers platform outage (check Fyers status page)
- Results/event announced intraday that wasn't in the economic calendar

---

## End of Day (15:15–15:30)

- At 15:15 Pine fires EOD alert → Automate squares off
- At 15:30 download Fyers trade log (Reports > Trade Book)
- Record in your trade journal: entry time, spot entry, premium paid,
  exit reason (STOP/TARGET/TRAIL/EOD), premium exit, net P&L

---

## Fyers Automate Wiring (one-time setup)

### Create one workflow per direction per instrument:
(Example: NIFTY LONG)

**Trigger:**
- Type: Webhook — TradingView Webhook
- Copy the generated URL

**In TradingView alert on signal_universal.pine:**
- Condition: Any alert() call (the script manages message content)
- Webhook URL: paste Fyers URL
- Message: (leave blank — Pine sends the JSON via alert())

**Workflow nodes after trigger:**

```
[Webhook Trigger]
      |
[Condition] action == "ENTRY"
      |
      ├─ YES → [Condition] option_type == "CE"
      |              |
      |          ├─ YES → [Place Order] NIFTY | Current Weekly | ATM | CE | BUY | 1 lot | Market
      |          |              → [Set Stop]   spot - stop_pts
      |          |              → [Set Target] spot + target_pts
      |          └─ NO  → [Place Order] NIFTY | Current Weekly | ATM | PE | BUY | 1 lot | Market
      |                         → [Set Stop]   spot + stop_pts
      |                         → [Set Target] spot - target_pts
      |
[Condition] action == "TRAIL"
      |
      └─ YES → [Modify Stop] new level = spot - new_trail_pts (long)
                                       = spot + new_trail_pts (short)

[Condition] action == "EXIT"
      |
      └─ YES → [Square Off] all positions this strategy

[Wait Until] 15:15 IST → [Square Off] (safety net, runs regardless)
```

### Key Automate settings:
- **Underlying:** NIFTY (or BANKNIFTY / stock symbol per instrument)
- **Expiry:** Current Weekly (Automate selects live — do NOT hardcode)
- **Strike:** ATM (Automate calculates live from spot — do NOT hardcode)
- **Order type:** Market (liquidity exists for Nifty/BankNifty ATM)
- **Lot size:** 1 (start with 1, scale after 30 live trades prove the system)

---

## Monthly Review Checklist

- [ ] Download Fyers trade log CSV
- [ ] Compare signal timestamps vs Pine chart (any mismatches = debug)
- [ ] Calculate actual PF and win rate (target: matches backtest within ±0.3 PF)
- [ ] Check slippage per trade (actual premium paid vs theoretical ATM)
- [ ] If actual PF drifts below 0.9 over 20+ trades, pause and re-run scanner backtest
- [ ] Re-run `research/backtest_v4.py` quarterly to confirm regime parameters still hold
