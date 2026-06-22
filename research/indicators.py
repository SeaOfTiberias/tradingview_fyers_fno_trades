"""
research/indicators.py
Shared indicator engine. Used by both the backtester and the daily scanner.
All functions take a standard OHLCV DataFrame and return a Series or tuple.
"""
import numpy as np
import pandas as pd


def ema(s, n):      return s.ewm(span=n, adjust=False).mean()
def sma(s, n):      return s.rolling(n).mean()

def rsi(close, n=14):
    d = close.diff()
    g = d.clip(lower=0).ewm(alpha=1/n, adjust=False).mean()
    l = (-d.clip(upper=0)).ewm(alpha=1/n, adjust=False).mean()
    return 100 - 100 / (1 + g / l.replace(0, np.nan))

def atr(df, n=14):
    h, l, c = df["High"], df["Low"], df["Close"].shift()
    tr = pd.concat([h-l, (h-c).abs(), (l-c).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1/n, adjust=False).mean()

def adx(df, n=14):
    h, l = df["High"], df["Low"]
    up, dn = h.diff(), -l.diff()
    pdm = np.where((up > dn) & (up > 0), up, 0.0)
    mdm = np.where((dn > up) & (dn > 0), dn, 0.0)
    a = atr(df, n)
    pdi = 100 * pd.Series(pdm, index=df.index).ewm(alpha=1/n, adjust=False).mean() / a
    mdi = 100 * pd.Series(mdm, index=df.index).ewm(alpha=1/n, adjust=False).mean() / a
    dx  = 100 * (pdi - mdi).abs() / (pdi + mdi).replace(0, np.nan)
    return dx.ewm(alpha=1/n, adjust=False).mean(), pdi, mdi

def add_indicators(df):
    """Compute full indicator stack. Returns enriched DataFrame."""
    c = df["Close"]
    out = df.copy()
    out["EMA_5"]   = ema(c, 5)
    out["EMA_20"]  = ema(c, 20)
    out["EMA_200"] = ema(c, 200)
    out["RSI_14"]  = rsi(c, 14)
    out["ATR_14"]  = atr(df, 14)
    adx14, pdi, mdi = adx(df, 14)
    out["ADX_14"]  = adx14
    out["DI_plus"] = pdi
    out["DI_minus"] = mdi
    out["EMA5x20_Cross"] = np.sign(out["EMA_5"] - out["EMA_20"]).diff().fillna(0) / 2
    out["Trend_Regime"] = np.select(
        [(c > out["EMA_200"]) & (out["EMA_20"] > out["EMA_200"]),
         (c < out["EMA_200"]) & (out["EMA_20"] < out["EMA_200"])],
        ["BULL", "BEAR"], default="NEUTRAL")
    return out.round(4)

def classify_regime(daily_df, vix_series=None,
                    adx_trend_min=25, vix_event_max=22):
    """
    Stage 1: per-day regime label. Returns pd.Series indexed by Date.
    Three states: TRENDING_UP | TRENDING_DOWN | CHOP_OR_EVENT
    vix_series: optional pd.Series (Date -> VIX close) for event override.
    """
    df = add_indicators(daily_df)
    adx_ok = df["ADX_14"] > adx_trend_min
    up   = (df["Close"] > df["EMA_200"]) & (df["EMA_20"] > df["EMA_200"])
    down = (df["Close"] < df["EMA_200"]) & (df["EMA_20"] < df["EMA_200"])
    if vix_series is not None:
        vix = vix_series.reindex(df.index, method="ffill")
        vix_stress = vix > vix_event_max
    else:
        vix_stress = pd.Series(False, index=df.index)
    label = pd.Series("CHOP_OR_EVENT", index=df.index)
    label[adx_ok & up   & ~vix_stress] = "TRENDING_UP"
    label[adx_ok & down & ~vix_stress] = "TRENDING_DOWN"
    return label
