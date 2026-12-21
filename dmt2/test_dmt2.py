import unittest
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from dmt2.data import Bar
from dmt2.features import compute_features, segment_of
from dmt2.regime import RegimeTracker, classify, TREND, RANGE, HIGH_VOL
from dmt2.strategies import meanrev_positions, orb_positions
from dmt2.backtest import trades_from_positions, equity_stats

ET = ZoneInfo("America/New_York")


def bar(minute, o, h, l, c, v=1000, day=18):
    dt = datetime(2026, 12, day, 9, 30, tzinfo=ET) + timedelta(minutes=minute)
    return Bar(dt, o, h, l, c, v)


class TestFeatures(unittest.TestCase):
    def test_efficiency_ratio(self):
        bars = [bar(0, 100, 101, 99, 100), bar(5, 100, 102, 99, 102)]
        f = compute_features(bars)
        self.assertAlmostEqual(f[1].eff_ratio, 2 / 3)

    def test_vwap_dev_sign(self):
        bars = [bar(0, 100, 100, 100, 100), bar(5, 90, 90, 90, 90)]
        f = compute_features(bars)
        self.assertLess(f[1].vwap_dev, 0)

    def test_segment(self):
        self.assertEqual(segment_of(bar(0, 1, 1, 1, 1).dt), "open")
        self.assertEqual(segment_of(bar(180, 1, 1, 1, 1).dt), "midday")
        self.assertEqual(segment_of(bar(360, 1, 1, 1, 1).dt), "close")


class FakeFeat:
    def __init__(self, eff, pct, dev=0.0):
        self.eff_ratio = eff
        self.vol_percentile = pct
        self.vwap_dev = dev
        self.ema_fast = self.ema_slow = 0.0
        self.segment = "midday"
        self.realized_vol = 0.0


class TestRegime(unittest.TestCase):
    def test_classify(self):
        self.assertEqual(classify(FakeFeat(0.8, 0.5)), TREND)
        self.assertEqual(classify(FakeFeat(0.2, 0.5)), RANGE)
        self.assertEqual(classify(FakeFeat(0.8, 0.95)), HIGH_VOL)

    def test_hysteresis_and_first_decision(self):
        tr = RegimeTracker(hysteresis=3)
        # before 10:30 -> None
        self.assertIsNone(tr.update(bar(30, 1, 1, 1, 1), FakeFeat(0.8, 0.5)))
        # 10:30 first decision = trend
        self.assertEqual(tr.update(bar(60, 1, 1, 1, 1), FakeFeat(0.8, 0.5)),
                         TREND)
        # two range bars: not enough to switch
        self.assertEqual(tr.update(bar(65, 1, 1, 1, 1), FakeFeat(0.1, 0.5)),
                         TREND)
        self.assertEqual(tr.update(bar(70, 1, 1, 1, 1), FakeFeat(0.1, 0.5)),
                         TREND)
        # third consecutive range bar switches
        self.assertEqual(tr.update(bar(75, 1, 1, 1, 1), FakeFeat(0.1, 0.5)),
                         RANGE)


class TestStrategies(unittest.TestCase):
    def test_orb_one_trade(self):
        bars = [bar(m, 100, 101, 99, 100) for m in range(0, 30, 5)]
        bars += [bar(30, 100, 103, 100, 102),   # breakout close > 101
                 bar(35, 102, 103, 101, 102),
                 bar(40, 102, 102, 99, 99.5)]   # below mid 100 -> exit
        pos = orb_positions(bars)
        self.assertEqual(pos[6], 1)
        self.assertEqual(pos[8], 0)

    def test_meanrev_cap(self):
        bars, feats = [], []
        for k in range(40):
            bars.append(bar(k * 5, 100, 100, 100, 100))
            dev = -0.003 if k % 2 == 0 else 0.001
            feats.append(FakeFeat(0.1, 0.5, dev))
        pos = meanrev_positions(bars, feats, max_trades_per_day=3)
        entries = sum(1 for i in range(1, len(pos))
                      if pos[i] == 1 and pos[i - 1] == 0)
        self.assertLessEqual(entries, 3)


class TestBacktest(unittest.TestCase):
    def test_trades_next_open_and_day_flat(self):
        bars = [bar(0, 100, 100, 100, 100), bar(5, 110, 110, 110, 110),
                bar(10, 121, 121, 121, 121)]
        rets = trades_from_positions(bars, [1, 1, 0])
        self.assertEqual(len(rets), 1)
        self.assertAlmostEqual(rets[0], 0.10)  # enter 110 open, exit 121

    def test_cost_and_drawdown(self):
        st = equity_stats([0.10, -0.10], cost=0.0002)
        self.assertAlmostEqual(st["total"], 1.0998 * 0.8998 - 1)
        self.assertAlmostEqual(st["max_dd"], 0.8998 - 1)
        self.assertEqual(equity_stats([])["trades"], 0)


if __name__ == "__main__":
    unittest.main()
