#!/usr/bin/env python3
import json
import re
from datetime import datetime
from time import sleep
import random
import io
import requests

URL = "www.prism-challenge.com"
PORT = 8082

# Please do NOT share this information anywhere.
TEAM_API_CODE = "b615d1bda5b222770daf88ea51a0832b"


def send_get_request(path):
    """Sends an HTTP GET request to the server. Returns (success, message_or_error)."""
    headers = {"X-API-Code": TEAM_API_CODE}
    try:
        response = requests.get(f"http://{URL}:{PORT}/{path}", headers=headers, timeout=10)
    except Exception as e:
        return False, f"Request error: {e}"

    if response.status_code != 200:
        return False, f"Error - server returned {response.status_code}: {response.text}"
    return True, response.text


def send_post_request(path, data=None):
    """Sends an HTTP POST request. `data` should be a python object (dict/list) or None."""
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
    """Request challenge context for a client to design a portfolio for."""
    return send_get_request("/request")


def get_my_current_information():
    """Query your team information."""
    return send_get_request("/info")


def get_available_stocks():
    """Get available stocks list from server (if endpoint exists)."""
    success, msg = send_get_request("/stocks")
    if not success:
        # not fatal — return empty list and let portfolio generation handle it
        return []
    try:
        data = json.loads(msg)
        # accept either {'stocks': [...]} or a plain list
        if isinstance(data, dict) and "stocks" in data:
            return data["stocks"]
        elif isinstance(data, list):
            return data
    except Exception:
        pass
    return []


def parse_dates_from_text(text):
    """
    Try to find 2 dates (start and end) in text in several formats:
    - 'Month DD, YYYY' (e.g. May 21, 2024)
    - 'YYYY-MM-DD' or 'YYYY-M-D' or 'YYYYMMDD' or 'YYYY-MDD' (robust)
    Return tuple (start_dt, end_dt) or (None, None).
    """
    # 1) try to capture patterns like 'start ... YYYY-MM-DD' and 'ended ... YYYY-MM-DD'
    iso_dates = re.findall(r"(\d{4}[-/]\d{1,2}[-/]\d{1,2})", text)
    if len(iso_dates) >= 2:
        def try_parse_iso(s):
            for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y-%m-%d", "%Y-%m%d"):
                try:
                    return datetime.strptime(s.replace("/", "-"), fmt)
                except Exception:
                    continue
            # try manual: 20240521 or 2024-0521 -> try insert dash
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

    # 2) try Month name patterns: 'May 21, 2024'
    month_pattern = re.findall(r"([A-Z][a-z]+ \d{1,2}, \d{4})", text)
    if len(month_pattern) >= 2:
        try:
            start = datetime.strptime(month_pattern[0], "%B %d, %Y")
            end = datetime.strptime(month_pattern[1], "%B %d, %Y")
            return start, end
        except Exception:
            pass

    # 3) fallback: try to find any 8-digit contiguous dates like 20240521
    contiguous = re.findall(r"(\d{8})", text)
    if len(contiguous) >= 2:
        try:
            s = datetime.strptime(contiguous[0], "%Y%m%d")
            e = datetime.strptime(contiguous[1], "%Y%m%d")
            return s, e
        except Exception:
            pass

    # nothing found
    return None, None


def process_context(context_str):
    """
    Process the context received from the server and extract relevant information.
    Returns a dict or None on failure.
    """
    try:
        context_data = json.loads(context_str)
    except Exception as e:
        print(f"Error decoding context JSON: {e}")
        return None

    message = context_data.get("message", "") if isinstance(context_data, dict) else str(context_str)

    processed_data = {
        "available_stocks": [],
        "age": None,
        "budget": None,
        "salary": None,
        "investment_timeline": None,  # months (float)
        "preferences": {"avoid": []},
        # optional fields that analyze_risk_profile may use later
        "income": None,
        "expenses": None,
        "investment_experience": None,
        "market_volatility": None,
        # helper raw message
        "_raw_message": message,
    }

    # Age: look for 'is N years old' or 'N years old'
    age_match = re.search(r"(\d{1,3})\s+years old", message)
    if age_match:
        try:
            processed_data["age"] = int(age_match.group(1))
        except Exception:
            processed_data["age"] = None

    # Budget: look for $ followed by number (commas allowed)
    budget_match = re.search(r"\$\s*([\d,]+(?:\.\d+)?)", message)
    if budget_match:
        try:
            processed_data["budget"] = float(budget_match.group(1).replace(",", ""))
        except Exception:
            processed_data["budget"] = None

    # Salary: 'Salary is $...' or 'salary of $...'
    salary_match = re.search(r"[Ss]alary (?:is |of )?\$?\s*([\d,]+(?:\.\d+)?)", message)
    if salary_match:
        try:
            processed_data["salary"] = float(salary_match.group(1).replace(",", ""))
        except Exception:
            processed_data["salary"] = None

    # Investment start/end dates: robust parser
    start_dt, end_dt = parse_dates_from_text(message)
    if start_dt and end_dt:
        # timeline in months (float)
        days = (end_dt - start_dt).days
        # Avoid negative or zero
        if days > 0:
            processed_data["investment_timeline"] = days / 30.0
        else:
            processed_data["investment_timeline"] = None
    else:
        processed_data["investment_timeline"] = None

    # Preferences: 'avoids A, B and C' or 'avoids A and B'
    avoid_match = re.search(r"avoids?\s+(.+?)(?:\.|$)", message, flags=re.IGNORECASE)
    if avoid_match:
        avoid_text = avoid_match.group(1)
        # split by commas or ' and '
        items = re.split(r",|\band\b", avoid_text)
        items = [it.strip() for it in items if it.strip()]
        processed_data["preferences"]["avoid"] = items

    return processed_data


