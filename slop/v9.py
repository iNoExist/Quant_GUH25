#!/usr/bin/env python3
"""
Starter script: fetch canonical S&P-500 tickers, remove invalid ones, validate trading period via Limex,
choose tickers, generate portfolio weights, submit to Prism API.

Usage: python v9.py
"""

import json
import re
import random
import time
from datetime import datetime, timedelta
import requests
import pandas as pd
import pathlib

# =====================
# CONFIG
# =====================
URL = "www.prism-challenge.com"
PORT = 8082
TEAM_API_CODE = "b615d1bda5b222770daf88ea51a0832b"
BASE = f"http://{URL}:{PORT}"

# Limex API credentials
config_path = pathlib.Path("credentials.json")
with open(config_path) as f:
    creds = json.load(f)

CLIENT_ID = creds["client_id"]
CLIENT_SECRET = creds["client_secret"]
USERNAME = creds["username"]
PASSWORD = creds["password"]
AUTH_URL = creds["auth_url"]
PRICE_HIST_URL = creds["base_url"] + "/price_history"

# Problematic tickers to remove
INVALID_TICKERS = {"BRK-B", "PSKY", "BF-B"}

# Minimum IPO date to consider
MIN_YEAR = 2000

# =====================
# NETWORK HELPERS (Prism)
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
# LIMEX API HELPERS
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

def fetch_price_data(symbol, access_token, start=None, end=None, period='day'):
    headers = {'Accept': 'application/json', 'Authorization': f'Bearer {access_token}'}
    if start is None:
        from_time = int(time.time()) - (3*24*60*60)
    else:
        from_time = int(datetime.fromisoformat(start).timestamp()) if isinstance(start, str) else int(start.timestamp())
    if end is None:
        to_time = int(time.time())
    else:
        to_time = int(datetime.fromisoformat(end).timestamp()) if isinstance(end, str) else int(end.timestamp())
    if from_time >= to_time:
        raise ValueError("start must be earlier than end")
    params = {'symbol': symbol, 'period': period, 'from': from_time, 'to': to_time}
    response = requests.get(PRICE_HIST_URL, headers=headers, params=params)
    if response.status_code != 200:
        return None
    df = pd.DataFrame(response.json())
    if df.empty:
        return None
    df['timestamp'] = pd.to_datetime(df['timestamp'], unit='s')
    df.set_index('timestamp', inplace=True)
    return df

# =====================
# FETCH CANONICAL S&P500 TICKERS
# =====================
def fetch_sp500_tickers():
    urls = [
        "https://datahub.io/core/s-and-p-500-companies/r/constituents.csv",
        "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"
    ]
    tickers = []
    # Try CSV
    try:
        r = requests.get(urls[0], timeout=10)
        r.raise_for_status()
        lines = r.text.splitlines()
        for i, ln in enumerate(lines):
            if i == 0: continue
            parts = ln.split(",")
            ticker = parts[0].strip().replace(".", "-")
            try:
                ipo_year = int(parts[2].split("-")[0])
            except:
                ipo_year = MIN_YEAR
            if ticker in INVALID_TICKERS: continue
            if ipo_year < MIN_YEAR: continue
            tickers.append(ticker)
    except:
        pass
    if not tickers or len(tickers)<100:
        # fallback Wikipedia scrape
        try:
            r = requests.get(urls[1], timeout=10)
            html = r.text
            raw = re.findall(r"<td[^>]*>([A-Z0-9\.\-]{1,6})</td>", html)
            seen = set()
            tickers = []
            for t in raw:
                t = t.replace(".", "-")
                if t in seen: continue
                seen.add(t)
                tickers.append(t)
        except:
            tickers = ["AAPL","MSFT","AMZN","NVDA","META","GOOGL","TSLA","JNJ","V"]
    return tickers[:100]  # top 100

# =====================
# CHOOSE TICKERS
# =====================
def choose_tickers(context_data, all_tickers, access_token, n=10, risk_profile=("moderate",50), avoid_list=None):
    avoid_list = avoid_list or []
    avoids = [a.lower() for a in avoid_list]

    def skip(t):
        tl = t.lower()
        return any(a in tl for a in avoids)

    filtered = []
    start, end = None, None
    # extract trading period from context
    try:
        ctx_json = json.loads(context_data)
        msg = ctx_json.get("message","")
        start_str = re.search(r'from (\d{4}-\d{2}-\d{2})', msg)
        end_str = re.search(r'to (\d{4}-\d{2}-\d{2})', msg)
        if start_str: start = start_str.group(1)
        if end_str: end = end_str.group(1)
    except:
        pass

    for t in all_tickers:
        if skip(t): continue
        try:
            df = fetch_price_data(t, access_token, start=start, end=end)
            if df is not None and not df.empty:
                filtered.append(t)
        except:
            continue

    random.shuffle(filtered)
    profile = str(risk_profile[0]).lower()
    choose_count = n if profile != "aggressive" else max(1,n//2)
    return filtered[:choose_count]

# =====================
# GENERATE PORTFOLIO
# =====================
def generate_portfolio(chosen_tickers):
    if not chosen_tickers: return []
    w = 100 // len(chosen_tickers)
    portfolio = [(t, w) for t in chosen_tickers]
    total = sum(x[1] for x in portfolio)
    if total<100:
        t,wgt = portfolio[0]
        portfolio[0] = (t, wgt + (100-total))
    return portfolio

# =====================
# SUBMIT PORTFOLIO
# =====================
def send_portfolio(weighted_stocks):
    success, ctx = get_context()
    if not success:
        return False,"Could not fetch context"
    try:
        ctx_json = json.loads(ctx)
        msg = ctx_json.get("message","")
        budget_str = msg.split("$")[1].split()[0].replace(",","")
        budget = float(budget_str)
    except:
        return False,"Could not determine budget from context"
    data=[]
    for ticker, weight in weighted_stocks:
        qty = int(budget*(weight/100))
        if qty>0:
            data.append({"ticker":ticker,"quantity":qty})
    return send_post_request("submit",data)

# =====================
# MAIN
# =====================
if __name__=="__main__":
    ok, info = get_my_current_information()
    print("Team info:", info if ok else "Unable to fetch team info")

    ok, ctx = get_context()
    if not ok:
        print("Error getting context:", ctx)
        exit(1)
    print("\nContext:", ctx)

    access_token = get_access_token()
    tickers = fetch_sp500_tickers()
    print(f"Fetched {len(tickers)} canonical tickers")

    context_data = process_context(ctx)
    avoids = context_data.get("preferences",{}).get("avoid",[])
    risk_profile = analyze_risk_profile(context_data)
    print("Risk profile:", risk_profile)

    chosen = choose_tickers(ctx, tickers, access_token, n=10, risk_profile=risk_profile, avoid_list=avoids)
    print("Chosen tickers:", chosen)

    portfolio = generate_portfolio(chosen)
    print("\nGenerated portfolio:")
    for t,w in portfolio:
        print(f"  {t}: {w}%")

    success,result = send_portfolio(portfolio)
    if success:
        print("\n✅ Portfolio submitted successfully!")
        print(result)
    else:
        print("\n❌ Error submitting portfolio:")
        print(result)
