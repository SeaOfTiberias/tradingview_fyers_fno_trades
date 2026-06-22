"""
research/backtest_v4.py
Regime-first backtester for Nifty / BankNifty.
Stage 1: classify regime (Daily). Stage 2: trend-follow only in TRENDING.
"""
import math, sys
import numpy as np
import pandas as pd
import yfinance as yf
sys.path.insert(0, "..")
from research.indicators import add_indicators, classify_regime

# ----------------------------------------------------------------- config
TICKER       = "^NSEI"          # swap to "^NSEBANK" for BankNifty
PERIOD       = "5y"
TRADING_TF   = "1h"
REGIME_TF    = "1d"
CROSS_LB     = 3
ADX_CONFIRM  = 20
ATR_STOP     = 1.5
ATR_TGT      = 2.5
LOT_SIZE     = 75
STRIKE_STEP  = 50
RISK_FREE    = 0.065
IV_FACTOR    = 1.0
SLIPPAGE_PTS = 1.0
COSTS_RT     = 60.0
EOD          = "15:15"
LAST_ENTRY   = "15:00"
EXPIRY_WD    = 1                # Tuesday

# ------------------------------------------------------------ option math
def _N(x): return 0.5*(1+math.erf(x/math.sqrt(2)))

def bs(S, K, T, sig, kind, r=RISK_FREE):
    T=max(T,1e-4); sig=max(sig,1e-3)
    d1=(math.log(S/K)+(r+.5*sig**2)*T)/(sig*math.sqrt(T)); d2=d1-sig*math.sqrt(T)
    return S*_N(d1)-K*math.exp(-r*T)*_N(d2) if kind=="CALL" else K*math.exp(-r*T)*_N(-d2)-S*_N(-d1)

def next_exp(ts):
    days=(EXPIRY_WD-ts.weekday())%7
    e=(ts+pd.Timedelta(days=days)).replace(hour=15,minute=30,second=0)
    return e+pd.Timedelta(days=7) if e<=ts else e

def yrs(a,b): return max((b-a).total_seconds(),1800)/(365*24*3600)

# ----------------------------------------------------------------- fetch
def fetch(ticker, interval, period):
    df = yf.download(ticker, interval=interval, period=period,
                     auto_adjust=False, progress=False)
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df = df.dropna(subset=["Close"])
    if df.index.tz: df.index = df.index.tz_convert("Asia/Kolkata").tz_localize(None)
    return df

# ----------------------------------------------------------------- run
def run():
    print(f"Fetching {TICKER} daily + {TRADING_TF} ...")
    daily = add_indicators(fetch(TICKER, "1d", PERIOD))
    tf    = add_indicators(fetch(TICKER, TRADING_TF, "2y"))
    vix   = fetch("^INDIAVIX", "1d", PERIOD)["Close"]
    label = classify_regime(daily, vix_series=vix)
    span  = max((tf.index[-1]-tf.index[0]).days/365.25, 1e-9)

    # regime breakdown
    dc = label.value_counts(); dt = len(label)
    print(f"\nData: {tf.index[0]:%Y-%m-%d} → {tf.index[-1]:%Y-%m-%d} ({span:.1f}y)")
    print("Regime breakdown (daily):")
    for k in ["TRENDING_UP","TRENDING_DOWN","CHOP_OR_EVENT"]:
        n=dc.get(k,0); print(f"  {k:<16} {n:>4}d  {n/dt:.0%}")

    day    = pd.Series(tf.index.normalize(), index=tf.index)
    regime = day.map(label)
    cross_up = (tf["EMA5x20_Cross"]==1).rolling(CROSS_LB,min_periods=1).max().astype(bool)
    cross_dn = (tf["EMA5x20_Cross"]==-1).rolling(CROSS_LB,min_periods=1).max().astype(bool)
    adx_ok   = tf["ADX_14"] > ADX_CONFIRM
    long_sig  = cross_up & adx_ok & (regime=="TRENDING_UP")
    short_sig = cross_dn & adx_ok & (regime=="TRENDING_DOWN")

    vix_day = vix.reindex(tf.index.normalize(), method="ffill")
    trades, pos = [], None
    for i in range(len(tf)-1):
        t,row,nxt,nt = tf.index[i],tf.iloc[i],tf.iloc[i+1],tf.index[i+1]
        if pos is None:
            s = 1 if long_sig.iloc[i] else (-1 if short_sig.iloc[i] else 0)
            if s and t.strftime("%H:%M") < LAST_ENTRY:
                S=nxt["Open"]; K=round(S/STRIKE_STEP)*STRIKE_STEP
                sig_iv=(vix_day.iloc[i]/100)*IV_FACTOR; exp=next_exp(nt)
                pos=dict(side=s,kind="CALL" if s==1 else "PUT",K=K,exp=exp,
                         sig=sig_iv,entry=S,et=nt,
                         prem_in=bs(S,K,yrs(nt,exp),sig_iv,"CALL" if s==1 else "PUT")+SLIPPAGE_PTS,
                         stop=S-s*ATR_STOP*row["ATR_14"], tgt=S+s*ATR_TGT*row["ATR_14"])
        else:
            s=pos["side"]
            hs = nxt["Low"]<=pos["stop"] if s==1 else nxt["High"]>=pos["stop"]
            ht = nxt["High"]>=pos["tgt"]  if s==1 else nxt["Low"]<=pos["tgt"]
            eod= nt.strftime("%H:%M")>=EOD
            if hs or ht or eod:
                So=pos["stop"] if hs else (pos["tgt"] if ht else nxt["Close"])
                po=max(bs(So,pos["K"],yrs(nt,pos["exp"]),pos["sig"],pos["kind"])-SLIPPAGE_PTS,0.05)
                trades.append(dict(entry_time=pos["et"],type=pos["kind"],
                    spot_pnl=round(s*(So-pos["entry"]),1),
                    opt_pnl=round((po-pos["prem_in"])*LOT_SIZE-COSTS_RT,0),
                    reason="STOP" if hs else ("TGT" if ht else "EOD")))
                pos=None

    res=pd.DataFrame(trades)
    if res.empty: print("No trades on real data — extend period or check data."); return
    w=res["spot_pnl"]>0; wo=res["opt_pnl"]>0
    pfs=res.loc[w,"spot_pnl"].sum()/max(1e-9,-res.loc[~w,"spot_pnl"].sum())
    pfo=res.loc[wo,"opt_pnl"].sum()/max(1e-9,-res.loc[~wo,"opt_pnl"].sum())
    n=len(res); cred="NOISE<30" if n<30 else "rough PF" if n<100 else "usable"
    print(f"\nTrades={n} ({n/span:.1f}/yr)  win={w.mean():.0%}  "
          f"PF_spot={pfs:.2f}  PF_opt={pfo:.2f}  net=₹{res['opt_pnl'].sum():,.0f}")
    print(f"Credibility: {cred} | exits: {res['reason'].value_counts().to_dict()}")
    res.to_excel("backtest_result.xlsx", index=False)
    print("→ backtest_result.xlsx")

if __name__ == "__main__": run()
