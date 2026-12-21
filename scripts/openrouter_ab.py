#!/usr/bin/env python3
"""OpenRouter sanitized A/B: cloud five + local two, same states, same question.

Plan: docs/v1/openrouter-ab-plan.md. Stdlib only, so the same script runs on the
desktop (local arms 8099/8100) and anywhere else (cloud arms).

Usage:
    openrouter_ab.py gen            # build data/ab-states-v0.jsonl from CSV
    openrouter_ab.py run --arms cloud|local|all [--limit N]
    openrouter_ab.py score          # table from cached responses (no network)

Cloud auth: OPENROUTER_API_KEY env var, or the Muse surrogate credential
(custom.openrouter) when running inside Muse. Key never enters the repo.
Responses cache to results/ab-cache/<arm>.jsonl; reruns skip finished ids.
"""
import argparse
import csv
import json
import math
import os
import statistics
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CSV_PATH = os.path.join(ROOT, "data", "yfinance_1h_2y.csv")
STATES_PATH = os.path.join(ROOT, "data", "ab-states-v0.jsonl")
CACHE_DIR = os.path.join(ROOT, "results", "ab-cache")

FLAT_BAND = 0.0005  # +-0.05%, frozen in docs/v1/openrouter-ab-plan.md
N_STATES = 1000
LABELS = ["up", "down", "flat"]

QUESTIONS = {
  "direction": {
    "direction": {
        "type": "choice",
        "instructions": "What is the most likely direction of this ETF "
                        "over the next trading hour?",
        "criteria": {
            "up": "next-hour close rises more than 0.05%",
            "down": "next-hour close falls more than 0.05%",
            "flat": "next-hour close moves at most 0.05% either way",
        },
    }
  },
  "magnitude": {
    "magnitude": {
        "type": "choice",
        "instructions": "How much will this ETF move over the next trading "
                        "hour, regardless of direction?",
        "criteria": {
            "quiet": "absolute move at most 0.05%",
            "normal": "absolute move more than 0.05% and at most 0.15%",
            "active": "absolute move more than 0.15% and at most 0.30%",
            "big": "absolute move more than 0.30%",
        },
    }
  },
}
QUESTIONS["direction-daily"] = {
    "direction": {
        "type": "choice",
        "instructions": "What is the most likely direction of this ETF "
                        "over the next trading day?",
        "criteria": {
            "up": "next-day close rises more than 0.2%",
            "down": "next-day close falls more than 0.2%",
            "flat": "next-day close moves at most 0.2% either way",
        },
    }
}
QUESTION = QUESTIONS["direction"]  # back-compat for tests/imports
DAILY_FLAT_BAND = 0.002
DAILY_STATES_PATH = os.path.join(ROOT, "data", "ab-states-daily-v0.jsonl")
DAILY_CSV_PATH = os.path.join(ROOT, "data", "qqq_daily_10y.csv")
MAG_LABELS = ["quiet", "normal", "active", "big"]


def mag_label(next_return):
    a = abs(next_return)
    if a <= 0.0005:
        return "quiet"
    if a <= 0.0015:
        return "normal"
    if a <= 0.0030:
        return "active"
    return "big"


def labels_for(question, states):
    if question == "magnitude":
        return {s["id"]: mag_label(s["next_return"]) for s in states}, MAG_LABELS
    if question == "direction-daily":
        def lab(r):
            return "up" if r > DAILY_FLAT_BAND else \
                "down" if r < -DAILY_FLAT_BAND else "flat"
        return {s["id"]: lab(s["next_return"]) for s in states}, LABELS
    return {s["id"]: s["label"] for s in states}, LABELS

# arm name -> (kind, model slug or local port, price per 1M input tokens)
ARMS = {
    "gemini-decision-2": ("cloud", "google/gemini-decision-2", 0.10),
    "liquid-d1.3-ultra": ("cloud", "liquid/d1.3-ultra", 0.042),
    "pplx-decider-v1.3-free": ("cloud", "perplexity/pplx-decider-v1.3:free", 0.0),
    "jev-1.16": ("cloud", "typesafe/jev-1.16", 0.021),
    "microsoft-decision-1.1": ("cloud", "microsoft/microsoft-decision-1.1", 0.042),
    "nemotron-local": ("local", 8099, 0.0),
    "decider-local": ("local", 8100, 0.0),
}


# ---------- state generation ----------