def analyze_risk_profile(context_data):
    """
    Analyze client's risk profile. Returns (profile_str, score_int).
    """
    risk_score = 0

    # Age
    age = context_data.get("age")
    if isinstance(age, (int, float)):
        if age < 30:
            risk_score += 30
        elif age < 50:
            risk_score += 20
        else:
            risk_score += 10
    else:
        # unknown age -> small neutral contribution
        risk_score += 10

    # Timeline / horizon
    timeline = context_data.get("investment_timeline")
    if isinstance(timeline, (int, float)):
        if timeline > 10:
            risk_score += 20
        elif timeline > 5:
            risk_score += 15
        else:
            risk_score += 5
    else:
        # unknown -> conservative default
        risk_score += 5

    # Income stability (if available)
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
        # unknown -> small neutral
        risk_score += 5

    # Investment experience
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

    # Market volatility signal
    vol = context_data.get("market_volatility")
    if isinstance(vol, str):
        vol = vol.lower()
        if vol == "low":
            risk_score += 10
        elif vol == "medium":
            risk_score += 5
        # high -> no addition

    # Bound the score to 0-100
    risk_score = max(0, min(100, int(risk_score)))

    if risk_score < 40:
        return "conservative", risk_score
    elif risk_score < 70:
        return "moderate", risk_score
    else:
        return "aggressive", risk_score


