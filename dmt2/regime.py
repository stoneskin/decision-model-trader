"""Rule-feature regime classification with hysteresis.

Regimes: TREND / RANGE / HIGH_VOL. First decision at 10:30 ET
(observation period before that returns None). A switch requires
`hysteresis` consecutive bars classifying to the new regime.
"""
from datetime import time

TREND, RANGE, HIGH_VOL = "trend", "range", "high_vol"
FIRST_DECISION = time(10, 30)


def classify(f, eff_threshold=0.5, vol_pct_threshold=0.90):
    if f.vol_percentile >= vol_pct_threshold:
        return HIGH_VOL
    if f.eff_ratio >= eff_threshold:
        return TREND
    return RANGE


class RegimeTracker:
    def __init__(self, hysteresis=3, eff_threshold=0.5,
                 vol_pct_threshold=0.90):
        self.hysteresis = hysteresis
        self.eff_threshold = eff_threshold
        self.vol_pct_threshold = vol_pct_threshold
        self.current = None
        self._pending = None
        self._pending_count = 0
        self._day = None

    def update(self, bar, f):
        if bar.day != self._day:
            self._day = bar.day
            self.current = None
            self._pending = None
            self._pending_count = 0
        if bar.dt.time() < FIRST_DECISION:
            return None
        raw = classify(f, self.eff_threshold, self.vol_pct_threshold)
        if self.current is None:
            self.current = raw
        elif raw == self.current:
            self._pending = None
            self._pending_count = 0
        elif raw == self._pending:
            self._pending_count += 1
            if self._pending_count >= self.hysteresis:
                self.current = raw
                self._pending = None
                self._pending_count = 0
        else:
            self._pending = raw
            self._pending_count = 1
            if self.hysteresis <= 1:
                self.current = raw
                self._pending = None
                self._pending_count = 0
        return self.current


def regime_series(bars, feats, **kwargs):
    tracker = RegimeTracker(**kwargs)
    return [tracker.update(b, f) for b, f in zip(bars, feats)]