def ema_series(values, span):
    k = 2.0 / (span + 1)
    out, cur = [], None
    for v in values:
        cur = v if cur is None else v * k + cur * (1 - k)
        out.append(cur)
    return out


def rsi_series(closes, period=14):
    out = [None] * len(closes)
    gains = losses = 0.0
    for i in range(1, len(closes)):
        d = closes[i] - closes[i - 1]
        g, l = max(d, 0.0), max(-d, 0.0)
        if i <= period:
            gains += g / period
            losses += l / period
            if i == period:
                out[i] = 100.0 if losses == 0 else 100 - 100 / (1 + gains / losses)
        else:
            gains = (gains * (period - 1) + g) / period
            losses = (losses * (period - 1) + l) / period
            out[i] = 100.0 if losses == 0 else 100 - 100 / (1 + gains / losses)
    return out


def label_of(next_return):
    if next_return > FLAT_BAND:
        return "up"
    if next_return < -FLAT_BAND:
        return "down"
    return "flat"


def build_states(rows, n=N_STATES):
    """rows: QQQ hourly bars sorted by time, dicts with Datetime/Close/Volume."""
    closes = [float(r["Close"]) for r in rows]
    vols = [float(r["Volume"]) for r in rows]
    ema12, ema50 = ema_series(closes, 12), ema_series(closes, 50)
    rsi = rsi_series(closes)
    # 200 trading days of hourly bars ~ 1400 bars; SMA proxy for the
    # 200-day average (state text says "200-day average").
    sma200 = [None] * len(closes)
    run = 0.0
    for i, c in enumerate(closes):
        run += c
        if i >= 1400:
            run -= closes[i - 1400]
        if i >= 1399:
            sma200[i] = run / 1400

    states = []
    for i in range(len(rows) - 1):
        if sma200[i] is None or rsi[i] is None or i < 24:
            continue
        # Label must be the next trading hour, not the overnight gap:
        # skip when the next bar is on a different calendar date.
        if rows[i]["Datetime"][:10] != rows[i + 1]["Datetime"][:10]:
            continue
        c = closes[i]
        rets = [closes[j] / closes[j - 1] - 1 for j in range(i - 23, i + 1)]
        vol24 = statistics.pstdev(rets) * 100
        vavg = statistics.mean(vols[i - 23:i + 1])
        state = (
            "A broad US equity index ETF, hourly bars. "
            f"Last close vs 12h EMA: {(c / ema12[i] - 1) * 100:+.2f}%; "
            f"vs 50h EMA: {(c / ema50[i] - 1) * 100:+.2f}%. "
            f"Returns: 1h {(c / closes[i - 1] - 1) * 100:+.2f}%, "
            f"6h {(c / closes[i - 6] - 1) * 100:+.2f}%, "
            f"24h {(c / closes[i - 24] - 1) * 100:+.2f}%. "
            f"RSI(14) {rsi[i]:.0f}. "
            f"Realized volatility (24h, hourly sigma) {vol24:.2f}%. "
            f"Volume vs 24h average: {vols[i] / vavg:.2f}x. "
            f"Distance from 200-day average: {(c / sma200[i] - 1) * 100:+.2f}%."
        )
        nxt = closes[i + 1] / c - 1
        states.append({
            "id": len(states),
            "datetime": rows[i]["Datetime"],  # audit only, never sent
            "state": state,
            "label": label_of(nxt),
            "next_return": nxt,
        })
    states = states[-n:]
    for j, s in enumerate(states):
        s["id"] = j
    return states


def cmd_gen(_args):
    with open(CSV_PATH, newline="") as f:
        rows = [r for r in csv.DictReader(f) if r["Ticker"] == "QQQ"]
    rows.sort(key=lambda r: r["Datetime"])
    states = build_states(rows)
    with open(STATES_PATH, "w") as f:
        for s in states:
            f.write(json.dumps(s) + "\n")
    from collections import Counter
    print(f"wrote {len(states)} states -> {STATES_PATH}")
    print("range:", states[0]["datetime"], "->", states[-1]["datetime"])
    print("labels:", dict(Counter(s["label"] for s in states)))


# ---------- calling ----------

def load_states(question="direction"):
    path = DAILY_STATES_PATH if question == "direction-daily" else STATES_PATH
    with open(path) as f:
        return [json.loads(line) for line in f if line.strip()]


def cache_path(arm):
    return os.path.join(CACHE_DIR, arm + ".jsonl")


