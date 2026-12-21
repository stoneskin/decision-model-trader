"""Per-bar features, past-only (no lookahead).

- efficiency_ratio: |close - day_open| / (day_high - day_low) since open
- realized_vol: stdev of trailing 5m close returns (same day)
- vol_percentile: realized_vol rank vs all prior bars' realized_vol
- vwap_dev: close / day VWAP - 1
- ema_fast/ema_slow: EMA9/21 on 15m closes, known at 15m bar end,
  carried onto the 5m grid (same alignment as the 2026-12-20 probe)
- segment: open / midday / close session segment
"""
import math
import statistics
from dataclasses import dataclass
from datetime import time


@dataclass
class Features:
    eff_ratio: float
    realized_vol: float
    vol_percentile: float
    vwap_dev: float
    ema_fast: float
    ema_slow: float
    segment: str


def segment_of(dt):
    t = dt.time()
    if t < time(10, 30):
        return "open"
    if t < time(14, 30):
        return "midday"
    return "close"


def _ema15(bars):
    """EMA9/21 over 15m closes; returns per-5m-bar (fast, slow) known
    at that bar's close (15m bar ending at or before it)."""
    closes15 = []          # (day, bucket_end_time, close)
    for b in bars:
        bucket = (b.dt.hour * 60 + b.dt.minute) // 15
        if closes15 and closes15[-1][0] == b.day and closes15[-1][1] == bucket:
            closes15[-1] = (b.day, bucket, b.close)
        else:
            closes15.append((b.day, bucket, b.close))
    fast = slow = None
    ema_by_bucket = {}
    for day, bucket, close in closes15:
        fast = close if fast is None else close * 0.2 + fast * 0.8
        slow = close if slow is None else close * (2 / 22) + slow * (20 / 22)
        ema_by_bucket[(day, bucket)] = (fast, slow)
    out = []
    last = (bars[0].close, bars[0].close)
    for b in bars:
        bucket = (b.dt.hour * 60 + b.dt.minute) // 15
        # current 15m bucket closes at this bar only if bar is its last
        # 5m slice (minute % 15 == 10); otherwise use previous bucket
        key = (b.day, bucket) if b.dt.minute % 15 == 10 else None
        if key and key in ema_by_bucket:
            last = ema_by_bucket[key]
        out.append(last)
    return out


def compute_features(bars):
    emas = _ema15(bars)
    feats = []
    vol_history = []       # realized_vol of all prior bars (past-only)
    day = None
    day_open = day_high = day_low = 0.0
    pv = vv = 0.0
    day_closes = []
    for i, b in enumerate(bars):
        if b.day != day:
            day = b.day
            day_open, day_high, day_low = b.open, b.high, b.low
            pv = vv = 0.0
            day_closes = []
        day_high = max(day_high, b.high)
        day_low = min(day_low, b.low)
        tp = (b.high + b.low + b.close) / 3
        pv += tp * b.vol
        vv += b.vol
        vwap = pv / vv if vv else b.close
        day_closes.append(b.close)
        span = day_high - day_low
        eff = abs(b.close - day_open) / span if span > 0 else 0.0
        rets = [day_closes[j] / day_closes[j - 1] - 1
                for j in range(max(1, len(day_closes) - 12), len(day_closes))]
        rvol = statistics.pstdev(rets) if len(rets) >= 2 else 0.0
        if vol_history:
            pct = sum(1 for v in vol_history if v <= rvol) / len(vol_history)
        else:
            pct = 0.5
        vol_history.append(rvol)
        fast, slow = emas[i]
        feats.append(Features(
            eff_ratio=eff, realized_vol=rvol, vol_percentile=pct,
            vwap_dev=b.close / vwap - 1, ema_fast=fast, ema_slow=slow,
            segment=segment_of(b.dt)))
    return feats
