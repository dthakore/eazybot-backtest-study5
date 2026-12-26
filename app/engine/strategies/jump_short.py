"""Study 5: sudden jump short ("fade the spike").

A coin jumps 25%+ in one 5-minute candle (or 40%+ over three candles) after a quiet 24 hours.
Short it at the first 5-minute SuperTrend(10, 3) flip to red after the jump. Exit rule: once price has
fallen `take_profit_level_pct` below the entry, follow the lowest price and close at the market when a
candle closes `bounce_pct` of the entry price above that low. Stop `stop_pct` above the entry (until the
level is reached), or close after `max_hold_days`.

Assumptions made where the written rules leave room (documented so they can be checked):
- the 24h base is the 288 closes up to and including the close before the jump;
- if one candle trips both the stop and the profit level, the stop is assumed to come first;
- a bounce inside the candle that sets the low counts only if that candle closes that far up;
- trades are independent: a new jump can open a trade while an older one is still open.
"""
import numpy as np

from .base import Setting

NAME = "jump_short"
TITLE = "Sudden jump short"
SUMMARY = ("Short a coin right after a sudden 25%+ one-candle jump from a quiet base, on the first red 5-minute "
           "SuperTrend. Take profit follows the fall and exits on a small bounce.")

DAY_MS = 86_400_000
CANDLE_MS = 300_000
BASE_CANDLES = 288

SCHEMA = [
    Setting("jump_pct", 25, 10, 200, "%", "Size of the jump in ONE 5-minute candle (close to close) that starts a case."),
    Setting("three_candle_pct", 40, 15, 400, "%", "Or this rise over three 5-minute candles (15 minutes)."),
    Setting("max_base_range_pct", 25, 3, 100, "%",
            "How quiet the 24 hours before the jump must be (highest close vs lowest close). 10 = only 'flat' coins; "
            "25 = flat plus 'slightly flat'."),
    Setting("min_measured_jump_pct", 0, 0, 300, "%", "Optional: only trade jumps at least this big (for example 50)."),
    Setting("min_listing_days", 7, 0, 365, "days", "Skip coins that have less than this much history."),
    Setting("cooldown_days", 3, 0, 30, "days", "At most one case per coin in this many days."),
    Setting("entry_window_hours", 48, 1, 168, "hours", "How long after the jump the bot waits for the red SuperTrend."),
    Setting("take_profit_level_pct", 10, 2, 60, "%", "Price must first fall this far below the entry (10 or 15 were studied)."),
    Setting("bounce_pct", 2, 0.5, 10, "% of entry", "After that, close when price is back up this much from the lowest low."),
    Setting("stop_pct", 20, 5, 100, "%", "Stop this far above the entry, until the profit level is reached."),
    Setting("max_hold_days", 7, 1, 30, "days", "Close at the market after this many days."),
    Setting("order_size_usd", 7, 1, 10000, "USD", "Size of the single short. Results scale with it."),
    Setting("taker_fee_pct", 0.05, 0, 0.5, "%", "Fee charged on the entry and on the exit."),
    Setting("include_funding", 1, 0, 1, "0 or 1", "1 = include Binance funding payments (short receives when the rate is positive)."),
]



def find_jumps(cd, s):
    """All qualifying cases in a coin: dicts with candle index, measured jump, base range."""
    t, c = cd.t, cd.c
    n = len(c)
    if n < BASE_CANDLES + 5:
        return []
    jump1, jump3 = s["jump_pct"] / 100.0, s["three_candle_pct"] / 100.0
    ok1 = np.zeros(n, bool)
    ok3 = np.zeros(n, bool)
    r1 = np.zeros(n)
    r3 = np.zeros(n)
    cont1 = (t[1:] - t[:-1]) == CANDLE_MS
    r1[1:] = np.where(cont1, c[1:] / c[:-1] - 1.0, 0.0)
    cont3 = (t[3:] - t[:-3]) == 3 * CANDLE_MS
    r3[3:] = np.where(cont3, c[3:] / c[:-3] - 1.0, 0.0)
    ok1 = r1 >= jump1
    ok3 = r3 >= jump3
    cand = np.nonzero(ok1 | ok3)[0]

    out = []
    last_ms = None
    first_ms = int(t[0])
    for i in cand:
        i = int(i)
        ti = int(t[i])
        if ti - first_ms < s["min_listing_days"] * DAY_MS:
            continue
        if last_ms is not None and ti - last_ms < s["cooldown_days"] * DAY_MS:
            continue
        if ok1[i]:
            jp, ref = float(r1[i]), i - 1
        else:
            jp, ref = float(r3[i]), i - 3
        last_ms = ti  # a jump uses up the cooldown even if the base filter rejects it
        a = int(np.searchsorted(t, t[ref] - DAY_MS, side="right"))
        win = c[a:ref + 1]
        if len(win) < 200:
            continue
        rng = float(win.max() / win.min() - 1.0)
        if rng > s["max_base_range_pct"] / 100.0:
            continue
        if jp * 100.0 < s["min_measured_jump_pct"]:
            continue
        out.append({"i": i, "jump": jp, "single": float(r1[i]), "range": rng})
    return out