def load_cache(arm):
    done = {}
    p = cache_path(arm)
    if os.path.exists(p):
        with open(p) as f:
            for line in f:
                if line.strip():
                    rec = json.loads(line)
                    done[rec["id"]] = rec
    return done


def cloud_request(slug, state, question="direction"):
    payload = {
        "model": slug,
        "state": state,
        "questions": QUESTIONS[question],
        "provider": {"zdr": True, "data_collection": "deny"},
    }
    req = urllib.request.Request(
        "https://openrouter.ai/api/v1/decisions",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json",
                 "User-Agent": "decision-model-trader/0.1"})
    key = os.environ.get("OPENROUTER_API_KEY")
    if key:
        req.add_header("Authorization", "Bearer " + key)
        with urllib.request.urlopen(req, timeout=120) as resp:
            return json.loads(resp.read())
    # Inside Muse: stored custom.openrouter credential via surrogate.
    sys.path.insert(0, "/opt/muse/skills/custom-connector-setup/bin")
    from dynamic_credentials import add_surrogate_to_request, read_json_response
    add_surrogate_to_request(req, "custom.openrouter",
                             allowed_hosts=["openrouter.ai"])
    with urllib.request.urlopen(req, timeout=120) as resp:
        return read_json_response(resp)


def local_request(port, state, question="direction"):
    payload = {"state": state, "questions": QUESTIONS[question]}
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}/v1/systemone",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        return json.loads(resp.read())


def extract_probs(data, question="direction"):
    labels = MAG_LABELS if question == "magnitude" else LABELS
    ans = (data.get("answers") or {}).get(
        "magnitude" if question == "magnitude" else "direction") or {}
    if ans.get("type") == "refusal":
        return None, "refusal"
    probs = ans.get("probabilities")
    if not probs or any(k not in probs for k in labels):
        return None, "missing probabilities"
    return {k: float(probs[k]) for k in labels}, None


def run_arm(arm, states, limit=None, workers=8, question="direction"):
    kind, target, _price = ARMS[arm]
    cache_arm = arm + {"direction": "", "magnitude": "-mag",
                       "direction-daily": "-daily"}[question]
    done = load_cache(cache_arm)
    todo = [s for s in states
            if "probabilities" not in done.get(s["id"], {})]
    if limit:
        todo = todo[:limit]
    if not todo:
        print(f"{arm}: nothing to do ({len(done)} cached)")
        return
    os.makedirs(CACHE_DIR, exist_ok=True)
    lock = threading.Lock()
    out = open(cache_path(cache_arm), "a")
    stats = {"ok": 0, "fail": 0}

    def one(s):
        t0 = time.time()
        rec = {"id": s["id"], "arm": arm}
        try:
            data = (cloud_request(target, s["state"], question) if kind == "cloud"
                    else local_request(target, s["state"], question))
            probs, err = extract_probs(data, question)
            rec["latency_ms"] = round((time.time() - t0) * 1000)
            rec["usage"] = data.get("usage") or {}
            rec["served_model"] = data.get("model")
            if probs:
                rec["probabilities"] = probs
            else:
                rec["error"] = err
                rec["raw"] = data
        except Exception as exc:  # HTTP, network, parse: record, keep going
            rec["error"] = f"{type(exc).__name__}: {exc}"[:300]
            if isinstance(exc, urllib.error.HTTPError):
                try:
                    rec["error"] += " " + exc.read().decode("utf-8", "replace")[:300]
                except Exception:
                    pass
        with lock:
            out.write(json.dumps(rec) + "\n")
            out.flush()
            stats["ok" if "probabilities" in rec else "fail"] += 1
            n = stats["ok"] + stats["fail"]
            if n % 100 == 0:
                print(f"{arm}: {n}/{len(todo)} ok={stats['ok']} fail={stats['fail']}",
                      flush=True)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(one, todo))
    out.close()
    print(f"{arm}: done ok={stats['ok']} fail={stats['fail']}")


