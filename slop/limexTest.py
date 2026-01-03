import json
import requests

# Load credentials
with open("credentials.json", "r") as f:
    creds = json.load(f)

BASE_URL = creds["base_url"]  # make sure your JSON has this field
API_KEY = creds["client_secret"]    # or whatever the token field is named

HEADERS = {
    "Authorization": f"Bearer {API_KEY}",
    "Content-Type": "application/json"
}

def get_fundamentals(ticker):
    """Fetch fundamental financial data for a given ticker"""
    url = f"{BASE_URL}/fundamental/{ticker}"
    response = requests.get(url, headers=HEADERS)
    if response.status_code == 200:
        return response.json()
    else:
        raise Exception(f"Error {response.status_code}: {response.text}")

def get_candles(ticker, start_date=None, end_date=None, interval="1d"):
    """Fetch OHLCV candles for a ticker"""
    params = {"interval": interval}
    if start_date:
        params["start"] = start_date
    if end_date:
        params["end"] = end_date

    url = f"{BASE_URL}/candles/{ticker}"
    response = requests.get(url, headers=HEADERS, params=params)
    if response.status_code == 200:
        return response.json()
    else:
        raise Exception(f"Error {response.status_code}: {response.text}")

def get_instruments():
    """Fetch list of all instruments available"""
    url = f"{BASE_URL}/instruments"
    response = requests.get(url, headers=HEADERS)
    if response.status_code == 200:
        return response.json()
    else:
        raise Exception(f"Error {response.status_code}: {response.text}")

# Example usage:
if __name__ == "__main__":
    instruments = get_instruments()
    print("Available tickers:", instruments[:10])

    ticker = instruments[0]["symbol"]  # example
    fundamentals = get_fundamentals(ticker)
    print(f"{ticker} fundamentals:", fundamentals)

    candles = get_candles(ticker, start_date="2025-01-01", end_date="2025-11-01")
    print(f"{ticker} OHLCV candles:", candles[:5])
