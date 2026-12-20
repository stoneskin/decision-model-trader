#!/usr/bin/env python3
"""OpenRouter sanitized A/B: cloud five + local two, same states, same question.

Plan: openrouter-ab-plan.md. Stdlib only, so the same script runs on the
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

FLAT_BAND = 0.0005  # +-0.05%, frozen in openrouter-ab-plan.md
N_STATES = 1000
LABELS = ["up", "down", "flat"]

QUESTION = {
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
}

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

def load_states():
    with open(STATES_PATH) as f:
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


def cloud_request(slug, state):
    payload = {
        "model": slug,
        "state": state,
        "questions": QUESTION,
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


def local_request(port, state):
    payload = {"state": state, "questions": QUESTION}
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}/v1/systemone",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        return json.loads(resp.read())


def extract_probs(data):
    ans = (data.get("answers") or {}).get("direction") or {}
    if ans.get("type") == "refusal":
        return None, "refusal"
    probs = ans.get("probabilities")
    if not probs or any(k not in probs for k in LABELS):
        return None, "missing probabilities"
    return {k: float(probs[k]) for k in LABELS}, None


def run_arm(arm, states, limit=None, workers=8):
    kind, target, _price = ARMS[arm]
    done = load_cache(arm)
    todo = [s for s in states
            if "probabilities" not in done.get(s["id"], {})]
    if limit:
        todo = todo[:limit]
    if not todo:
        print(f"{arm}: nothing to do ({len(done)} cached)")
        return
    os.makedirs(CACHE_DIR, exist_ok=True)
    lock = threading.Lock()
    out = open(cache_path(arm), "a")
    stats = {"ok": 0, "fail": 0}

    def one(s):
        t0 = time.time()
        rec = {"id": s["id"], "arm": arm}
        try:
            data = (cloud_request(target, s["state"]) if kind == "cloud"
                    else local_request(target, s["state"]))
            probs, err = extract_probs(data)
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


def cmd_run(args):
    states = load_states()
    arms = [a for a, (k, _t, _p) in ARMS.items()
            if args.arms == "all" or k == args.arms]
    for arm in arms:
        run_arm(arm, states, limit=args.limit, workers=args.workers)


# ---------- scoring ----------

def score_arm(records, states_by_id):
    rows = []
    for rec in records.values():
        if "probabilities" not in rec:
            continue
        label = states_by_id[rec["id"]]["label"]
        p = rec["probabilities"]
        rows.append((label, p))
    if not rows:
        return None
    brier = statistics.mean(
        sum((p[k] - (1.0 if k == label else 0.0)) ** 2 for k in LABELS)
        for label, p in rows)
    logloss = statistics.mean(
        -math.log(max(p[label], 1e-12)) for label, p in rows)
    hit = statistics.mean(
        1.0 if max(p, key=p.get) == label else 0.0 for label, p in rows)
    nonflat = [(l, p) for l, p in rows if l != "flat"]
    hit_nf = statistics.mean(
        1.0 if max(p, key=p.get) == l else 0.0 for l, p in nonflat)
    # ECE on P(up), 10 equal-width bins
    ece, bins = 0.0, [[] for _ in range(10)]
    for label, p in rows:
        bins[min(int(p["up"] * 10), 9)].append((p["up"], 1.0 if label == "up" else 0.0))
    for b in bins:
        if b:
            ece += len(b) / len(rows) * abs(
                statistics.mean(x for x, _ in b) - statistics.mean(y for _, y in b))
    return {"n": len(rows), "brier": brier, "logloss": logloss,
            "hit": hit, "hit_nonflat": hit_nf, "ece_up": ece}


def cmd_score(_args):
    states = load_states()
    by_id = {s["id"]: s for s in states}
    from collections import Counter
    freq = Counter(s["label"] for s in states)
    clim = {k: freq[k] / len(states) for k in LABELS}
    clim_records = {s["id"]: {"id": s["id"], "probabilities": clim} for s in states}

    print(f"states={len(states)} labels={dict(freq)} "
          f"range {states[0]['datetime'][:10]}..{states[-1]['datetime'][:10]}")
    header = (f"{'arm':28s} {'n':>5s} {'fail':>5s} {'brier':>8s} {'logloss':>8s} "
              f"{'hit':>6s} {'hit!flat':>8s} {'ece_up':>7s} {'cost$':>8s} {'med_ms':>7s}")
    print(header)
    print("-" * len(header))

    def show(name, records, price=0.0):
        sc = score_arm(records, by_id)
        fails = sum(1 for r in records.values() if "probabilities" not in r)
        if sc is None:
            print(f"{name:28s} {'-':>5s} {fails:>5d}  (no successful responses)")
            return
        cost = 0.0
        lat = []
        for r in records.values():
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
        show(arm, load_cache(arm), price)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("gen")
    r = sub.add_parser("run")
    r.add_argument("--arms", choices=["cloud", "local", "all"], default="all")
    r.add_argument("--limit", type=int, default=None)
    r.add_argument("--workers", type=int, default=8)
    sub.add_parser("score")
    args = p.parse_args()
    {"gen": cmd_gen, "run": cmd_run, "score": cmd_score}[args.cmd](args)


if __name__ == "__main__":
    main()