def generate_portfolio(context_data, risk_profile):
    """
    Generate a portfolio as a list of (ticker, weight_percent).
    Returns an empty list if it cannot produce a portfolio.
    """
    risk_level, _ = risk_profile
    stocks = context_data.get("available_stocks", []) or []

    # if no stocks available, return empty
    if not stocks:
        return []

    # Decide asset allocation constraints by risk level
    if risk_level == "conservative":
        max_single = 15
        min_stocks = max(len(stocks) // 2, 4)
    elif risk_level == "moderate":
        max_single = 20
        min_stocks = max(len(stocks) // 3, 3)
    else:
        max_single = 25
        min_stocks = max(len(stocks) // 4, 2)

    # Basic scoring: if no extra metadata, make equal-weighted selection
    # Score placeholder (all equal)
    scored = [(s, 1) for s in stocks]
    scored.sort(key=lambda x: x[1], reverse=True)

    num_stocks = max(min_stocks, len(stocks) // 2)
    selected = [s for s, _ in scored[:num_stocks]]

    if not selected:
        return []

    # allocate equal weights but cap at max_single
    equal = int(100 / len(selected))
    portfolio = [(s, min(equal, max_single)) for s in selected]

    # fix rounding to sum to 100
    total = sum(w for _, w in portfolio)
    if total != 100 and portfolio:
        remainder = 100 - total
        # add remainder to first stock
        stock, w = portfolio[0]
        portfolio[0] = (stock, w + remainder)

    return portfolio


def send_portfolio(weighted_stocks):
    """
    Convert weighted_stocks [(ticker, percent), ...] into an API submission.
    This function retrieves budget from context and converts % to integer 'quantity'.
    NOTE: without price per share the conversion is approximate — here we convert budget*weight%
    to an integer quantity of "units" (the API apparently expects a 'quantity' integer).
    Adjust this logic if the API expects something else.
    Returns (success, response_message).
    """
    success, context = get_context()
    if not success:
        return False, "Failed to get context for budget calculation"

    try:
        ctx = json.loads(context)
        message = ctx.get("message", "") if isinstance(ctx, dict) else str(context)
    except Exception:
        message = str(context)

    # extract budget robustly
    budget = None
    bmatch = re.search(r"\$\s*([\d,]+(?:\.\d+)?)", message)
    if bmatch:
        try:
            budget = float(bmatch.group(1).replace(",", ""))
        except Exception:
            budget = None

    if budget is None:
        return False, "Could not determine budget from context for portfolio submission"

    # build data: convert percent -> integer quantity (approx)
    data = []
    for ticker, weight in weighted_stocks:
        try:
            weight = float(weight)
        except Exception:
            continue
        # weight is percent (0-100). compute nominal units as int(budget * weight/100)
        # This is an approximation — change if API expects 'shares' and price data is available.
        quantity = int((budget * (weight / 100.0)))
        if quantity <= 0:
            # if a tiny weight results in 0, set to 1 minimally
            quantity = 1
        data.append({"ticker": ticker, "quantity": quantity})

    if not data:
        return False, "No valid data to submit"

    return send_post_request("/submit", data)


if __name__ == "__main__":
    
    
    # Add these imports near the top of your file


# -- fetch S&P 500 tickers (tries multiple sources) --
def fetch_sp500_tickers():
    """
    Return a list of S&P 500 tickers (strings).
    Tries (in order): DataHub CSV, Wikipedia table, fallback to a small built-in list.
    """
    # 1) Try DataHub CSV (datahub.io core s-and-p-500-companies)
    urls = [
        "https://datahub.io/core/s-and-p-500-companies/r/constituents.csv",
        # Wikipedia fallback (raw HTML parse via pandas if available)
        "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"
    ]

    # Try CSV source first
    try:
        r = requests.get(urls[0], timeout=10)
        if r.status_code == 200 and "," in r.text:
            # parse CSV lines: first column is Symbol (header expected)
            csv_text = r.text
            # use simple parse: split lines, take first column skipping header
            lines = [line.strip() for line in csv_text.splitlines() if line.strip()]
            tickers = []
            for i, line in enumerate(lines):
                if i == 0 and ("Symbol" in line or "Ticker" in line):
                    continue
                parts = [p.strip().strip('"') for p in line.split(",")]
                if parts:
                    tickers.append(parts[0])
            if tickers:
                return tickers
    except Exception:
        pass

    # 2) Try scraping Wikipedia table using a simple heuristic (we avoid adding new deps)
    try:
        r = requests.get(urls[1], timeout=10)
        if r.status_code == 200:
            html = r.text
            # find occurrences of table rows containing tickers (simple regex)
            # Wikipedia lists tickers in a table in the first column; we look for <td> with uppercase tickers
            import re
            cand = re.findall(r"<td[^>]*>([A-Z0-9\.\-]{1,6})</td>", html)
            # filter and deduplicate preserving order
            seen = set()
            tickers = []
            for c in cand:
                # exclude obvious non-ticker cells like numeric footers
                if re.match(r"^[A-Z0-9\.\-]{1,6}$", c):
                    if c not in seen:
                        seen.add(c)
                        tickers.append(c)
            if len(tickers) >= 400:  # heuristic: got most of the list
                return tickers
    except Exception:
        pass

    # 3) Fallback: small hardcoded list (so function never returns empty)
    fallback = ["AAPL", "MSFT", "AMZN", "NVDA", "META", "GOOGL", "TSLA", "BRK.B", "JNJ", "V"]
    return fallback
# -- fetch S&P 500 tickers (tries multiple sources) --
def fetch_sp500_tickers():
    """
    Return a list of S&P 500 tickers (strings).
    Tries (in order): DataHub CSV, Wikipedia table, fallback to a small built-in list.
    """
    # 1) Try DataHub CSV (datahub.io core s-and-p-500-companies)
    urls = [
        "https://datahub.io/core/s-and-p-500-companies/r/constituents.csv",
        # Wikipedia fallback (raw HTML parse via pandas if available)
        "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"
    ]

    # Try CSV source first
    try:
        r = requests.get(urls[0], timeout=10)
        if r.status_code == 200 and "," in r.text:
            # parse CSV lines: first column is Symbol (header expected)
            csv_text = r.text
            # use simple parse: split lines, take first column skipping header
            lines = [line.strip() for line in csv_text.splitlines() if line.strip()]
            tickers = []
            for i, line in enumerate(lines):
                if i == 0 and ("Symbol" in line or "Ticker" in line):
                    continue
                parts = [p.strip().strip('"') for p in line.split(",")]
                if parts:
                    tickers.append(parts[0])
            if tickers:
                return tickers
    except Exception:
        pass

    # 2) Try scraping Wikipedia table using a simple heuristic (we avoid adding new deps)
    try:
        r = requests.get(urls[1], timeout=10)
        if r.status_code == 200:
            html = r.text
            # find occurrences of table rows containing tickers (simple regex)
            # Wikipedia lists tickers in a table in the first column; we look for <td> with uppercase tickers
            import re
            cand = re.findall(r"<td[^>]*>([A-Z0-9\.\-]{1,6})</td>", html)
            # filter and deduplicate preserving order
            seen = set()
            tickers = []
            for c in cand:
                # exclude obvious non-ticker cells like numeric footers
                if re.match(r"^[A-Z0-9\.\-]{1,6}$", c):
                    if c not in seen:
                        seen.add(c)
                        tickers.append(c)
            if len(tickers) >= 400:  # heuristic: got most of the list
                return tickers
    except Exception:
        pass

    # 3) Fallback: small hardcoded list (so function never returns empty)
    fallback = ["AAPL", "MSFT", "AMZN", "NVDA", "META", "GOOGL", "TSLA", "BRK.B", "JNJ", "V"]
    return fallback


# -- choose tickers based on your context & risk profile --
def choose_tickers(context_data, all_tickers, n=10, risk_profile=("moderate", 50), avoid_list=None, seed=42):
    """
    Select `n` tickers from all_tickers according to:
      - removes tickers that match avoid_list (case-insensitive substring match)
      - uses risk_profile ("conservative","moderate","aggressive") to decide diversification:
         * conservative -> more tickers, evenly spread (diversify)
         * aggressive   -> fewer tickers, more concentrated
      - deterministic if seed provided
    Returns list of tickers (length <= n)
    """
    random.seed(seed)

    # clean inputs
    avoid_list = avoid_list or []
    avoids = [a.lower() for a in avoid_list if a]

    # filter by avoids (substring match against ticker and optionally company name if present)
    def is_avoided(t):
        tl = t.lower()
        for a in avoids:
            if a in tl:
                return True
        return False

    filtered = [t for t in all_tickers if not is_avoided(t)]
    if not filtered:
        return []

    # choose selection size based on requested n and risk_profile
    profile = risk_profile[0] if isinstance(risk_profile, (tuple, list)) else str(risk_profile)
    profile = profile.lower()

    # mapping: conservative -> pick more (up to n but prefer larger diversification),
    # moderate -> pick n, aggressive -> pick fewer (n//2) and allow repeats of top tickers
    if profile == "conservative":
        choose_count = max(n, min(len(filtered), n))
    elif profile == "aggressive":
        choose_count = max(1, min(len(filtered), max(1, n // 2)))
    else:  # moderate
        choose_count = min(len(filtered), n)

    # deterministic diversification heuristic:
    # if we have no market-cap info, pick evenly-spaced tickers from the list (after shuffle for randomness)
    # - shuffle with seed to get deterministic randomization
    shuffled = filtered.copy()
    random.shuffle(shuffled)

    # If aggressive, bias toward early items in shuffled list (concentrated)
    if profile == "aggressive":
        selection = shuffled[:choose_count]
    else:
        # pick evenly spaced indices across shuffled list to maximize diversification
        L = len(shuffled)
        if choose_count >= L:
            selection = shuffled[:choose_count]
        else:
            step = L / choose_count
            indices = [int(i * step) for i in range(choose_count)]
            selection = [shuffled[i] for i in indices]

    return selection

    
    
    
    # Print team info
    success, information = get_my_current_information()
    if not success:
        print(f"Error: {information}")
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

    # Get available stocks (non-fatal)
    stocks = get_available_stocks()
    context_data["available_stocks"] = stocks

    # Remove avoided stocks (if any)
    avoids = [a.lower() for a in context_data.get("preferences", {}).get("avoid", [])]
    if avoids and stocks:
        filtered = []
        for s in stocks:
            s_low = s.lower()
            if any(a in s_low for a in avoids):
                continue
            filtered.append(s)
        context_data["available_stocks"] = filtered

    # Analyze risk
    risk_profile = analyze_risk_profile(context_data)
    print("Determined risk profile:", risk_profile)

    # Generate portfolio (weights)
    portfolio = generate_portfolio(context_data, risk_profile)
    if portfolio:
        print("Generated portfolio (ticker: weight%):")
        for t, w in portfolio:
            print(f"  {t}: {w}%")

        # Submit
        success, result = send_portfolio(portfolio)
        if not success:
            print("Error submitting portfolio:", result)
        else:
            print("Portfolio submitted successfully:", result)
    else:
        print("Failed to generate portfolio (no stocks available)")

    # Example: if you want to test submit with custom weights, use something like:
    # test_portfolio = [("AAPL", 50), ("MSFT", 50)]
    # success, resp = send_portfolio(test_portfolio)
    # print("Test submit:", success, resp)
    
    
    

