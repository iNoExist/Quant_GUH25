import requests
from openai import OpenAI
import yfinance as yf

# ✅ HARD-CODE YOUR KEYS HERE
GPT_API_KEY = ""
PRISM_API_KEY = "b615d1bda5b222770daf88ea51a0832b"

# ✅ API clients
client = OpenAI(api_key=GPT_API_KEY)

# ✅ NO CHANGES
PRISM_URL = "http://127.0.0.1:8000/score"

# ────────────────────────────
# DYNAMIC STOCK POOL
# ────────────────────────────
def load_stock_pool():
    """
    Loads a larger stock pool dynamically.
    For now, S&P 500 tech + energy + finance + auto subset.
    Returns a dict keyed by ticker for O(1) access.
    """
    # Example: manually defined extended pool
    tickers = {
        "AAPL": "tech", "MSFT": "tech", "GOOGL": "tech", "TSLA": "auto",
        "F": "auto", "JPM": "finance", "BAC": "finance", "XOM": "energy",
        "CVX": "energy", "AMZN": "tech", "META": "tech", "GM": "auto"
    }

    # Attach live prices
    stock_dict = {}
    for t, sector in tickers.items():
        try:
            price = yf.Ticker(t).history(period="1d")["Close"].iloc[-1]
        except:
            price = 100  # fallback
        stock_dict[t] = {"sector": sector, "price": price}

    return stock_dict

STOCK_POOL = load_stock_pool()

# ────────────────────────────
# PRISM scoring
# ────────────────────────────
def call_prism_score(context: str, ticker: str = None):
    """
    Sends context (and optionally ticker) to Prism API and returns score.
    """
    payload = {"context": context}
    if ticker:
        payload["ticker"] = ticker
    try:
        r = requests.post(
            PRISM_URL,
            headers={"Authorization": f"Bearer {PRISM_API_KEY}"},
            json=payload,
            timeout=10,
        )
        if r.status_code == 200:
            return r.json().get("score", 0)
        return 0
    except:
        return 0

# ────────────────────────────
# GPT: check if context dislikes tech
# ────────────────────────────
def hates_tech(context: str) -> bool:
    prompt = f"Does this text express negative sentiment toward tech/technology companies? Answer yes or no.\n\nText: {context}"
    r = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": prompt}],
        max_tokens=5,
    )
    return "yes" in r.choices[0].message.content.strip().lower()

# ────────────────────────────
# GPT fallback sector
# ────────────────────────────
def pick_with_sentiment(context: str):
    prompt = f"Given this market narrative, recommend a sector likely to perform well. Return only a single sector (e.g., energy, finance, auto, tech).\n\nContext: {context}"
    r = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": prompt}],
        max_tokens=10,
    )
    return r.choices[0].message.content.strip().lower()

# ────────────────────────────
# Main stock pick
# ────────────────────────────
def pick_best_stock(context: str):
    skip_tech = hates_tech(context)
    best = None
    best_score = -999

    for ticker, info in STOCK_POOL.items():
        if skip_tech and info["sector"] == "tech":
            continue

        score = call_prism_score(context, ticker)

        if score > best_score:
            best_score = score
            best = {**info, "symbol": ticker}

    # fallback if nothing picked
    if best is None and skip_tech:
        sector = pick_with_sentiment(context)
        for ticker, info in STOCK_POOL.items():
            if info["sector"] == sector:
                return {**info, "symbol": ticker}

    return best

# ────────────────────────────
# get_top_growth_stock wrapper
# ────────────────────────────
def get_top_growth_stock(context: str):
    pick = pick_best_stock(context)
    if not pick:
        return None, 9999
    return pick["symbol"], pick["price"]


# ────────────────────────────
# GPT/heuristic override wrapper (compat for prism_client)
# ────────────────────────────
def llm_sentiment_pick(context: str, current_ticker: str):
    """
    Optional override function used by prism_client.
    Given the context and a currently selected ticker, return an alternative
    ticker string to override with, or None to keep the current pick.

    Strategy:
    - If the context explicitly hates tech and the current ticker is tech,
      ask GPT for a sector and pick a ticker from that sector.
    - Otherwise, query Prism scores for alternatives and pick one that
      scores significantly higher than the current ticker (simple threshold).
    """
    try:
        # If context dislikes tech, and current is tech, pick a different sector
        try:
            if hates_tech(context):
                cur_info = STOCK_POOL.get(current_ticker)
                if cur_info and cur_info.get("sector") == "tech":
                    sector = pick_with_sentiment(context)
                    # pick first matching ticker in the suggested sector
                    for t, info in STOCK_POOL.items():
                        if info["sector"] == sector and t != current_ticker:
                            return t
        except Exception:
            # continue to fallback logic
            pass

        # Fallback: find top scoring alternative (not the same as current)
        best = None
        best_score = -999
        for t, info in STOCK_POOL.items():
            if t == current_ticker:
                continue
            sc = call_prism_score(context, t)
            if sc > best_score:
                best_score = sc
                best = t

        if best:
            # compare to current
            cur_score = call_prism_score(context, current_ticker)
            # override only if clearly better (threshold)
            if best_score > cur_score + 10:
                return best

        return None
    except Exception:
        return None

# ────────────────────────────
# Manual test
# ────────────────────────────
if __name__ == "__main__":
    sample = "Market hates tech due to regulation."
    stock = pick_best_stock(sample)
    print(stock)
