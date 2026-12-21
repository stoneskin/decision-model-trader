"""Strategy library: each returns desired exposure (0/1) per 5m bar,
known at bar close, filled next bar open by the backtest engine.
Long/flat only, flat by day end. Definitions match the 2026-12-20
three-family probe so numbers stay comparable.
"""
from datetime import time


def orb_positions(bars, range_minutes=30):
    """Opening range breakout: first close above first-30m high after
    10:00, stop on close below range midpoint, one trade/day."""
    pos = [0] * len(bars)
    day = None
    rng_high = rng_low = None
    holding = done = False
    for i, b in enumerate(bars):
        if b.day != day:
            day = b.day
            rng_high = rng_low = None
            holding = done = False
        if b.dt.time() < time(10, 0):
            rng_high = b.high if rng_high is None else max(rng_high, b.high)
            rng_low = b.low if rng_low is None else min(rng_low, b.low)
            continue
        if rng_high is None:
            continue
        mid = (rng_high + rng_low) / 2
        if not holding and not done and b.close > rng_high:
            holding = done = True
        elif holding and b.close < mid:
            holding = False
        pos[i] = 1 if holding else 0
    return pos


def meanrev_positions(bars, feats, entry_dev=-0.0025, stop_dev=-0.006,
                      max_trades_per_day=6):
    """VWAP mean reversion: buy dev <= entry, exit dev >= 0 or stop.
    Daily trade cap + one-bar cooldown after exit (cost control)."""
    pos = [0] * len(bars)
    day = None
    holding = False
    trades_today = 0
    cooldown = 0
    for i, (b, f) in enumerate(zip(bars, feats)):
        if b.day != day:
            day = b.day
            holding = False
            trades_today = 0
            cooldown = 0
        if cooldown > 0:
            cooldown -= 1
        if not holding and cooldown == 0 and trades_today < max_trades_per_day \
                and f.vwap_dev <= entry_dev:
            holding = True
            trades_today += 1
        elif holding and (f.vwap_dev >= 0 or f.vwap_dev <= stop_dev):
            holding = False
            cooldown = 1
        pos[i] = 1 if holding else 0
    return pos


def ema_trend_positions(bars, feats):
    """EMA9/21 (15m) trend control arm."""
    return [1 if f.ema_fast > f.ema_slow else 0 for f in feats]


def dispatch_positions(bars, feats, regimes):
    """Regime dispatch: TREND -> ORB, RANGE -> mean reversion,
    HIGH_VOL -> flat, pre-decision (None) -> flat."""
    orb = orb_positions(bars)
    mr = meanrev_positions(bars, feats)
    out = []
    for i, regime in enumerate(regimes):
        if regime == "trend":
            out.append(orb[i])
        elif regime == "range":
            out.append(mr[i])
        else:
            out.append(0)
    return out
