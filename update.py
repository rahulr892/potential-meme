"""Daily job: run the scan and add the results to data.json."""
import json, os, sys
from datetime import datetime, time
from zoneinfo import ZoneInfo
import pandas as pd
import yfinance as yf
from nifty750_breakout import find_setup, load_symbols

OUT, KEEP_DAYS = "data.json", 250

def main():
    now = datetime.now(ZoneInfo("Asia/Kolkata"))
    syms, frames = load_symbols(), {}
    for start in range(0, len(syms), 50):
        batch = [s + ".NS" for s in syms[start:start + 50]]
        data = yf.download(batch, period="2y", interval="1d", group_by="ticker",
                           auto_adjust=True, progress=False, threads=True)
        for t in batch:
            try:
                df = data[t].dropna()
            except KeyError:
                continue
            if now.time() < time(15, 45) and len(df) and df.index[-1].date() == now.date():
                df = df.iloc[:-1]                      # ignore an unfinished day
            if len(df):
                frames[t[:-3]] = df
    if not frames:
        sys.exit("No price data; keeping old results.")
    day = max(df.index[-1].date() for df in frames.values())
    fresh = {s: df for s, df in frames.items() if df.index[-1].date() == day}
    if len(fresh) < 0.8 * len(syms):
        sys.exit(f"Only {len(fresh)}/{len(syms)} stocks have data for {day}; keeping old results.")
    rows = []
    for s, df in fresh.items():
        hit = find_setup(df)
        if hit:
            rows.append({"symbol": s, **{k: (v if isinstance(v, (str, bool, int)) else
                         float(v) if hasattr(v, "dtype") or isinstance(v, float) else str(v))
                         for k, v in hit.items()}})
    history = {}
    if os.path.exists(OUT):
        with open(OUT) as f:
            history = json.load(f)["days"]
    history[str(day)] = {"scanned": len(fresh), "total": len(syms), "stocks": rows}
    history = dict(sorted(history.items(), reverse=True)[:KEEP_DAYS])
    with open(OUT, "w") as f:
        json.dump({"updated": now.isoformat(timespec="minutes"), "days": history}, f, allow_nan=False)
    print(f"{day}: {len(rows)} matches from {len(fresh)} stocks")

if __name__ == "__main__":
    main()
