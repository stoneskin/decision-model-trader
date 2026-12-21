"""QQQ 5m bar loading / fetching (Yahoo chart API). Data stays in data/
(gitignored); rerun `python3 -m dmt2.data` to refresh."""
import json
import os
import subprocess
from dataclasses import dataclass
from datetime import datetime, time
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_PATH = os.path.join(ROOT, "data", "qqq_5m_60d.json")
URL = ("https://query1.finance.yahoo.com/v8/finance/chart/QQQ"
       "?range=60d&interval=5m")
ET = ZoneInfo("America/New_York")


@dataclass
class Bar:
    dt: datetime
    open: float
    high: float
    low: float
    close: float
    vol: float

    @property
    def day(self):
        return self.dt.date()


def fetch(path=DATA_PATH):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    subprocess.run(["curl", "-s", "-A", "Mozilla/5.0", URL, "-o", path],
                   check=True)
    return path


def load_bars(path=DATA_PATH):
    """Regular-session 5m bars, ET, sorted. Drops null rows."""
    with open(path) as f:
        result = json.load(f)["chart"]["result"][0]
    q = result["indicators"]["quote"][0]
    bars = []
    for i, ts in enumerate(result["timestamp"]):
        o, h, l, c, v = (q[k][i] for k in
                         ("open", "high", "low", "close", "volume"))
        if None in (o, h, l, c):
            continue
        dt = datetime.fromtimestamp(ts, ET)
        if time(9, 30) <= dt.time() <= time(15, 55):
            bars.append(Bar(dt, o, h, l, c, v or 0))
    bars.sort(key=lambda b: b.dt)
    return bars


def group_days(bars):
    days = {}
    for b in bars:
        days.setdefault(b.day, []).append(b)
    return [days[d] for d in sorted(days)]


if __name__ == "__main__":
    fetch()
    bars = load_bars()
    print(f"{len(bars)} bars {bars[0].dt} .. {bars[-1].dt} "
          f"days={len(group_days(bars))}")
