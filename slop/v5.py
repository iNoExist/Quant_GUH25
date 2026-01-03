#!/usr/bin/env python3
"""
Fixed starterscript: fetch S&P-500 tickers (auto-scrape), choose tickers by risk/avoid,
generate portfolio weights (summing to 100) and submit to API as {"ticker","quantity"}.

Usage: python starterscript.py
"""

import json
import re
import random
from datetime import datetime
from time import sleep

import requests

URL = "www.prism-challenge.com"
PORT = 8082
 
# Please do NOT share this information anywhere, unless you want your team to be cooked.
TEAM_API_CODE = "b615d1bda5b222770daf88ea51a0832b"
# TEAM_API_CODE = "b615d1bda5b222770daf88ea51a0832b"
 

# --------------------------
# Networking helpers
# --------------------------
def send_get_request(path):
    headers = {"X-API-Code": TEAM_API_CODE}
    try:
        response = requests.get(f"http://{URL}:{PORT}/{path}", headers=headers, timeout=10)
    except Exception as e:
        return False, f"Request error: {e}"
    if response.status_code != 200:
        return False, f"Error - server returned {response.status_code}: {response.text}"
    return True, response.text


def send_post_request(path, data=None):
    headers = {"X-API-Code": TEAM_API_CODE, "Content-Type": "application/json"}
    body = json.dumps(data)
    try:
        response = requests.post(f"http://{URL}:{PORT}/{path}", data=body, headers=headers, timeout=10)
    except Exception as e:
        return False, f"Post request error: {e}"
    if response.status_code != 200:
        return False, f"Error - server returned {response.status_code}: {response.text}"
    return True, response.text


def get_context():
    return send_get_request("/request")


def get_my_current_information():
    return send_get_request("/info")


# --------------------------
# S&P 500 ticker fetcher (auto-scrape)
# --------------------------
def fetch_sp500_tickers():
    """
    Try multiple public sources to get S&P 500 tickers.
    Returns a list of tickers (strings). Never returns empty - falls back to built-in sample.
    """
    urls = [
        "https://datahub.io/core/s-and-p-500-companies/r/constituents.csv",
        "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"
    ]

    # Try DataHub CSV first
    try:
        r = requests.get(urls[0], timeout=10)
        if r.status_code == 200 and "," in r.text:
            lines = [ln.strip() for ln in r.text.splitlines() if ln.strip()]
            tickers = []
            for i, line in enumerate(lines):
                # skip header line
                if i == 0 and ("Symbol" in line or "Ticker" in line):
                    continue
                # CSV parse first field
                parts = [p.strip().strip('"') for p in line.split(",")]
                if parts:
                    tickers.append(parts[0])
            if tickers:
                return tickers
    except Exception:
        pass

    # Try Wikipedia page (basic regex)
    try:
        r = requests.get(urls[1], timeout=10)
        if r.status_code == 200:
            html = r.text
            # find uppercase tokens inside <td> ... </td>
            cand = re.findall(r"<td[^>]*>([A-Z0-9\.\-]{1,6})</td>", html)
            seen = set()
            tickers = []
            for c in cand:
                if re.match(r"^[A-Z0-9\.\-]{1,6}$", c) and c not in seen:
                    seen.add(c)
                    tickers.append(c)
            if len(tickers) >= 400:
                return tickers
    except Exception:
        pass

    # Fallback static (small) list so function never returns empty
    fallback = [
        "AAPL", "MSFT", "AMZN", "NVDA", "META", "GOOGL", "TSLA", "BRK.B", "JNJ", "V",
        "JPM", "PG", "UNH", "MA", "HD", "BAC", "DIS", "XOM", "KO", "ADBE"
    ]
    return fallback