def build_daily_states(rows, n=N_STATES):
    """rows: daily bars sorted, dicts with Date/Close/Volume (adjusted)."""
    closes = [float(r["Close"]) for r in rows]
    vols = [float(r["Volume"] or 0) for r in rows]
    ema20, ema50 = ema_series(closes, 20), ema_series(closes, 50)
    rsi = rsi_series(closes)
    sma200 = [None] * len(closes)
    run = 0.0
    for i, c in enumerate(closes):
        run += c
        if i >= 200:
            run -= closes[i - 200]
        if i >= 199:
            sma200[i] = run / 200
    states = []
    for i in range(len(rows) - 1):
        if sma200[i] is None or rsi[i] is None or i < 20:
            continue
        c = closes[i]
        rets = [closes[j] / closes[j - 1] - 1 for j in range(i - 19, i + 1)]
        vol20 = statistics.pstdev(rets) * 100
        vavg = statistics.mean(vols[i - 19:i + 1]) or 1
        state = (
            "A broad US equity index ETF, daily bars. "
            f"Last close vs 20d EMA: {(c / ema20[i] - 1) * 100:+.2f}%; "
            f"vs 50d EMA: {(c / ema50[i] - 1) * 100:+.2f}%. "
            f"Returns: 1d {(c / closes[i - 1] - 1) * 100:+.2f}%, "
            f"5d {(c / closes[i - 5] - 1) * 100:+.2f}%, "
            f"20d {(c / closes[i - 20] - 1) * 100:+.2f}%. "
            f"RSI(14) {rsi[i]:.0f}. "
            f"Realized volatility (20d, daily sigma) {vol20:.2f}%. "
            f"Volume vs 20d average: {vols[i] / vavg:.2f}x. "
            f"Distance from 200-day average: {(c / sma200[i] - 1) * 100:+.2f}%."
        )
        states.append({"id": len(states), "datetime": rows[i]["Date"],
                       "state": state, "label": "",
                       "next_return": closes[i + 1] / c - 1})
    states = states[-n:]
    for j, st in enumerate(states):
        st["id"] = j
    return states


def cmd_gen_daily(_args):
    with open(DAILY_CSV_PATH, newline="") as f:
        rows = list(csv.DictReader(f))
    rows.sort(key=lambda r: r["Date"])
    states = build_daily_states(rows)
    with open(DAILY_STATES_PATH, "w") as f:
        for st in states:
            f.write(json.dumps(st) + "\n")
    label_by_id, _ = labels_for("direction-daily", states)
    from collections import Counter
    print(f"wrote {len(states)} daily states -> {DAILY_STATES_PATH}")
    print("range:", states[0]["datetime"], "->", states[-1]["datetime"])
    print("labels:", dict(Counter(label_by_id.values())))


def cmd_run(args):
    states = load_states(args.question)
    arms = [a for a, (k, _t, _p) in ARMS.items()
            if args.arms == "all" or k == args.arms]
    for arm in arms:
        run_arm(arm, states, limit=args.limit, workers=args.workers,
                question=args.question)


# ---------- scoring ----------

def score_arm(records, label_by_id, label_set=LABELS, ids=None):
    rows = []
    for rec in records.values():
        if "probabilities" not in rec:
            continue
        if ids is not None and rec["id"] not in ids:
            continue
        rows.append((label_by_id[rec["id"]], rec["probabilities"]))
    if not rows:
        return None
    brier = statistics.mean(
        sum((p[k] - (1.0 if k == label else 0.0)) ** 2 for k in label_set)
        for label, p in rows)
    logloss = statistics.mean(
        -math.log(max(p[label], 1e-12)) for label, p in rows)
    hit = statistics.mean(
        1.0 if max(p, key=p.get) == label else 0.0 for label, p in rows)
    nonflat = [(l, p) for l, p in rows if l != "flat"]
    hit_nf = (statistics.mean(
        1.0 if max(p, key=p.get) == l else 0.0 for l, p in nonflat)
        if nonflat else 0.0)
    # ECE on P(first label), 10 equal-width bins
    key = label_set[0]
    ece, bins = 0.0, [[] for _ in range(10)]
    for label, p in rows:
        bins[min(int(p[key] * 10), 9)].append((p[key], 1.0 if label == key else 0.0))
    for b in bins:
        if b:
            ece += len(b) / len(rows) * abs(
                statistics.mean(x for x, _ in b) - statistics.mean(y for _, y in b))
    return {"n": len(rows), "brier": brier, "logloss": logloss,
            "hit": hit, "hit_nonflat": hit_nf, "ece_up": ece}


