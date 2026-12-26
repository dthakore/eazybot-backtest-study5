"""Stored candle data. Layout:  DATA_DIR/candles/<SYMBOL>.parquet  and  DATA_DIR/funding/<SYMBOL>.parquet
Candles: open_time (ms, UTC), open, high, low, close, volume ...   Funding: funding_time (ms), rate."""
import os
import re
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

from .indicators import supertrend

FIVE_MIN_MS = 300_000
_SYMBOL_RE = re.compile(r"^[A-Z0-9]{2,20}$")


@dataclass
class CoinData:
    symbol: str
    t: np.ndarray
    o: np.ndarray
    h: np.ndarray
    l: np.ndarray
    c: np.ndarray
    funding_t: np.ndarray
    funding_rate: np.ndarray
    _st: dict = field(default_factory=dict)

    def direction(self, length=10, factor=3.0):
        key = (length, factor)
        if key not in self._st:
            self._st[key] = supertrend(self.h, self.l, self.c, length, factor)
        return self._st[key]


_cache = {}


def normalize_symbol(s):
    s = str(s).strip().upper().replace("/", "").replace("-", "").replace("_", "")
    if not s.endswith("USDT"):
        s += "USDT"
    if not _SYMBOL_RE.match(s):
        raise ValueError(f"Bad coin name: {s!r}")
    return s


def _path(data_dir, kind, symbol):
    return os.path.join(data_dir, kind, symbol + ".parquet")


def load_coin(data_dir, symbol):
    symbol = normalize_symbol(symbol)
    cp = _path(data_dir, "candles", symbol)
    if not os.path.exists(cp):
        return None
    mtime = os.path.getmtime(cp)
    key = (os.path.abspath(cp), mtime)
    if key in _cache:
        return _cache[key]
    df = pd.read_parquet(cp, columns=["open_time", "open", "high", "low", "close"])
    df = df.sort_values("open_time").drop_duplicates("open_time")
    fp = _path(data_dir, "funding", symbol)
    if os.path.exists(fp):
        f = pd.read_parquet(fp, columns=["funding_time", "rate"]).sort_values("funding_time")
        ft, fr = f.funding_time.to_numpy(np.int64), f.rate.to_numpy(float)
    else:
        ft, fr = np.zeros(0, np.int64), np.zeros(0)
    cd = CoinData(symbol, df.open_time.to_numpy(np.int64), df.open.to_numpy(float), df.high.to_numpy(float),
                  df.low.to_numpy(float), df.close.to_numpy(float), ft, fr)
    _cache.clear() if len(_cache) > 40 else None
    _cache[key] = cd
    return cd


def list_coins(data_dir):
    """Cheap summary of what is stored (reads only the open_time column)."""
    out = []
    cdir = os.path.join(data_dir, "candles")
    if not os.path.isdir(cdir):
        return out
    for name in sorted(os.listdir(cdir)):
        if not name.endswith(".parquet"):
            continue
        sym = name[:-8]
        t = pq.read_table(os.path.join(cdir, name), columns=["open_time"]).column(0).to_numpy()
        if len(t) == 0:
            continue
        gaps = int((np.diff(t) > FIVE_MIN_MS).sum())
        out.append({
            "symbol": sym, "candles": int(len(t)),
            "start": pd.to_datetime(int(t.min()), unit="ms", utc=True).strftime("%Y-%m-%d"),
            "end": pd.to_datetime(int(t.max()), unit="ms", utc=True).strftime("%Y-%m-%d"),
            "gaps": gaps,
            "has_funding": os.path.exists(_path(data_dir, "funding", sym)),
        })
    return out


def data_end(data_dir):
    coins = list_coins(data_dir)
    return max((c["end"] for c in coins), default=None)
