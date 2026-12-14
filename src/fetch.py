"""Download option chains with yfinance (run on your own computer; takes 1-2 minutes).

    pip install yfinance pandas
    python src/fetch.py

Writes data/raw/chains.csv.gz (every listed call and put up to two years out, with bid, ask, last price, volume, open
interest and Yahoo's own implied volatility for comparison) and data/raw/market.json (spot prices, dividend yields and the
Treasury yields used as the risk-free curve), stamped with the download time.
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import pandas as pd
import yfinance as yf

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
TICKERS = ["SPY", "AAPL", "NVDA", "MSFT", "AMZN", "TSLA", "JPM"]
RATES = {"^IRX": 0.25, "^FVX": 5.0, "^TNX": 10.0}

if __name__ == "__main__":
    RAW.mkdir(parents=True, exist_ok=True)
    now = dt.datetime.now(dt.timezone.utc)
    frames, market = [], {"downloaded_utc": now.isoformat(), "tickers": {}, "rates": {}}
    for sym, years in RATES.items():
        h = yf.Ticker(sym).history(period="5d")["Close"].dropna()
        market["rates"][str(years)] = float(h.iloc[-1]) / 100
    for t in TICKERS:
        tk = yf.Ticker(t)
        hist = tk.history(period="5d")["Close"].dropna()
        info = {}
        try:
            info = tk.info
        except Exception:
            pass
        dy = info.get("dividendYield") or info.get("trailingAnnualDividendYield") or 0.0
        dy = dy / 100 if dy > 0.2 else dy   # yfinance has reported this both as a fraction and as a percent
        market["tickers"][t] = {"spot": float(hist.iloc[-1]), "dividend_yield": float(dy)}
        exps = [e for e in tk.options if (pd.Timestamp(e) - pd.Timestamp(now.date())).days <= 730]
        for e in exps:
            ch = tk.option_chain(e)
            for kind, df in (("call", ch.calls), ("put", ch.puts)):
                df = df[["contractSymbol", "strike", "bid", "ask", "lastPrice", "volume", "openInterest", "impliedVolatility", "lastTradeDate"]].copy()
                df["ticker"], df["expiry"], df["type"] = t, e, kind
                frames.append(df)
        print(t, len(exps), "expiries", flush=True)
    pd.concat(frames).to_csv(RAW / "chains.csv.gz", index=False)
    (RAW / "market.json").write_text(json.dumps(market, indent=1))
    print("saved", RAW / "chains.csv.gz")
