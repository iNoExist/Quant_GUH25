#!/usr/bin/env python3
import json
import re
import random
import requests

# ============================================================
# CONFIG
# ============================================================

URL = "www.prism-challenge.com"
PORT = 8082
TEAM_API_CODE = "b615d1bda5b222770daf88ea51a0832b"

BASE = f"http://{URL}:{PORT}"

# ============================================================
# CANONICAL TOP-500 TICKERS
# ============================================================

canonical_tickers = {
    "AAPL","MSFT","GOOGL","AMZN","META","NVDA","BRK-B","JPM","V","JNJ","WMT","UNH",
    "HD","PG","MA","XOM","LLY","COST","MRK","BAC","PFE","ABBV","KO","TMO","PEP",
    "AVGO","ORCL","DIS","DHR","NFLX","CSCO","ABT","MCD","VZ","CRM","ADBE","WFC",
    "ACN","INTC","CMCSA","LIN","NKE","RTX","UPS","TXN","MS","QCOM","NEE","LOW",
    "CAT","PM","UNP","SCHW","LMT","GS","AMD","AMGN","AXP","PLD","C","BK","SPGI",
    "BLK","MDT","ISRG","CVS","AMT","DE","SYK","TJX","GILD","T","ADP","NOW","MO",
    "USB","BDX","EL","MMC","CI","ADI","PNC","MDLZ","ZTS","CB","SO","DUK","HUM",
    "BMY","REGN","MCO","MNST","CDNS","LRCX","APH","NXPI","COP","DHI","PSA","AEP",
    "MPC","TRV","CME","MSI","A","IDXX","WMB","MCK","CCI","FCX","ECL","SRE","XEL",
    "WEC","SPG","OKE","ROST","PPG","KEYS","PRU","DG","DOV","ALL","ROP","BKR","AIG",
    "DTE","CTSH","BBY","AFL","FTNT","ILMN","KMI","VLO","TR","LEN","FANG","WELL","FTV",
    "KHC","EIX","NDAQ","GPN","IT","CNC","EVRG","BF-B"
}

BAD_TICKERS = {"PSKY", "PSNY", "PSNYW"}  # remove these


def canonicalize_symbol(sym):
    """Convert dot → dash; drop invalid."""
    s = sym.upper()
    s = s.replace(".", "-")    # BRK.B → BRK-B
    if s in BAD_TICKERS:
        return None
    return s if s in canonical_tickers else None


# ============================================================
# NETWORK HELPERS
# ============================================================

def send_get_request(path):
    headers = {"X-API-Code": TEAM_API_CODE}
    try:
        r = requests.get(f"{BASE}/{path}", headers=headers)
        if r.status_code == 200:
            return True, r.text
        return False, f"Error {r.status_code}: {r.text}"
    except Exception as e:
        return False, str(e)


def send_post_request(path, payload):
    headers = {"X-API-Code": TEAM_API_CODE, "Content-Type": "application/json"}
    try:
        r = requests.post(f"{BASE}/{path}", headers=headers, json=payload)
        if r.status_code == 200:
            return True, r.text
        return False, f"Error {r.status_code}: {r.text}"
    except Exception as e:
        return False, str(e)


def get_context():
    return send_get_request("request")


def get_my_current_information():
    return send_get_request("info")


# ============================================================
# CONTEXT
# ============================================================

def process_context(context_raw):
    """Extract avoid sectors from message."""
    try:
        context_json = json.loads(context_raw)
    except:
        return {"preferences": {"avoid": []}}

    msg = context_json.get("message", "")
    out = {"preferences": {"avoid": []}}

    m = re.search(r"avoid[s]?\s+(.+)", msg, re.IGNORECASE)
    if m:
        avoids = re.split(r",|\band\b", m.group(1))
        avoids = [x.strip() for x in avoids if x.strip()]
        out["preferences"]["avoid"] = avoids

    return out


# ============================================================
# S&P500 SCRAPE (FALLBACK)
# ============================================================

def fetch_sp500_tickers():
    """Try real scrape; fallback → static canonical list."""
    urls = [
        "https://datahub.io/core/s-and-p-500-companies/r/constituents.csv",
    ]
    try:
        r = requests.get(urls[0], timeout=7)
        if r.status_code == 200:
            lines = r.text.splitlines()
            out = []
            for i, ln in enumerate(lines):
                if i == 0:
                    continue
                parts = ln.split(",")
                if parts:
                    out.append(parts[0].strip().strip('"'))
            return out
    except:
        pass

    return list(canonical_tickers)


# ============================================================
# CHOOSE TICKERS
# ============================================================

def choose_tickers(tickers, avoid_list, n=12):
    avoids = [a.lower() for a in avoid_list]

    def skip(t):
        tl = t.lower()
        return any(a in tl for a in avoids)

    out = []
    for t in tickers:
        c = canonicalize_symbol(t)
        if c and not skip(c):
            out.append(c)

    random.shuffle(out)
    return out[:n]


# ============================================================
# BUILD PORTFOLIO = [{"ticker","quantity"}]
# ============================================================

def generate_portfolio(stocks, budget):
    if not stocks:
        return []

    q = max(int(budget / len(stocks) / 10), 1)
    final = []

    for t in stocks:
        final.append({"ticker": t, "quantity": q})

    return final


# ============================================================
# SUBMIT
# ============================================================

def submit_portfolio(portfolio):
    return send_post_request("portfolio/submit", portfolio)


# ============================================================
# MAIN
# ============================================================

def main():
    print(">> Getting team info...")
    ok, info = get_my_current_information()
    if not ok:
        print("ERROR:", info)
        return
    print("Team info:", info)

    ok, ctx_raw = get_context()
    if not ok:
        print("ERROR:", ctx_raw)
        return
    print("Context:", ctx_raw)

    context = process_context(ctx_raw)
    avoids = context["preferences"]["avoid"]

    # ---- GET BUDGET ----
    budget = None
    try:
        ctx_json = json.loads(ctx_raw)
        msg = ctx_json.get("message", "")
        budget_str = msg.split("$")[1].split()[0]
        budget = float(budget_str.replace(",", ""))
    except:
        print("❌ Could not detect budget.")
        return

    # ---- FETCH TICKERS ----
    raw = fetch_sp500_tickers()

    # ---- FILTER + CANONICAL ----
    chosen = choose_tickers(raw, avoids, n=12)
    print("Chosen:", chosen)

    # ---- BUILD PORTFOLIO ----
    portfolio = generate_portfolio(chosen, budget)
    print("\nPortfolio:")
    print(json.dumps(portfolio, indent=2))

    # ---- SUBMIT ----
    ok, res = submit_portfolio(portfolio)
    if ok:
        print("\n✅ Submitted portfolio OK")
        print(res)
    else:
        print("\n❌ Error submitting portfolio:")
        print(res)


if __name__ == "__main__":
    main()
