"""Scan Nifty Total Market (750) for: base high -> failed retest -> breakout above both.
Setup:  pip install yfinance pandas
Run:    python nifty750_breakout.py
If the stock list download fails, save ind_niftytotalmarket_list.csv
from niftyindices.com into the same folder.
"""
import io, os, urllib.request
import pandas as pd

# ---- settings (tune these) ----
PRIOR_BARS   = 120   # initial high must be the highest of this many earlier days
MIN_BASE     = 40    # shortest base, in trading days
MAX_BASE     = 250   # longest base
MIN_PULLBACK = 0.08  # fall required after the initial high
MAX_DEPTH    = 0.35  # deepest fall allowed inside the base
NEAR_HIGH    = 0.08  # failed attempt must get within 8% of the initial high
OVERSHOOT    = 0.03  # ...and may poke at most 3% above it
FAIL_DROP    = 0.05  # fall after the failed attempt
FRESH_DAYS   = 5     # breakout must be this recent
WATCH_WITHIN = 0.05  # watchlist: this close below the breakout level
VOL_MULT     = 1.5   # volume flag: multiple of the 50-day average

URL = "https://www.niftyindices.com/IndexConstituent/ind_niftytotalmarket_list.csv"
LIST_FILE = "ind_niftytotalmarket_list.csv"

def find_setup(df):
    """Return the most recent matching setup in daily OHLCV data, or None."""
    h, l, c, v = (df[x].to_numpy(float) for x in ("High", "Low", "Close", "Volume"))
    n, last = len(df), len(df) - 1
    best = None
    for i in range(60, n - MIN_BASE + 1):                 # initial high
        H = h[i]
        if last - i > MAX_BASE + FRESH_DAYS or H < h[max(0, i - PRIOR_BARS):i + 11].max():
            continue
        for k in range(i + 15, n - 5):                    # failed attempt
            if h[k] < h[k - 5:k + 6].max() or not H * (1 - NEAR_HIGH) <= h[k] <= H * (1 + OVERSHOOT):
                continue
            if l[i:k].min() > H * (1 - MIN_PULLBACK):
                continue
            level = max(H, h[k])
            above = [j for j in range(i + 1, n) if c[j] > level]
            b = above[0] if above else None
            end = b if b is not None else n
            if end <= k + 5 or l[k:end].min() > h[k] * (1 - FAIL_DROP):
                continue
            depth = 1 - l[i:end].min() / H
            if depth > MAX_DEPTH or not MIN_BASE <= end - i <= MAX_BASE:
                continue
            if b is None:
                if c[last] < level * (1 - WATCH_WITHIN):
                    continue
                status, day = "WATCH", last
            else:
                if last - b >= FRESH_DAYS or c[last] <= level:
                    continue
                status, day = "BREAKOUT", b
            avg = v[max(0, day - 50):day].mean()
            ratio = v[day] / avg if avg else 0
            cand = dict(status=status, initial_high_date=df.index[i].date(), initial_high=round(H, 2),
                        failed_date=df.index[k].date(), failed_high=round(h[k], 2),
                        level=round(level, 2), signal_date=df.index[day].date(),
                        close=round(c[last], 2), base_days=end - i, depth_pct=round(depth * 100, 1),
                        vol_ratio=round(ratio, 1), vol_ok=bool(ratio >= VOL_MULT))
            if best is None or i < best[0]:                # keep the earliest base high
                best = (i, cand)
    return best[1] if best else None

def load_symbols():
    if not os.path.exists(LIST_FILE):
        req = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0"})
        data = urllib.request.urlopen(req, timeout=30).read()
        pd.read_csv(io.BytesIO(data)).to_csv(LIST_FILE, index=False)
    return pd.read_csv(LIST_FILE)["Symbol"].str.strip().tolist()

def main():
    import yfinance as yf
    syms = load_symbols()
    rows, missing = [], []
    for start in range(0, len(syms), 50):
        batch = [s + ".NS" for s in syms[start:start + 50]]
        data = yf.download(batch, period="2y", interval="1d", group_by="ticker",
                           auto_adjust=True, progress=False, threads=True)
        for t in batch:
            try:
                df = data[t].dropna()
            except KeyError:
                df = pd.DataFrame()
            if df.empty:
                missing.append(t)
                continue
            hit = find_setup(df)
            if hit:
                rows.append(dict(symbol=t[:-3], **hit))
        print(f"scanned {min(start + 50, len(syms))}/{len(syms)}")
    out = pd.DataFrame(rows)
    if len(out):
        out = out.sort_values(["status", "vol_ratio"], ascending=[True, False])
        print(out.to_string(index=False))
    else:
        print("No matches.")
    out.to_csv("shortlist.csv", index=False)
    if missing:
        print(f"No data for {len(missing)} symbols: {', '.join(missing)}")

if __name__ == "__main__":
    main()