def _funding(cd, t0, t1, qty, s):
    if not s["include_funding"] or len(cd.funding_t) == 0:
        return 0.0
    a = int(np.searchsorted(cd.funding_t, t0, side="right"))
    b = int(np.searchsorted(cd.funding_t, t1, side="right"))
    total = 0.0
    for k in range(a, b):
        ft = int(cd.funding_t[k])
        j = max(int(np.searchsorted(cd.t, ft, side="right")) - 1, 0)
        total += qty * float(cd.c[j]) * float(cd.funding_rate[k])  # short receives when rate > 0
    return total


def simulate_case(cd, ev, s):
    """Return a trade dict, or None if no red SuperTrend flip arrives within the entry window."""
    t, h, l, c = cd.t, cd.h, cd.l, cd.c
    n = len(c)
    d = cd.direction(10, 3.0)
    i = ev["i"]
    end_entry = t[i] + int(s["entry_window_hours"] * 3_600_000)
    j = i + 1
    entry = None
    while j < n and t[j] <= end_entry:
        if d[j] == 1 and d[j - 1] == -1:
            entry = j
            break
        j += 1
    if entry is None:
        return None

    ep = float(c[entry])
    size = s["order_size_usd"]
    qty = size / ep
    level = ep * (1 - s["take_profit_level_pct"] / 100.0)
    stop = ep * (1 + s["stop_pct"] / 100.0)
    bounce = ep * s["bounce_pct"] / 100.0
    t_limit = t[entry] + int(s["max_hold_days"] * DAY_MS)

    reached = False
    lowest = ep
    highest = ep
    lowest_seen = ep
    exit_idx, exit_price, reason = None, None, "open"
    k = entry + 1
    while k < n:
        highest = max(highest, float(h[k]))
        lowest_seen = min(lowest_seen, float(l[k]))
        if not reached:
            if h[k] >= stop:
                exit_idx, exit_price, reason = k, stop, "stop"
                break
            if l[k] <= level:
                reached = True
                lowest = float(l[k])
                if c[k] >= lowest + bounce:
                    exit_idx, exit_price, reason = k, float(c[k]), "take_profit"
                    break
        else:
            lowest = min(lowest, float(l[k]))
            if c[k] >= lowest + bounce:
                exit_idx, exit_price, reason = k, float(c[k]), "take_profit"
                break
        if t[k] >= t_limit:
            exit_idx, exit_price, reason = k, float(c[k]), "time"
            break
        k += 1
    if exit_idx is None:  # data ended while the trade was open: value it at the last close
        exit_idx, exit_price, reason = n - 1, float(c[n - 1]), "open"

    gross = qty * (ep - exit_price)
    fees = (size + qty * exit_price) * s["taker_fee_pct"] / 100.0
    funding = _funding(cd, int(t[entry]), int(t[exit_idx]), qty, s)
    net = gross - fees + funding
    return {
        "coin": cd.symbol,
        "jump_time": int(t[i]),
        "entry_time": int(t[entry]),
        "exit_time": int(t[exit_idx]),
        "entry_price": ep,
        "exit_price": float(exit_price),
        "exit_reason": reason,
        "jump_pct": round(ev["jump"] * 100, 2),
        "base_range_pct": round(ev["range"] * 100, 2),
        "base_group": "flat" if ev["range"] <= 0.10 else "slightly_flat",
        "hours_to_entry": round((t[entry] - t[i]) / 3_600_000, 2),
        "hours_open": round((t[exit_idx] - t[entry]) / 3_600_000, 2),
        "highest_rise_pct": round((highest / ep - 1) * 100, 2),
        "lowest_fall_pct": round((1 - lowest_seen / ep) * 100, 2),
        "size_usd": size,
        "gross": round(gross, 6),
        "fees": round(fees, 6),
        "funding": round(funding, 6),
        "net": round(net, 6),
        "net_pct": round(net / size * 100, 2),
    }


def run_coin(cd, s, start_ms, end_ms):
    trades = []
    for ev in find_jumps(cd, s):
        ti = int(cd.t[ev["i"]])
        if ti < start_ms or ti > end_ms:
            continue
        tr = simulate_case(cd, ev, s)
        if tr:
            trades.append(tr)
    return trades