# --------------------------
# Ticker selection algorithm
# --------------------------
def choose_tickers(context_data, all_tickers, n=10, risk_profile=("moderate", 50), avoid_list=None, seed=42):
    """
    Select up to `n` tickers from all_tickers.
    - Removes tickers matching any substring in avoid_list (case-insensitive)
    - Uses risk_profile to determine concentration/diversification
    - Deterministic via seed
    Returns list of tickers.
    """
    random.seed(seed)
    avoid_list = avoid_list or []
    avoids = [a.lower().strip() for a in avoid_list if a]

    def is_avoided(t):
        tl = t.lower()
        for a in avoids:
            if a in tl:
                return True
        return False

    filtered = [t for t in all_tickers if not is_avoided(t)]
    if not filtered:
        return []

    profile = risk_profile[0] if isinstance(risk_profile, (tuple, list)) else str(risk_profile)
    profile = profile.lower().strip()

    # choose_count rules
    if profile == "conservative":
        choose_count = min(len(filtered), n)  # prefer more diversification up to n
    elif profile == "aggressive":
        choose_count = max(1, min(len(filtered), max(1, n // 2)))
    else:  # moderate
        choose_count = min(len(filtered), n)

    # shuffle filtered list deterministically
    shuffled = filtered.copy()
    random.shuffle(shuffled)

    if profile == "aggressive":
        selection = shuffled[:choose_count]
    else:
        L = len(shuffled)
        if choose_count >= L:
            selection = shuffled[:choose_count]
        else:
            step = L / choose_count
            indices = [int(i * step) for i in range(choose_count)]
            # ensure indices are valid
            indices = [min(max(0, idx), L - 1) for idx in indices]
            selection = [shuffled[i] for i in indices]

    return selection


# --------------------------
# Context parsing & portfolio functions (robust)
# --------------------------
def parse_dates_from_text(text):
    iso_dates = re.findall(r"(\d{4}[-/]\d{1,2}[-/]\d{1,2})", text)
    if len(iso_dates) >= 2:
        def try_parse_iso(s):
            for fmt in ("%Y-%m-%d", "%Y/%m/%d"):
                try:
                    return datetime.strptime(s.replace("/", "-"), fmt)
                except Exception:
                    continue
            m = re.match(r"^(\d{4})[-/]?0?(\d{1,2})0?(\d{1,2})$", s)
            if m:
                y, mo, d = m.groups()
                try:
                    return datetime(int(y), int(mo), int(d))
                except Exception:
                    return None
            return None

        parsed = [try_parse_iso(s) for s in iso_dates]
        parsed = [p for p in parsed if p is not None]
        if len(parsed) >= 2:
            return parsed[0], parsed[1]

    month_pattern = re.findall(r"([A-Z][a-z]+ \d{1,2}, \d{4})", text)
    if len(month_pattern) >= 2:
        try:
            start = datetime.strptime(month_pattern[0], "%B %d, %Y")
            end = datetime.strptime(month_pattern[1], "%B %d, %Y")
            return start, end
        except Exception:
            pass

    contiguous = re.findall(r"(\d{8})", text)
    if len(contiguous) >= 2:
        try:
            s = datetime.strptime(contiguous[0], "%Y%m%d")
            e = datetime.strptime(contiguous[1], "%Y%m%d")
            return s, e
        except Exception:
            pass

    return None, None


def process_context(context_str):
    try:
        context_json = json.loads(context_str)
    except Exception:
        context_json = context_str if isinstance(context_str, str) else str(context_str)

    message = context_json.get("message", "") if isinstance(context_json, dict) else str(context_json)

    processed_data = {
        "available_stocks": [],
        "age": None,
        "budget": None,
        "salary": None,
        "investment_timeline": None,
        "preferences": {"avoid": []},
        "income": None,
        "expenses": None,
        "investment_experience": None,
        "market_volatility": None,
        "_raw_message": message,
    }

    age_match = re.search(r"(\d{1,3})\s+years old", message)
    if age_match:
        try:
            processed_data["age"] = int(age_match.group(1))
        except Exception:
            processed_data["age"] = None

    budget_match = re.search(r"\$\s*([\d,]+(?:\.\d+)?)", message)
    if budget_match:
        try:
            processed_data["budget"] = float(budget_match.group(1).replace(",", ""))
        except Exception:
            processed_data["budget"] = None

    salary_match = re.search(r"[Ss]alary (?:is |of )?\$?\s*([\d,]+(?:\.\d+)?)", message)
    if salary_match:
        try:
            processed_data["salary"] = float(salary_match.group(1).replace(",", ""))
        except Exception:
            processed_data["salary"] = None

    start_dt, end_dt = parse_dates_from_text(message)
    if start_dt and end_dt:
        days = (end_dt - start_dt).days
        if days > 0:
            processed_data["investment_timeline"] = days / 30.0
        else:
            processed_data["investment_timeline"] = None
    else:
        processed_data["investment_timeline"] = None

    avoid_match = re.search(r"avoids?\s+(.+?)(?:\.|$)", message, flags=re.IGNORECASE)
    if avoid_match:
        avoid_text = avoid_match.group(1)
        items = re.split(r",|\band\b", avoid_text)
        items = [it.strip() for it in items if it.strip()]
        processed_data["preferences"]["avoid"] = items

    return processed_data


def analyze_risk_profile(context_data):
    risk_score = 0

    age = context_data.get("age")
    if isinstance(age, (int, float)):
        if age < 30:
            risk_score += 30
        elif age < 50:
            risk_score += 20
        else:
            risk_score += 10
    else:
        risk_score += 10

    timeline = context_data.get("investment_timeline")
    if isinstance(timeline, (int, float)):
        if timeline > 10:
            risk_score += 20
        elif timeline > 5:
            risk_score += 15
        else:
            risk_score += 5
    else:
        risk_score += 5

    income = context_data.get("income")
    expenses = context_data.get("expenses")
    if isinstance(income, (int, float)) and isinstance(expenses, (int, float)) and income > 0:
        savings_ratio = (income - expenses) / income
        if savings_ratio > 0.3:
            risk_score += 15
        elif savings_ratio > 0.15:
            risk_score += 10
        else:
            risk_score += 5
    else:
        risk_score += 5

    experience = context_data.get("investment_experience")
    if isinstance(experience, str):
        experience = experience.lower()
        if experience == "experienced":
            risk_score += 15
        elif experience == "intermediate":
            risk_score += 10
        else:
            risk_score += 5
    else:
        risk_score += 5

    vol = context_data.get("market_volatility")
    if isinstance(vol, str):
        vol = vol.lower()
        if vol == "low":
            risk_score += 10
        elif vol == "medium":
            risk_score += 5

    risk_score = max(0, min(100, int(risk_score)))
    if risk_score < 40:
        return "conservative", risk_score
    elif risk_score < 70:
        return "moderate", risk_score
    else:
        return "aggressive", risk_score


def generate_portfolio(context_data, risk_profile):
    """
    Return list of dicts: {"ticker": ..., "weight": int_percent}.
    Ensures weights sum to 100 and length is reasonable.
    """
    risk_level, _ = risk_profile
    stocks = context_data.get("available_stocks", []) or []
    if not stocks:
        return []

    if risk_level == "conservative":
        max_single = 15
        min_stocks = max(len(stocks) // 2, 4)
    elif risk_level == "moderate":
        max_single = 20
        min_stocks = max(len(stocks) // 3, 3)
    else:
        max_single = 25
        min_stocks = max(len(stocks) // 4, 2)

    # decide number of stocks to select
    half = max(1, len(stocks) // 2)
    num_stocks = min(len(stocks), max(min_stocks, half))

    # naive equal scoring (could be improved with metadata)
    selected = stocks[:num_stocks]

    # assign equal weights, cap by max_single
    base = int(100 / len(selected))
    portfolio = []
    for s in selected:
        portfolio.append({"ticker": s, "weight": min(base, max_single)})

    # fix rounding so sum==100
    total = sum(item["weight"] for item in portfolio)
    if total != 100 and portfolio:
        remainder = 100 - total
        portfolio[0]["weight"] += remainder

    return portfolio


def send_portfolio_submission(portfolio):
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {TEAM_API_CODE}",
    }

    payload = {
        "portfolio": portfolio
    }

    try:
        res = requests.post(URL, headers=headers, data=json.dumps(payload))

        if res.status_code != 200:
            print("Error submitting portfolio:", res.text)
            return False, res.text

        return True, res.json()

    except Exception as e:
        print("Error submitting portfolio:", e)
        return False, str(e)

    """
    Convert weighted_stocks [{ "ticker":..., "weight": ... }, ...] into quantities using budget
    and submit the API payload as a list of {"ticker","quantity"} objects.
    """
    # get context to find budget (use the same /request endpoint)
    success, context = get_context()
    if not success:
        return False, "Failed to get context for budget calculation"

    try:
        ctx = json.loads(context)
        message = ctx.get("message", "") if isinstance(ctx, dict) else str(context)
    except Exception:
        message = str(context)

    # try to extract budget using regex
    budget = None
    bmatch = re.search(r"\$\s*([\d,]+(?:\.\d+)?)", message)
    if bmatch:
        try:
            budget = float(bmatch.group(1).replace(",", ""))
        except Exception:
            budget = None

    # fallback to previously parsed budget in context_data if available
    # (if you want, pass context_data in instead of re-calling /request)
    if budget is None:
        return False, "Could not determine budget from context for portfolio submission"

    # build submission data (list of dicts {"ticker","quantity"})
    data = []
    for item in weighted_stocks:
        ticker = item.get("ticker")
        weight = item.get("weight", 0)
        try:
            weight = float(weight)
        except Exception:
            weight = 0.0
        # compute nominal units as int(budget * weight/100)
        qty = int(budget * (weight / 100.0))
        if qty <= 0:
            qty = 1
        data.append({"ticker": ticker, "quantity": qty})

    if not data:
        return False, "No valid data to submit"

    return send_post_request("/submit", data)


# --------------------------
# Main
# --------------------------
if __name__ == "__main__":
    # Team info
    success, information = get_my_current_information()
    if not success:
        print("Warning - couldn't fetch team info:", information)
    else:
        print("Team information:", information)

    # Get context
    success, context = get_context()
    if not success:
        print("Error getting context:", context)
        raise SystemExit(1)
    print("Context provided:", context)

    # Process context
    context_data = process_context(context)
    if context_data is None:
        print("Failed to process context")
        raise SystemExit(1)

    # Fetch full S&P-500 tickers (auto-scrape)
    all_tickers = fetch_sp500_tickers()
    print(f"Fetched {len(all_tickers)} tickers (source: auto-scrape)")

    # Choose tickers according to risk and avoids
    avoids = context_data.get("preferences", {}).get("avoid", [])
    # analyze risk
    risk_profile = analyze_risk_profile(context_data)
    print("Determined risk profile:", risk_profile)

    # choose tickers (default 10)
    chosen = choose_tickers(context_data, all_tickers, n=10, risk_profile=risk_profile, avoid_list=avoids, seed=42)
    print("Chosen tickers:", chosen)

    # set available stocks and generate portfolio
    context_data["available_stocks"] = chosen
    portfolio = generate_portfolio(context_data, risk_profile)
    if portfolio:
        print("Generated portfolio (ticker: weight%):")
        for item in portfolio:
            print(f"  {item['ticker']}: {item['weight']}%")
        # submit
        success, result = send_portfolio_submission(portfolio)
        if not success:
            print("Error submitting portfolio:", result)
        else:
            print("Portfolio submitted successfully:", result)
    else:
        print("Failed to generate portfolio (no selected stocks)")

    # end
