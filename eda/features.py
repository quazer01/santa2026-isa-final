"""Per-puzzle features for Santa 2026 EDA.

Usage: py -3.13 eda/features.py  -> eda/features_scored.csv, eda/features_practice.csv
Lengths come from submission CSVs replayed by validate.py's rules (only valid programs count).
"""
import csv
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from validate import load_puzzles, run  # noqa: E402

SMALL_PRIMES = [p for p in range(2, 200) if all(p % q for q in range(2, int(p ** 0.5) + 1))]


def smooth_frac(n):
    """log of the 199-smooth part of n over log n (1.0 = fully smooth)."""
    if n <= 1:
        return 1.0
    m = n
    for p in SMALL_PRIMES:
        while m % p == 0:
            m //= p
    return 1 - math.log(m) / math.log(n) if m > 1 else 1.0


def near_smooth(n, E=3):
    return max(smooth_frac(n + e) for e in range(-E, E + 1) if n + e > 1)


def start_divisibility(t, starts):
    """Number of starting values > 1 dividing t."""
    return sum(1 for s in starts if s > 1 and t % s == 0)


def features(pid, p):
    S, T = p["start"], sorted(set(p["targets"]))
    new = [t for t in T if t not in S]
    logs = [math.log10(t) for t in T]
    gaps = [b - a for a, b in zip(T, T[1:])]
    rel = [g / b for g, b in zip(gaps, T[1:])]
    close_pairs = sum(1 for r in rel if r < 1e-4)
    return {
        "id": pid,
        "n_start": len(S),
        "max_start": max(S),
        "n_targets": len(T),
        "lower_bound": len(new),
        "log10_limit": round(math.log10(p["limit"]), 2),
        "log10_tmax": round(max(logs), 2),
        "log10_tmin": round(min(logs), 2),
        "log_spread": round(max(logs) - min(logs), 2),
        "close_pairs": close_pairs,
        "close_frac": round(close_pairs / max(1, len(T) - 1), 3),
        "smooth_mean": round(sum(smooth_frac(t) for t in T) / len(T), 3),
        "near_smooth_mean": round(sum(near_smooth(t) for t in T) / len(T), 3),
        "start_div_mean": round(sum(start_divisibility(t, S) for t in T) / len(T), 3),
    }


def lengths(sub_path, puzzles):
    out = {}
    with open(sub_path, newline="", encoding="utf-8") as f:
        r = csv.reader(f)
        next(r)
        for pid, cell in r:
            if pid in puzzles:
                prog = json.loads(cell)
                out[pid] = len(prog) if run(puzzles[pid], prog) is None else None
    return out


def write(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    root = os.path.dirname(here)
    scored = load_puzzles(os.path.join(root, "data/puzzles.csv"))
    subs = {  # our own solver generations, oldest first
        "len_baseline": "submission.csv",
        "len_solver2": "submission_best.csv",
        "len_best": "runs/best.csv",
    }
    extra = sys.argv[1:]  # optional name=path for public notebook outputs
    for e in extra:
        k, v = e.split("=", 1)
        subs[k] = v
    L = {k: lengths(os.path.join(root, v), scored) for k, v in subs.items()}
    rows = []
    for pid, p in scored.items():
        row = features(pid, p)
        for k in subs:
            row[k] = L[k].get(pid)
        rows.append(row)
    write(os.path.join(here, "features_scored.csv"), rows)

    prows = []
    with open(os.path.join(root, "data/practice_puzzles.csv"), newline="", encoding="utf-8") as f:
        meta = {r["id"]: r for r in csv.DictReader(f)}
    for pid, p in load_puzzles(os.path.join(root, "data/practice_puzzles.csv")).items():
        row = features(pid, p)
        row["family"] = meta[pid]["family"]
        row["design_tier"] = meta[pid]["design_tier"]
        prows.append(row)
    write(os.path.join(here, "features_practice.csv"), prows)
    print(len(rows), "scored,", len(prows), "practice")


if __name__ == "__main__":
    main()
