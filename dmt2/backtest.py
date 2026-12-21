"""Backtest engine + report.

Exposure known at bar close, filled next bar open; forced flat at
day end (exit last bar close). Cost per round trip as % of notional.
Arms: dispatch vs single-strategy-all-regime controls, buy&hold, flat.
Walk-forward: params are canonical/fixed in phase 1, folds only split
the report (fit-on-past hook for later parameter fitting).
"""
import math
import statistics

from .data import load_bars, group_days
from .features import compute_features
from .regime import regime_series
from . import strategies

COSTS = (0.0, 0.0002, 0.0005)


def trades_from_positions(bars, pos):
    """Gross return per round trip."""
    out, entry = [], None
    for i in range(len(bars) - 1):
        want = pos[i]
        same_day = bars[i + 1].day == bars[i].day
        if entry is None and want and same_day:
            entry = bars[i + 1].open
        elif entry is not None and (not want or not same_day):
            exit_px = bars[i + 1].open if same_day else bars[i].close
            out.append(exit_px / entry - 1)
            entry = None
    if entry is not None:
        out.append(bars[-1].close / entry - 1)
    return out


def equity_stats(rets, cost=0.0002):
    if not rets:
        return {"trades": 0, "total": 0.0, "max_dd": 0.0, "win_rate": 0.0}
    eq, peak, max_dd = 1.0, 1.0, 0.0
    for r in rets:
        eq *= 1 + r - cost
        peak = max(peak, eq)
        max_dd = min(max_dd, eq / peak - 1)
    return {"trades": len(rets), "total": eq - 1, "max_dd": max_dd,
            "win_rate": statistics.mean(1.0 if r > cost else 0.0
                                        for r in rets)}


def arms(bars, feats, regimes):
    return {
        "dispatch": strategies.dispatch_positions(bars, feats, regimes),
        "orb-only": strategies.orb_positions(bars),
        "meanrev-only": strategies.meanrev_positions(bars, feats),
        "ema-only": strategies.ema_trend_positions(bars, feats),
        "flat": [0] * len(bars),
    }


def walk_forward_folds(bars, n_folds=3):
    """Day-index folds (test windows); phase-1 params fixed, so folds
    are report splits. Returns list of (start_bar, end_bar)."""
    days = group_days(bars)
    per = len(days) // n_folds
    folds, idx = [], 0
    day_starts = []
    for d in days:
        day_starts.append(idx)
        idx += len(d)
    for k in range(n_folds):
        start_day = k * per
        end_day = len(days) if k == n_folds - 1 else (k + 1) * per
        start = day_starts[start_day]
        end = day_starts[end_day] if end_day < len(days) else len(bars)
        folds.append((start, end))
    return folds


def report(bars):
    feats = compute_features(bars)
    regimes = regime_series(bars, feats)
    all_arms = arms(bars, feats, regimes)
    days = group_days(bars)
    bh = bars[-1].close / bars[0].close - 1
    lines = [f"QQQ 5m bars={len(bars)} days={len(days)} "
             f"{bars[0].dt.date()}..{bars[-1].dt.date()}",
             f"buy&hold total={100 * bh:+.2f}%",
             f"{'arm':14s} {'trades':>6s} {'win%':>5s} "
             f"{'@0%':>8s} {'@0.02%':>8s} {'@0.05%':>8s} {'maxDD':>8s}"]
    for name, pos in all_arms.items():
        rets = trades_from_positions(bars, pos)
        totals = [equity_stats(rets, c)["total"] for c in COSTS]
        st = equity_stats(rets, 0.0002)
        lines.append(
            f"{name:14s} {st['trades']:>6d} {100 * st['win_rate']:>5.0f} "
            + " ".join(f"{100 * t:>+7.2f}%" for t in totals)
            + f" {100 * st['max_dd']:>+7.2f}%")
    lines.append("walk-forward folds (dispatch vs orb-only, cost 0.02%):")
    for k, (s, e) in enumerate(walk_forward_folds(bars)):
        row = []
        for name in ("dispatch", "orb-only"):
            rets = trades_from_positions(bars[s:e], all_arms[name][s:e])
            st = equity_stats(rets, 0.0002)
            row.append(f"{name} {100 * st['total']:+.2f}%/"
                       f"DD{100 * st['max_dd']:.2f}%/n{st['trades']}")
        lines.append(f"  fold{k + 1}: " + "  ".join(row))
    return "\n".join(lines)


if __name__ == "__main__":
    print(report(load_bars()))
