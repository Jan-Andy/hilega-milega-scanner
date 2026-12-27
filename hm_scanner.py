import io
import requests
import numpy as np
import pandas as pd
import yfinance as yf
from datetime import datetime

# --- SETTINGS ---
SCAN_UNIVERSE = "NIFTY500"  # "NIFTY500" (~20 sec) or "ALL_NSE" (~2 min)
MIN_PRICE = 50              # Skip stocks below ₹50
MIN_VOLUME = 500_000        # Minimum daily volume
# ----------------

def get_symbols(universe):
    headers = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"}
    try:
        if universe == "ALL_NSE":
            url = "https://nseindia.com"
            df = pd.read_csv(io.StringIO(requests.get(url, headers=headers, timeout=15).text))
            df.columns = df.columns.str.strip()
            return [f"{s}.NS" for s in df[df["SERIES"] == "EQ"]["SYMBOL"].dropna()]
        else:
            url = "https://nseindia.com"
            df = pd.read_csv(io.StringIO(requests.get(url, headers=headers, timeout=15).text))
            df.columns = df.columns.str.strip()
            return [f"{s}.NS" for s in df["Symbol"].dropna()]
    except Exception as e:
        print(f"NSE CSV blocked ({e}). Using backup Nifty 50 list...")
        backup = ["RELIANCE", "TCS", "HDFCBANK", "ICICIBANK", "INFY", "SBIN", "BHARTIARTL",
                  "ITC", "LT", "AXISBANK", "KOTAKBANK", "BAJFINANCE", "SUNPHARMA", "TITAN",
                  "MARUTI", "ULTRACEMCO", "TATAMOTORS", "NTPC", "M&M", "POWERGRID"]
        return [f"{s}.NS" for s in backup]

def wilder_rsi(series, period=9):
    delta = series.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))

def weighted_ma(series, period=21):
    weights = np.arange(1, period + 1)
    return series.rolling(period).apply(lambda x: np.dot(x, weights) / weights.sum(), raw=True)

def compute_hm(close_series):
    rsi9 = wilder_rsi(close_series, 9)
    ema3 = rsi9.ewm(span=3, adjust=False).mean()
    wma21 = weighted_ma(rsi9, 21)
    return rsi9, ema3, wma21

symbols = get_symbols(SCAN_UNIVERSE)
print(f"Scanning {len(symbols)} NSE stocks ({SCAN_UNIVERSE})...")

buy_candidates = []
for i in range(0, len(symbols), 150):
    batch = symbols[i : i + 150]
    data = yf.download(batch, period="1y", interval="1d", group_by="ticker", progress=False, threads=True)

    for sym in batch:
        try:
            df = data[sym].dropna() if len(batch) > 1 else data.dropna()
            if len(df) < 160 or df["Close"].iloc[-1] < MIN_PRICE or df["Volume"].iloc[-1] < MIN_VOLUME:
                continue

            d_rsi, d_ema3, d_wma21 = compute_hm(df["Close"])
            d_sma5 = df["Close"].rolling(5).mean()

            daily_cross_up = (d_ema3.iloc[-2] <= d_wma21.iloc[-2]) and (d_ema3.iloc[-1] > d_wma21.iloc[-1])
            daily_bullish = daily_cross_up and (d_rsi.iloc[-1] > 50) and (df["Close"].iloc[-1] > d_sma5.iloc[-1])

            if not daily_bullish:
                continue

            weekly_close = df["Close"].resample("W-FRI").last().dropna()
            if len(weekly_close) < 30:
                continue

            w_rsi, w_ema3, w_wma21 = compute_hm(weekly_close)
            weekly_bullish = (w_rsi.iloc[-1] > 50) and (w_ema3.iloc[-1] > w_wma21.iloc[-1])

            if weekly_bullish:
                buy_candidates.append({
                    "Symbol": sym.replace(".NS", ""),
                    "Close_INR": round(float(df["Close"].iloc[-1]), 2),
                    "Daily_RSI": round(float(d_rsi.iloc[-1]), 2),
                    "Daily_EMA3": round(float(d_ema3.iloc[-1]), 2),
                    "Daily_WMA21": round(float(d_wma21.iloc[-1]), 2),
                    "Weekly_RSI": round(float(w_rsi.iloc[-1]), 2),
                })
        except Exception:
            continue

results_df = pd.DataFrame(buy_candidates)
print(f"\nScan complete at {datetime.now().strftime('%Y-%m-%d %H:%M')} | Matches found: {len(results_df)}\n")

if not results_df.empty:
    print(results_df.to_string(index=False))
else:
    print("No stocks met all Daily + Weekly Hilega Milega criteria on the latest session.")
