"""Build data/candles and data/funding from monthly klines_5m_YYYY-MM.parquet files.
python scripts/build_data.py --src pump_folder/binance_5m --funding pump_folder/funding_rates*.parquet --out data --coins ASTR CYBER CYS"""
import argparse, glob, os
import pandas as pd

ap = argparse.ArgumentParser()
ap.add_argument("--src", required=True)
ap.add_argument("--funding", nargs="*", default=[])
ap.add_argument("--out", default="data")
ap.add_argument("--coins", nargs="+", required=True)
a = ap.parse_args()
syms = [c.upper() if c.upper().endswith("USDT") else c.upper() + "USDT" for c in a.coins]
parts = {s: [] for s in syms}
for f in sorted(glob.glob(os.path.join(a.src, "klines_5m_*.parquet"))):
    df = pd.read_parquet(f, columns=["symbol", "open_time", "open", "high", "low", "close", "volume"],
                         filters=[("symbol", "in", syms)])
    df["symbol"] = df["symbol"].astype(str)
    for s, g in df.groupby("symbol"):
        parts[s].append(g.drop(columns="symbol"))
os.makedirs(os.path.join(a.out, "candles"), exist_ok=True)
os.makedirs(os.path.join(a.out, "funding"), exist_ok=True)
fund = [pd.read_parquet(p) for pat in a.funding for p in glob.glob(pat)]
fund = pd.concat(fund) if fund else None
for s in syms:
    if not parts[s]:
        print(s, "NOT FOUND"); continue
    c = pd.concat(parts[s]).sort_values("open_time").drop_duplicates("open_time")
    c.to_parquet(os.path.join(a.out, "candles", s + ".parquet"), index=False)
    n_f = 0
    if fund is not None:
        f = fund[fund.symbol.astype(str) == s][["funding_time", "rate"]].sort_values("funding_time").drop_duplicates("funding_time")
        if len(f):
            f.to_parquet(os.path.join(a.out, "funding", s + ".parquet"), index=False); n_f = len(f)
    print(s, len(c), "candles,", n_f, "funding rows")
