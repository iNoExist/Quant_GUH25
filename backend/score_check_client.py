#!/usr/bin/env python3
"""
score_check_client.py
Fetch and display your current Prism team score using hard-coded API key.
"""

import json
import requests

# ======================================================
#                CONFIG VARIABLES (HARDCODED)
# ======================================================
TEAM_API_CODE = "b615d1bda5b222770daf88ea51a0832b"  # 🔹 Hard-coded Prism API key
URL = "www.prism-challenge.com"
PORT = "8082"

BASE = f"http://{URL}:{PORT}"

# ======================================================
#                NETWORK HELPERS
# ======================================================
def send_get_request(path: str):
    """
    Send GET request to Prism endpoint.
    """
    headers = {"X-API-Code": TEAM_API_CODE}

    try:
        response = requests.get(f"{BASE}/{path}", headers=headers, timeout=10)
    except Exception as e:
        return False, f"Request error: {e}"

    if response.status_code != 200:
        return False, f"Error - server returned {response.status_code}: {response.text}"

    return True, response.text

# ======================================================
#                      MAIN
# ======================================================
if __name__ == "__main__":

    ok, info = send_get_request("info")

    if not ok:
        print("❌ Error fetching team info:", info)
        exit(1)

    try:
        data = json.loads(info)

        team_name = data.get("teamname", "Unknown")
        points = data.get("points", 0)
        profit = data.get("profit", 0)
        last_submission = data.get("last_submission_time", "N/A")

        print(f"✅ Team:            {team_name}")
        print(f"✅ Points:          {points}")
        print(f"✅ Profit:          {profit}")
        print(f"✅ Last Submission: {last_submission}")

    except Exception as e:
        print("❌ Error parsing response:", e)
        exit(1)
