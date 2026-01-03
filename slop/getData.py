# fah25
import pathlib
import requests
import json
import time
import pandas as pd
from datetime import datetime, timedelta


config_path = pathlib.Path("credentials.json")

with open(config_path) as f:
    creds = json.load(f)

CLIENT_ID = creds["client_id"]
CLIENT_SECRET = creds["client_secret"]
USERNAME = creds["username"]
PASSWORD = creds["password"]
# ACCOUNT_NUMBER = creds["ACCOUNT_NUMBER"]
AUTH_URL = creds["auth_url"]
# BALANCE_URL = creds["BALANCE_URL"]
ORDER_URL = creds["base_url"]
# PRICE_HIST_URL = creds["PRICE_HIST_URL"]

print("Credentials loaded successfully (values hidden).")


# Get Access Token
def get_access_token():
    headers = {
        'Accept': 'application/json',
        'Content-Type': 'application/x-www-form-urlencoded'
    }

    data = {
        'grant_type': 'password',
        'client_id': CLIENT_ID,
        'client_secret': CLIENT_SECRET,
        'username': USERNAME,
        'password': PASSWORD
    }

    response = requests.post(AUTH_URL, headers=headers, data=data)

    if response.status_code == 200:
        token_data = response.json()
        return token_data['access_token']
    else:
        raise Exception(f"Failed to get token: {response.status_code}, {response.text}")

# Fetch OHLC Data by ticker symbol
def fetch_price_data(symbol, access_token, start=None, end=None, period='day'):
    headers = {
        'Accept': 'application/json',
        'Authorization': f'Bearer {access_token}'
    }

    # Handle start date
    if start is None:
        # Default: 3 days ago
        from_time = int(time.time()) - (3 * 24 * 60 * 60)
    else:
        if isinstance(start, str):
            start_dt = datetime.fromisoformat(start)
        elif isinstance(start, datetime):
            start_dt = start
        else:
            raise TypeError("start must be str, datetime, or None")
        from_time = int(start_dt.timestamp())

    # Handle end date
    if end is None:
        to_time = int(time.time())
    else:
        if isinstance(end, str):
            end_dt = datetime.fromisoformat(end)
        elif isinstance(end, datetime):
            end_dt = end
        else:
            raise TypeError("end must be str, datetime, or None")
        to_time = int(end_dt.timestamp())

    # Ensure valid time range
    if from_time >= to_time:
        raise ValueError("start date must be earlier than end date")

    # Request parameters
    params = {
        'symbol': symbol,
        'period': period,
        'from': from_time,
        'to': to_time
    }

    # API call
    response = requests.get(PRICE_HIST_URL, headers=headers, params=params)

    if response.status_code != 200:
        raise Exception(f"Failed to fetch price data: {response.status_code}, {response.text}")

    candles = response.json()
    df = pd.DataFrame(candles)

    # Clean up DataFrame
    df.drop(columns=['period'], inplace=True, errors='ignore')
    df['timestamp'] = pd.to_datetime(df['timestamp'], unit='s')
    df.set_index('timestamp', inplace=True)

    return df


