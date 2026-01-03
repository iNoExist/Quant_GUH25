#!/usr/bin/env python3
"""
Starter script: fetch canonical S&P-500 tickers, remove invalid ones, choose tickers,
generate portfolio weights, submit to API.

Usage: python v8.py
"""

import json
import re
import random
from datetime import datetime
import requests

# =====================
# CONFIG
# =====================
URL = "www.prism-challenge.com"
PORT = 8082
TEAM_API_CODE = "b615d1bda5b222770daf88ea51a0832b"
BASE = f"http://{URL}:{PORT}"

# =====================
# NETWORK HELPERS
# =====================
def send_get_request(path):
    headers = {"X-API-Code": TEAM_API_CODE}
    try:
        response = requests.get(f"{BASE}/{path}", headers=headers, timeout=10)
    except Exception as e:
        return False, f"Request error: {e}"

    if response.status_code != 200:
        return False, f"Error - server returned {response.status_code}: {response.text}"
    return True, response.text


def send_post_request(path, data=None):
    headers = {"X-API-Code": TEAM_API_CODE, "Content-Type": "application/json"}
    try:
        response = requests.post(f"{BASE}/{path}", json=data, headers=headers, timeout=10)
    except Exception as e:
        return False, f"Post request error: {e}"

    if response.status_code != 200:
        return False, f"Error - server returned {response.status_code}: {response.text}"
    return True, response.text


def get_context():
    return send_get_request("request")


def get_my_current_information():
    return send_get_request("info")


# =====================
# FETCH CANONICAL S&P500 TICKERS
# =====================
def fetch_sp500_tickers():
    """
    Scrape canonical S&P 500 tickers from CSV or Wikipedia.
    Returns list of tickers.
    """
    urls = [
        "https://datahub.io/core/s-and-p-500-companies/r/constituents.csv",
        "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"
    ]
    tickers = []
    # Try CSV
    try:
        r = requests.get(urls[0], timeout=10)
        if r.status_code == 200:
            lines = r.text.splitlines()
            for i, ln in enumerate(lines):
                if i == 0 and "Symbol" in ln:
                    continue
                parts = ln.split(",")
                if parts:
                    tickers.append(parts[0].strip().replace(".", "-"))  # canonical: BRK.B → BRK-B
    except:
        pass

    # Fallback Wikipedia if CSV fails
    if len(tickers) < 400:
        try:
            r = requests.get(urls[1], timeout=10)
            if r.status_code == 200:
                html = r.text
                raw = re.findall(r"<td[^>]*>([A-Z0-9\.\-]{1,6})</td>", html)
                seen = set()
                tickers = []
                for t in raw:
                    t = t.replace(".", "-")
                    if t not in seen:
                        seen.add(t)
                        tickers.append(t)
        except:
            pass

    # Final fallback static list
    if not tickers:
        tickers = ["AAPL", "MSFT", "AMZN", "NVDA", "META", "GOOGL", "TSLA", "BRK-B", "JNJ", "V"]

    return tickers


# =====================
# CHOOSE TICKERS
# =====================
def choose_tickers(context_data, all_tickers, n=10, risk_profile=("moderate", 50), avoid_list=None, seed=42):
    random.seed(seed)
    avoid_list = avoid_list or []
    avoids = [a.lower() for a in avoid_list]

    def skip(t):
        tl = t.lower()
        return any(a in tl for a in avoids)

    filtered = [t for t in all_tickers if not skip(t)]
    if not filtered:
        return []

    profile = str(risk_profile[0]).lower()
    choose_count = n if profile != "aggressive" else max(1, n // 2)

    random.shuffle(filtered)
    return filtered[:choose_count]


# =====================
# PROCESS CONTEXT
# =====================
def process_context(context_str):
    try:
        context_json = json.loads(context_str)
    except:
        context_json = {}
    message = context_json.get("message", "")
    out = {"preferences": {"avoid": []}}

    # find avoids
    avoid_match = re.search(r"avoid[s]?\s+(.+)", message, re.IGNORECASE)
    if avoid_match:
        avoids = re.split(r",|\band\b", avoid_match.group(1))
        avoids = [x.strip() for x in avoids if x.strip()]
        out["preferences"]["avoid"] = avoids
    return out


# =====================
# RISK PROFILE (simple)
# =====================
def analyze_risk_profile(_):
    return ("moderate", 50)


# =====================
# GENERATE PORTFOLIO
# =====================
def generate_portfolio(context_data, risk_profile):
    stocks = context_data.get("available_stocks", [])
    if not stocks:
        return []

    w = 100 // len(stocks)
    portfolio = [(t, w) for t in stocks]

    # adjust remainder
    total = sum(x[1] for x in portfolio)
    if total < 100:
        t, weight = portfolio[0]
        portfolio[0] = (t, weight + (100 - total))
    return portfolio


# =====================
# SUBMIT PORTFOLIO
# =====================
def send_portfolio(weighted_stocks):
    """
    Convert (ticker, weight) → {"ticker":..., "quantity":...} and submit
    """
    success, ctx = get_context()
    if not success:
        return False, "Could not fetch context"

    # get budget
    try:
        ctx_json = json.loads(ctx)
        msg = ctx_json.get("message", "")
        budget_str = msg.split("$")[1].split()[0].replace(",", "")
        budget = float(budget_str)
    except:
        return False, "Could not determine budget from context"

    data = []
    for ticker, weight in weighted_stocks:
        qty = int(budget * (weight / 100.0))
        if qty > 0:
            data.append({"ticker": ticker, "quantity": qty})

    return send_post_request("submit", data)


# =====================
# MAIN
# =====================
if __name__ == "__main__":
    ok, info = get_my_current_information()
    print("Team info:", info if ok else "Unable to fetch team info")

    ok, ctx = get_context()
    if not ok:
        print("Error getting context:", ctx)
        exit(1)

    print("\nContext:", ctx)

    context_data = process_context(ctx)

    tickers = fetch_sp500_tickers()
    print(f"Fetched {len(tickers)} canonical tickers")

    avoids = context_data.get("preferences", {}).get("avoid", [])
    risk_profile = analyze_risk_profile(context_data)
    print("Risk profile:", risk_profile)

    chosen = choose_tickers(context_data, tickers, n=10, risk_profile=risk_profile, avoid_list=avoids)
    print("Chosen tickers:", chosen)

    context_data["available_stocks"] = chosen
    portfolio = generate_portfolio(context_data, risk_profile)

    print("\nGenerated portfolio:")
    for t, w in portfolio:
        print(f"  {t}: {w}%")

    success, result = send_portfolio(portfolio)
    if success:
        print("\n✅ Portfolio submitted successfully!")
        print(result)
    else:
        print("\n❌ Error submitting portfolio:")
        print(result)
