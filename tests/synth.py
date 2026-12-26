"""Build synthetic 5-minute candles with a known story, so the engine can be checked by hand."""
import os
import numpy as np
import pandas as pd

T0 = 1_700_000_000_000 - (1_700_000_000_000 % 300_000)
C = 300_000


def make_coin(path_dir, symbol="TESTUSDT", days=20, fall_to=0.85, jump=0.40, stop_case=False, funding_rate=0.0001, slide=60, hold_flat=False):
    """Flat base ~1.00 for `days` days, one +40% candle, a slide down that flips SuperTrend red, then a fall and bounce."""
    n_base = days * 288
    rng = np.random.default_rng(1)
    closes = list(1.0 + rng.normal(0, 0.0005, n_base))
    path = closes[:]
    last = path[-1]
    path.append(last * (1 + jump))                       # the jump candle
    top = path[-1]
    # drift down in 40 steps to 0.97*top (flips the red SuperTrend), then to fall_to*top, then bounce
    for k in range(1, (slide if not stop_case else 30) + 1):
        path.append(top * (1 - 0.0035 * k))
    p = path[-1]
    if stop_case:
        for k in range(1, 40):
            path.append(p * (1 + 0.02 * k))              # squeeze up through the stop
    elif hold_flat:
        for k in range(1, 9 * 288):
            path.append(p)
    else:
        entry_ref = p
        steps = 80
        for k in range(1, steps + 1):
            path.append(entry_ref - (entry_ref - fall_to * top) * k / steps)
        low = path[-1]
        for k in range(1, 20):
            path.append(low * (1 + 0.004 * k))           # bounce
    for _ in range(300):
        path.append(path[-1])
    c = np.array(path)
    o = np.r_[c[0], c[:-1]]
    h = np.maximum(o, c) * 1.0005
    l = np.minimum(o, c) * 0.9995
    t = T0 + np.arange(len(c)) * C
    df = pd.DataFrame({"open_time": t, "open": o, "high": h, "low": l, "close": c, "volume": 1.0})
    os.makedirs(os.path.join(path_dir, "candles"), exist_ok=True)
    os.makedirs(os.path.join(path_dir, "funding"), exist_ok=True)
    df.to_parquet(os.path.join(path_dir, "candles", symbol + ".parquet"))
    ft = np.arange(T0, int(t[-1]), 3600_000)
    pd.DataFrame({"funding_time": ft, "rate": funding_rate}).to_parquet(os.path.join(path_dir, "funding", symbol + ".parquet"))
    return df