def vol_rule_records(states, label_by_id, feature="vol"):
    """Persistence baseline: feature quintile -> label frequencies,
    fit on first half, predicted on second half. feature=vol (magnitude)
    or mom20 (daily direction, 20d return parsed from state)."""
    import re as _re
    if feature == "mom20":
        def vol(st):
            return float(_re.search(r"20d ([+-][\d.]+)%", st["state"]).group(1))
    else:
        def vol(st):
            return float(_re.search(r"sigma\) ([\d.]+)%", st["state"]).group(1))
    half = len(states) // 2
    fit, test = states[:half], states[half:]
    vols = sorted(vol(st) for st in fit)
    cuts = [vols[int(q * len(vols))] for q in (0.2, 0.4, 0.6, 0.8)]
    def quintile(v):
        return sum(1 for c in cuts if v > c)
    from collections import Counter
    freq = [Counter() for _ in range(5)]
    for st in fit:
        freq[quintile(vol(st))][label_by_id[st["id"]]] += 1
    records = {}
    for st in test:
        f = freq[quintile(vol(st))]
        total = sum(f.values())
        records[st["id"]] = {"id": st["id"], "probabilities":
                             {k: f[k] / total for k in
                              (MAG_LABELS if feature == "vol" else LABELS)}}
    return records


def cmd_score(args):
    question = args.question
    states = load_states(question)
    label_by_id, label_set = labels_for(question, states)
    from collections import Counter
    freq = Counter(label_by_id.values())
    clim = {k: freq[k] / len(states) for k in label_set}
    clim_records = {s["id"]: {"id": s["id"], "probabilities": clim} for s in states}
    suffix = {"direction": "", "magnitude": "-mag",
              "direction-daily": "-daily"}[question]

    print(f"question={question} states={len(states)} labels={dict(freq)} "
          f"range {states[0]['datetime'][:10]}..{states[-1]['datetime'][:10]}")
    header = (f"{'arm':28s} {'n':>5s} {'fail':>5s} {'brier':>8s} {'logloss':>8s} "
              f"{'hit':>6s} {'hit!flat':>8s} {'ece':>7s} {'cost$':>8s} {'med_ms':>7s}")
    print(header)
    print("-" * len(header))

    def show(name, records, price=0.0, ids=None):
        sc = score_arm(records, label_by_id, label_set, ids=ids)
        fails = sum(1 for r in records.values() if "probabilities" not in r)
        if sc is None:
            print(f"{name:28s} {'-':>5s} {fails:>5d}  (no successful responses)")
            return
        cost, lat = 0.0, []
        for r in records.values():
            if ids is not None and r["id"] not in ids:
                continue
            u = r.get("usage") or {}
            if u.get("cost") is not None:
                cost += float(u["cost"])
            elif u.get("input_tokens") is not None:
                cost += u["input_tokens"] * price / 1e6
            if r.get("latency_ms") is not None:
                lat.append(r["latency_ms"])
        med = int(statistics.median(lat)) if lat else 0
        print(f"{name:28s} {sc['n']:>5d} {fails:>5d} {sc['brier']:>8.4f} "
              f"{sc['logloss']:>8.4f} {sc['hit']:>6.3f} {sc['hit_nonflat']:>8.3f} "
              f"{sc['ece_up']:>7.4f} {cost:>8.4f} {med:>7d}")

    show("climatology", clim_records)
    for arm, (_k, _t, price) in ARMS.items():
        show(arm, load_cache(arm + suffix), price)
    if question in ("magnitude", "direction-daily"):
        half = len(states) // 2
        test_ids = {s["id"] for s in states[half:]}
        rule_name = "vol-rule" if question == "magnitude" else "momentum-rule"
        feature = "vol" if question == "magnitude" else "mom20"
        print(f"--- second-half comparison (n={len(test_ids)}, "
              f"{rule_name} fit on first half) ---")
        show("climatology", clim_records, ids=test_ids)
        show(rule_name, vol_rule_records(states, label_by_id, feature),
             ids=test_ids)
        for arm, (_k, _t, price) in ARMS.items():
            show(arm, load_cache(arm + suffix), price, ids=test_ids)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("gen")
    sub.add_parser("gen-daily")
    r = sub.add_parser("run")
    r.add_argument("--arms", choices=["cloud", "local", "all"], default="all")
    r.add_argument("--limit", type=int, default=None)
    r.add_argument("--workers", type=int, default=8)
    r.add_argument("--question", choices=["direction", "magnitude", "direction-daily"],
                   default="direction")
    sc = sub.add_parser("score")
    sc.add_argument("--question", choices=["direction", "magnitude", "direction-daily"],
                    default="direction")
    args = p.parse_args()
    {"gen": cmd_gen, "gen-daily": cmd_gen_daily,
     "run": cmd_run, "score": cmd_score}[args.cmd](args)


if __name__ == "__main__":
    main()
