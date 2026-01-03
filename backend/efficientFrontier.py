#!/usr/bin/env python3
"""
efficientFrontier.py
Computes Efficient Frontier allocation for selected tickers.
Fetches historical prices from yfinance if cache is missing or incomplete.
"""

import json
from pathlib import Path
import numpy as np
import yfinance as yf

CACHE_FILE = Path("price_cache.json")
DEFAULT_START = "2024-01-01"
DEFAULT_END = "2025-01-01"


# ===================== CACHE HELPERS =====================
def load_price_cache():
    if CACHE_FILE.exists():
        try:
            with open(CACHE_FILE, "r") as f:
                return json.load(f)
        except:
            return {}
    return {}


def save_price_cache(cache):
    with open(CACHE_FILE, "w") as f:
        json.dump(cache, f)


def update_price_cache_from_yfinance(tickers):
    """Fetch historical prices from yfinance and update cache"""
    cache = load_price_cache()
    for t in tickers:
        try:
            stock = yf.Ticker(t)
            hist = stock.history(start=DEFAULT_START, end=DEFAULT_END)
            if hist.empty:
                continue
            close_prices = hist['Close'].tolist()
            if close_prices:
                cache[t] = close_prices
        except Exception as e:
            print(f"Warning: Could not fetch {t}: {e}")
            continue
    save_price_cache(cache)
    return cache


# ===================== EF HELPERS =====================
def compute_log_returns(prices):
    return np.log(np.array(prices[1:]) / np.array(prices[:-1]))


def compute_cov_matrix(cache):
    tickers = list(cache.keys())
    matrices = []
    for t in tickers:
        if len(cache[t]) < 2:
            continue
        matrices.append(compute_log_returns(cache[t]))

    if not matrices:
        return None, None

    min_len = min(len(m) for m in matrices)
    matrices = [m[-min_len:] for m in matrices]
    returns = np.vstack(matrices)

    mean_returns = np.mean(returns, axis=1)
    cov_matrix = np.cov(returns)
    return tickers, (mean_returns, cov_matrix)


def min_variance_weights(cov_matrix):
    inv_cov = np.linalg.pinv(cov_matrix)
    ones = np.ones(len(cov_matrix))
    w = inv_cov @ ones
    return w / w.sum()


# ===================== MAIN API =====================
def build_efficient_portfolio(ctx, budget=1000):
    """
    ctx: Prism context JSON dict
    budget: maximum spend
    returns: list of {"ticker": T, "quantity": Q}
    """
    # Example: extract available tickers from context, fallback static
    tickers = ctx.get("available_stocks", ["AAPL", "MSFT", "NVDA", "AMZN", "TSLA", "JPM", "XOM"])

    cache = load_price_cache()
    if not cache or any(t not in cache for t in tickers):
        print("⚡ Fetching historical prices from yfinance...")
        cache = update_price_cache_from_yfinance(tickers)

    tickers, stats = compute_cov_matrix(cache)
    if not tickers or not stats:
        print("⚠️ Not enough price data to compute EF")
        return []

    mean_returns, cov_matrix = stats
    weights = min_variance_weights(cov_matrix)

    # Build portfolio with budget
    portfolio = []
    for i, t in enumerate(tickers):
        price = cache[t][-1]
        qty = int((weights[i] * budget) // price)
        if qty > 0:
            portfolio.append({"ticker": t, "quantity": qty})
    return portfolio


# ===================== RUN STANDALONE =====================
if __name__ == "__main__":
    sample_ctx = {"available_stocks": ["AAPL", "MSFT", "NVDA", "AMZN", "TSLA", "JPM", "XOM"]}
    port = build_efficient_portfolio(sample_ctx, budget=1000)
    print("Efficient Frontier portfolio:", port)
