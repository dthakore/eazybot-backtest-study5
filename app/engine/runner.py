"""Run a strategy over stored candles and summarise the result."""
import hashlib
import json
import os
from collections import defaultdict

import pandas as pd

from .data import data_end, list_coins, load_coin, normalize_symbol
from .strategies import REGISTRY
from .strategies.base import resolve_settings

MAX_COINS = int(os.environ.get("MAX_COINS_PER_RUN", "60"))
ENGINE_VERSION = "0.1.0"


class RunError(ValueError):
    """A problem with the request that the agent can explain to the person."""


def _to_ms(day, end=False):
    ts = pd.Timestamp(day, tz="UTC")
    if end:
        ts = ts + pd.Timedelta(days=1) - pd.Timedelta(milliseconds=1)
    return int(ts.value // 1_000_000)


def _iso(ms):
    return pd.to_datetime(ms, unit="ms", utc=True).strftime("%Y-%m-%d %H:%M")


def _group_table(trades, key):
    g = defaultdict(lambda: {"trades": 0, "winners": 0, "net": 0.0})
    for t in trades:
        row = g[key(t)]
        row["trades"] += 1
        row["winners"] += 1 if t["net"] > 0 else 0
        row["net"] += t["net"]
    return [{"group": k, "trades": v["trades"], "winners": v["winners"], "net": round(v["net"], 4)}
            for k, v in sorted(g.items())]


def _peak_capital(trades):
    ev = []
    for t in trades:
        ev.append((t["entry_time"], 1, t["size_usd"]))
        ev.append((t["exit_time"], 0, -t["size_usd"]))
    ev.sort()
    cur = peak = 0.0
    for _, _, v in ev:
        cur += v
        peak = max(peak, cur)
    return peak


def summarise(trades):
    n = len(trades)
    if n == 0:
        return {"trades": 0}
    net = sum(t["net"] for t in trades)
    winners = [t for t in trades if t["net"] > 0]
    size_sum = sum(t["size_usd"] for t in trades)
    worst = min(trades, key=lambda t: t["net"])
    best = max(trades, key=lambda t: t["net"])
    return {
        "trades": n,
        "winners": len(winners),
        "losers": n - len(winners),
        "win_rate_pct": round(len(winners) / n * 100, 1),
        "net_usd": round(net, 4),
        "average_per_trade_pct": round(net / size_sum * 100, 2),
        "gross_usd": round(sum(t["gross"] for t in trades), 4),
        "fees_usd": round(sum(t["fees"] for t in trades), 4),
        "funding_usd": round(sum(t["funding"] for t in trades), 4),
        "stops": sum(1 for t in trades if t["exit_reason"] == "stop"),
        "take_profits": sum(1 for t in trades if t["exit_reason"] == "take_profit"),
        "time_exits": sum(1 for t in trades if t["exit_reason"] == "time"),
        "still_open": sum(1 for t in trades if t["exit_reason"] == "open"),
        "worst_trade": {"coin": worst["coin"], "entry": _iso(worst["entry_time"]), "net_usd": worst["net"],
                        "net_pct": worst["net_pct"], "reason": worst["exit_reason"]},
        "best_trade": {"coin": best["coin"], "entry": _iso(best["entry_time"]), "net_usd": best["net"],
                       "net_pct": best["net_pct"], "reason": best["exit_reason"]},
        "peak_capital_usd": round(_peak_capital(trades), 2),
        "median_hours_open": float(pd.Series([t["hours_open"] for t in trades]).median()),
    }


def run_backtest(data_dir, strategy, coins, start=None, end=None, settings=None):
    if strategy not in REGISTRY:
        raise RunError(f"Unknown strategy {strategy!r}. Available: {', '.join(REGISTRY)}")
    spec = REGISTRY[strategy]
    resolved, notes = resolve_settings(spec["schema"], settings)

    stored = {c["symbol"]: c for c in list_coins(data_dir)}
    if not stored:
        raise RunError("No candle data is stored on this server yet.")
    if coins in (None, [], "ALL", ["ALL"]):
        symbols = sorted(stored)
    else:
        symbols = []
        for c in coins:
            try:
                symbols.append(normalize_symbol(c))
            except ValueError as e:
                raise RunError(str(e))
        symbols = sorted(set(symbols))
    missing = [s for s in symbols if s not in stored]
    if missing:
        raise RunError("No stored data for: " + ", ".join(missing) + ". Stored coins: " + ", ".join(sorted(stored)))
    if len(symbols) > MAX_COINS:
        raise RunError(f"At most {MAX_COINS} coins per run.")

    first = min(stored[s]["start"] for s in symbols)
    last = max(stored[s]["end"] for s in symbols)
    start = start or first
    end = end or last
    try:
        start_ms, end_ms = _to_ms(start), _to_ms(end, end=True)
    except Exception:
        raise RunError("Dates must look like 2025-01-31.")
    if end_ms < start_ms:
        raise RunError("The end date is before the start date.")

    key = json.dumps([ENGINE_VERSION, strategy, symbols, start, end, resolved, last], sort_keys=True)
    run_id = hashlib.sha1(key.encode()).hexdigest()[:10]

    trades = []
    for s in symbols:
        cd = load_coin(data_dir, s)
        trades.extend(spec["run_coin"](cd, resolved, start_ms, end_ms))
    trades.sort(key=lambda t: t["entry_time"])
    for t in trades:
        t["entry"], t["exit"] = _iso(t["entry_time"]), _iso(t["exit_time"])

    by_year = _group_table(trades, lambda t: pd.to_datetime(t["entry_time"], unit="ms", utc=True).year)
    cum, curve = 0.0, []
    for t in sorted(trades, key=lambda t: t["exit_time"]):
        cum += t["net"]
        curve.append([t["exit"], round(cum, 4)])

    return {
        "run_id": run_id,
        "strategy": strategy,
        "strategy_title": spec["title"],
        "coins": symbols,
        "period": {"start": start, "end": end},
        "data_ends": last,
        "settings": resolved,
        "settings_notes": notes,
        "engine_version": ENGINE_VERSION,
        "summary": summarise(trades),
        "by_base": _group_table(trades, lambda t: t["base_group"]),
        "by_year": by_year,
        "by_coin": _group_table(trades, lambda t: t["coin"]),
        "equity_curve": curve,
        "trades": trades,
        "caveats": [
            "Past results on stored candles, not a forecast.",
            "No slippage. Thin coins may not fill at the candle close.",
            "Only the coins listed above were scanned.",
        ],
    }


class ResultStore:
    """Saves each run as <results_dir>/<run_id>.json. Swap this class for S3 later; keep the same two methods."""

    def __init__(self, results_dir):
        self.dir = results_dir
        os.makedirs(results_dir, exist_ok=True)

    def _path(self, run_id):
        if not run_id.isalnum():
            raise ValueError("bad run id")
        return os.path.join(self.dir, run_id + ".json")

    def save(self, result):
        with open(self._path(result["run_id"]), "w") as f:
            json.dump(result, f)

    def load(self, run_id):
        p = self._path(run_id)
        if not os.path.exists(p):
            return None
        with open(p) as f:
            return json.load(f)
