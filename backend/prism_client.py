#!/usr/bin/env python3
"""
prism_client.py
Fetch Prism context, build portfolio via Efficient Frontier or fallback growth picker,
and submit within budget.
"""

import json
import requests
import traceback

from stock_selector import get_top_growth_stock, llm_sentiment_pick
from efficientFrontier import build_efficient_portfolio


# ===================== FIXED PRISM CONFIG =====================
URL = "www.prism-challenge.com"
PORT = 8082
TEAM_API_CODE = "b615d1bda5b222770daf88ea51a0832b"
BASE = f"http://{URL}:{PORT}"

DEFAULT_BUDGET = 1000   # global max budget per submission


# ===================== NETWORK HELPERS =====================
def send_get_request(path):
    headers = {"X-API-Code": "b615d1bda5b222770daf88ea51a0832b"}
    try:
        r = requests.get(f"{BASE}/{path}", headers=headers, timeout=10)
    except Exception as e:
        return False, f"Request error: {e}"

    if r.status_code != 200:
        return False, f"Error - server returned {r.status_code}: {r.text}"
    return True, r.text


def send_post_request(path, data=None):
    headers = {
        "X-API-Code": TEAM_API_CODE,
        "Content-Type": "application/json"
    }
    try:
        r = requests.post(f"{BASE}/{path}", json=data, headers=headers, timeout=10)
    except Exception as e:
        return False, f"Post request error: {e}"

    if r.status_code != 200:
        return False, f"Error - server returned {r.status_code}: {r.text}"
    return True, r.text


def get_context():
    return send_get_request("request")


def get_my_current_information():
    return send_get_request("info")


# ===================== MAIN =====================
if __name__ == "__main__":

    try:
        ok, info = get_my_current_information()
        print("\nTeam info:", info if ok else "Unable to fetch team info")

        # ----------------------------
        # Prism context request
        # ----------------------------
        ok, ctx = get_context()
        if not ok:
            print("⚠️ Warning: Could not fetch context, cannot submit portfolio")
            ctx_json = {}
            submit_allowed = False
        else:
            submit_allowed = True
            try:
                ctx_json = json.loads(ctx)
            except:
                ctx_json = {}

        # ---------- Efficient Frontier Attempt ----------
        print("\n⚙️  Trying Efficient Frontier…")
        ef_port = build_efficient_portfolio(ctx_json, DEFAULT_BUDGET)

        portfolio = []
        if ef_port is not None and len(ef_port) > 0:
            print("✅ Efficient frontier build success")
            portfolio = ef_port       # list of {ticker, qty}
        else:
            print("⚠️ EF unavailable, falling back to growth stock")

            top_stock, price = get_top_growth_stock(json.dumps(ctx_json))
            qty = int(DEFAULT_BUDGET // price)

            if qty <= 0:
                print(f"⚠️ Cannot buy {top_stock}, $ {price} exceeds ${DEFAULT_BUDGET}")
                portfolio = []
            else:
                portfolio = [{"ticker": top_stock, "quantity": qty}]

        # ---------- If context hates tech, use GPT ---
        if portfolio:
            # Extract first ticker only for sentiment re-eval
            print("\n🔎 Sentiment re-eval via GPT (optional)…")

            # returns ticker OR None
            override = llm_sentiment_pick(json.dumps(ctx_json), portfolio[0]["ticker"])
            if override:
                print(f"🔁 GPT override → new pick = {override}")
                # recalc qty
                # quick price grab via fallback
                t2, price2 = get_top_growth_stock(json.dumps(ctx_json))
                q2 = int(DEFAULT_BUDGET // price2)
                if q2 > 0:
                    portfolio = [{"ticker": override, "quantity": q2}]

        print("\n📦 Final portfolio to submit:")
        print(portfolio)

        # ===================== SUBMIT =====================
        if portfolio:
            success, result = send_post_request("submit", portfolio)
            if success:
                print("✅ Portfolio submitted successfully")
            else:
                print("⚠️ Portfolio submission failed:", result)
        else:
            print("⚠️ Empty portfolio — not submitting")

    except Exception as e:
        print("🔥 Fatal error:", e)
        traceback.print_exc()
