"""Indicators. SuperTrend matches TradingView's Pine ta.supertrend."""
import numpy as np


def supertrend(high, low, close, length=10, factor=3.0):
    """Return direction per candle: -1 = up trend (green), 1 = down trend (red), 0 = not ready yet."""
    n = len(close)
    direction = np.zeros(n, dtype=np.int8)
    if n <= length:
        return direction
    h = np.asarray(high, dtype=float).tolist()
    l = np.asarray(low, dtype=float).tolist()
    c = np.asarray(close, dtype=float).tolist()

    # true range, then Wilder's RMA for ATR (first value = simple average of the first `length` ranges)
    tr = [h[0] - l[0]] * n
    for i in range(1, n):
        a, b, d = h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1])
        tr[i] = a if a >= b and a >= d else (b if b >= d else d)
    k = length - 1
    atr = sum(tr[:length]) / length

    prev_l = prev_u = prev_st = 0.0
    for i in range(k, n):
        if i > k:
            atr = (atr * (length - 1) + tr[i]) / length
        src = (h[i] + l[i]) / 2.0
        lo = src - factor * atr
        up = src + factor * atr
        pc = c[i - 1] if i > 0 else c[i]
        if not (lo > prev_l or pc < prev_l):
            lo = prev_l
        if not (up < prev_u or pc > prev_u):
            up = prev_u
        if i == k:
            d = 1
        elif prev_st == prev_u:
            d = -1 if c[i] > up else 1
        else:
            d = 1 if c[i] < lo else -1
        st = lo if d == -1 else up
        direction[i] = d
        prev_l, prev_u, prev_st = lo, up, st
    return direction
