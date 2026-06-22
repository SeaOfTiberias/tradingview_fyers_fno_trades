"""
scanner/fno_universe.py
Fetches current NSE F&O stock list, applies lot-size filter,
returns a clean list ready for the regime scanner.
Lot sizes sourced from NSE's official equity derivatives list.
"""
import io
import requests
import pandas as pd

# NSE equity derivatives participant list (updated monthly by NSE)
FNO_LIST_URL = ("https://archives.nseindia.com/content/fo/"
                "fo_mktlots.csv")
HEADERS = {"User-Agent": "Mozilla/5.0", "Referer": "https://www.nseindia.com/"}

# Always-include index instruments regardless of lot size filter
INDEX_INSTRUMENTS = [
    {"symbol": "^NSEI",    "name": "NIFTY 50",      "lot": 75,  "yf_ticker": "^NSEI"},
    {"symbol": "^NSEBANK", "name": "BANK NIFTY",    "lot": 30,  "yf_ticker": "^NSEBANK"},
    {"symbol": "MIDCPNIFTY","name": "MIDCAP NIFTY", "lot": 50,  "yf_ticker": "NIFTY_MID_SELECT.NS"},
]

def get_fno_universe(max_lot_size: int = 500, use_cache: bool = True) -> pd.DataFrame:
    """
    Returns DataFrame with columns:
      symbol, name, lot_size, yf_ticker, is_index
    Filtered to lot_size <= max_lot_size (plus always-include indices).
    """
    # --- try to fetch from NSE
    stocks = []
    try:
        r = requests.get(FNO_LIST_URL, headers=HEADERS, timeout=10)
        if r.status_code == 200:
            raw = pd.read_csv(io.StringIO(r.text), skiprows=1)
            # NSE format: SYMBOL in col 0, lot size spread across expiry cols (take first non-null)
            raw.columns = raw.columns.str.strip()
            symbol_col = raw.columns[0]
            lot_cols = [c for c in raw.columns if c not in [symbol_col, "Unnamed: 0"]]
            for _, row in raw.iterrows():
                sym = str(row[symbol_col]).strip()
                if not sym or sym.upper() in ("SYMBOL", ""):
                    continue
                lot = None
                for col in lot_cols:
                    try:
                        v = int(str(row[col]).replace(",", "").strip())
                        if v > 0:
                            lot = v
                            break
                    except Exception:
                        continue
                if lot and lot <= max_lot_size:
                    stocks.append({"symbol": sym, "name": sym,
                                   "lot_size": lot, "yf_ticker": f"{sym}.NS",
                                   "is_index": False})
            print(f"NSE F&O list: {len(stocks)} stocks with lot ≤ {max_lot_size}")
    except Exception as e:
        print(f"NSE fetch failed ({e}), using curated fallback list")

    # --- fallback: curated high-liquidity list if NSE is unreachable
    if not stocks:
        stocks = [
            {"symbol":"RELIANCE","name":"Reliance Industries","lot_size":250,"yf_ticker":"RELIANCE.NS","is_index":False},
            {"symbol":"TCS",     "name":"Tata Consultancy",   "lot_size":175,"yf_ticker":"TCS.NS",     "is_index":False},
            {"symbol":"HDFCBANK","name":"HDFC Bank",          "lot_size":550,"yf_ticker":"HDFCBANK.NS","is_index":False},
            {"symbol":"INFY",    "name":"Infosys",            "lot_size":300,"yf_ticker":"INFY.NS",    "is_index":False},
            {"symbol":"ICICIBANK","name":"ICICI Bank",        "lot_size":700,"yf_ticker":"ICICIBANK.NS","is_index":False},
            {"symbol":"AXISBANK","name":"Axis Bank",          "lot_size":625,"yf_ticker":"AXISBANK.NS","is_index":False},
            {"symbol":"WIPRO",   "name":"Wipro",              "lot_size":500,"yf_ticker":"WIPRO.NS",   "is_index":False},
            {"symbol":"SBIN",    "name":"State Bank of India","lot_size":750,"yf_ticker":"SBIN.NS",    "is_index":False},
            {"symbol":"TATAMOTORS","name":"Tata Motors",     "lot_size":550,"yf_ticker":"TATAMOTORS.NS","is_index":False},
            {"symbol":"BAJFINANCE","name":"Bajaj Finance",   "lot_size":125,"yf_ticker":"BAJFINANCE.NS","is_index":False},
        ]
        stocks = [s for s in stocks if s["lot_size"] <= max_lot_size]
        print(f"Using fallback list: {len(stocks)} stocks with lot ≤ {max_lot_size}")

    # --- always include indices
    idx_rows = [dict(**i, is_index=True) for i in INDEX_INSTRUMENTS]

    df = pd.DataFrame(idx_rows + stocks)
    return df[["symbol","name","lot_size","yf_ticker","is_index"]].reset_index(drop=True)


if __name__ == "__main__":
    u = get_fno_universe(max_lot_size=500)
    print(u.to_string(index=False))
    print(f"\nTotal: {len(u)} instruments")
