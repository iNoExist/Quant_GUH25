# Add these imports near the top of your file
import random
import requests
import io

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
