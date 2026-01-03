#!/usr/bin/env python3
"""
yfinance_test.py
Quick check if yfinance can fetch stock data.
"""

import yfinance as yf

# Example ticker
ticker = "AAPL"

try:
    stock = yf.Ticker(ticker)
    hist = stock.history(period="1mo")  # last month
    if hist.empty:
        print(f"⚠️ No data returned for {ticker}")
    else:
        print(f"✅ Data fetched for {ticker}:")
        print(hist.tail(5))  # show last 5 rows
except Exception as e:
    print(f"❌ Error fetching data for {ticker}: {e}")
