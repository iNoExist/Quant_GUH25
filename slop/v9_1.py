#!/usr/bin/env python3
"""
v9_1.py: Integrated Prism + Limex starter script
Fetch canonical S&P-500 tickers, validate with Limex, apply avoids/risk profile,
generate portfolio weights, and submit to Prism API.

Usage: python v9_1.py
"""

import json
import re
import random
import time
from datetime import datetime
import requests
import pathlib
import pandas as pd

# =====================
# CONFIG
# =====================
URL = "www.prism-challenge.com"
PORT = 8082
TEAM_API_CODE = "b615d1bda5b222770daf88ea51a0832b"
BASE = f"http://{URL}:{PORT}"

MIN_YEAR = 2000
INVALID_TICKERS = {"BRK-B", "PSKY", "BF-B"}

# Limex credentials
CONFIG_PATH = pathlib.Path("credentials.json")
with open(CONFIG_PATH) as f:
    creds = json.load(f)

CLIENT_ID = creds["client_id"]
CLIENT_SECRET = creds["client_secret"]
USERNAME = creds["username"]
PASSWORD = creds["password"]

AUTH_URL = creds["auth_url"]

print("Limex credentials loaded.")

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
# LIMEX API
# =====================
def get_access_token():
    headers = {'Accept': 'application/json', 'Content-Type': 'application/x-www-form-urlencoded'}
    data = {
        'grant_type': 'password',
        'client_id': CLIENT_ID,
        'client_secret': CLIENT_SECRET,
        'username': USERNAME,
        'password': PASSWORD
    }
    response = requests.post(AUTH_URL, headers=headers, data=data)
    if response.status_code == 200:
        return response.json()['access_token']
    else:
        raise Exception(f"Failed to get token: {response.status_code}, {response.text}")

def fetch_price_data(symbol, access_token, start="2000-01-01", end=None, period='day'):
    headers = {'Accept': 'application/json', 'Authorization': f'Bearer {access_token}'}

    # Limex endpoint for historical OHLC data (assumes default endpoint)
    url = f"{creds['base_url']}/ohlc"

    start_ts = int(datetime.fromisoformat(start).timestamp())
    end_ts = int(time.time()) if end is None else int(datetime.fromisoformat(end).timestamp())

    params = {'symbol': symbol, 'period': period, 'from': start_ts, 'to': end_ts}
    response = requests.get(url, headers=headers, params=params)
    if response.status_code != 200:
        return None
    data = response.json()
    if not data:
        return None
    df = pd.DataFrame(data)
    if df.empty:
        return None
    return df

# =====================
# S&P-500 TICKERS
# =====================
def fetch_sp500_tickers():
    url = "https://datahub.io/core/s-and-p-500-companies/r/constituents.csv"
    tickers = []
    try:
        r = requests.get(url, timeout=10)
        lines = r.text.splitlines()
        for i, ln in enumerate(lines):
            if i == 0: continue
            parts = ln.split(",")
            if len(parts) < 3: continue
            ticker = parts[0].strip().replace(".", "-")
            try:
                ipo_year = int(parts[2].split("-")[0])
            except Exception:
                ipo_year = None
            if ticker in INVALID_TICKERS or (ipo_year and ipo_year < MIN_YEAR):
                continue
            tickers.append(ticker)
    except:
        tickers = ["AAPL","MSFT","AMZN","NVDA","META","GOOGL","TSLA"]
    return tickers

# =====================
# CONTEXT / RISK
# =====================
def process_context(context_str):
    try: context_json = json.loads(context_str)
    except: context_json = {}
    msg = context_json.get("message","")
    out = {"preferences":{"avoid":[]}}
    match = re.search(r"avoid[s]?\s+(.+)", msg, re.IGNORECASE)
    if match:
        avoids = re.split(r",|\band\b", match.group(1))
        out["preferences"]["avoid"] = [x.strip() for x in avoids if x.strip()]
    return out

def analyze_risk_profile(_):
    return ("moderate",50)

# =====================
# PICK / VALIDATE TICKERS
# =====================
def choose_tickers(context_data, tickers, access_token, n=10, risk_profile=("moderate",50), avoid_list=None):
    avoid_list = avoid_list or []
    avoids = [a.lower() for a in avoid_list]

    def skip(t): return any(a in t.lower() for a in avoids)

    valid = []
    for t in tickers:
        if skip(t): continue
        # validate with Limex price data
        df = fetch_price_data(t, access_token, start="2000-01-01")
        if df is not None:
            valid.append(t)
        if len(valid) >= n:
            break
    random.shuffle(valid)
    return valid[:n]

# =====================
# GENERATE / SUBMIT PORTFOLIO
# =====================
def generate_portfolio(tickers):
    w = 100 // len(tickers)
    portfolio = [(t,w) for t in tickers]
    total = sum(x[1] for x in portfolio)
    if total < 100:
        t, weight = portfolio[0]
        portfolio[0] = (t, weight + (100 - total))
    return portfolio

def send_portfolio(weighted_stocks):
    success, ctx = get_context()
    if not success:
        print("Warning: cannot fetch Prism context, printing portfolio instead.")
        for t,w in weighted_stocks:
            print(f"{t}: {w}%")
        return False, "Context unavailable"
    try:
        ctx_json = json.loads(ctx)
        budget_str = ctx_json.get("message","").split("$")[1].split()[0].replace(",","")
        budget = float(budget_str)
    except:
        budget = 100000  # fallback
    data = [{"ticker":t,"quantity":int(budget*(w/100.0))} for t,w in weighted_stocks]
    return send_post_request("submit", data)

# =====================
# MAIN
# =====================
if __name__ == "__main__":
    ok, info = get_my_current_information()
    print("Team info:", info if ok else "Unable to fetch team info")

    ok, ctx = get_context()
    if not ok:
        print("Warning: Cannot fetch Prism context, will continue locally")
        ctx = "{}"

    context_data = process_context(ctx)
    avoids = context_data.get("preferences",{}).get("avoid",[])
    risk_profile = analyze_risk_profile(context_data)

    tickers = fetch_sp500_tickers()
    print(f"Fetched {len(tickers)} canonical tickers.")

    access_token = get_access_token()
    chosen = choose_tickers(context_data, tickers, access_token, n=10, risk_profile=risk_profile, avoid_list=avoids)
    print("Chosen tickers:", chosen)

    portfolio = generate_portfolio(chosen)
    print("\nGenerated portfolio:")
    for t,w in portfolio:
        print(f"{t}: {w}%")

    success, result = send_portfolio(portfolio)
    if success:
        print("\n✅ Portfolio submitted successfully!")
    else:
        print("\n⚠️ Portfolio submission skipped / error:", result)
