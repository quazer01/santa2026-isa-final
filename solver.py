"""Elf Calculator solver: digit table + reverse beam search per target.

Usage: python solver.py [--width W] [--out submission.csv] [--puzzles data/puzzles.csv] [--limit N]
"""
import argparse
import csv
import json
import math
from multiprocessing import Pool

from validate import load_puzzles, run

NREG = 48


class Machine:
    """Tracks register contents and emits instructions."""

    def __init__(self, puzzle):
        self.limit = puzzle["limit"]
        self.regs = [None] * NREG
        for k, v in enumerate(puzzle["start"]):
            self.regs[k] = v
        self.prog = []

    def emit(self, op, i, j, d):
        a, b = self.regs[i], self.regs[j]
        if op == "+":
            v = a + b
        elif op == "-":
            v = a - b
        elif op == "*":
            v = a * b
        else:
            v = a // b
        assert 0 < v <= self.limit, (op, a, b, v)
        self.regs[d] = v
        self.prog.append([op, i, j, d])
        return v

    def reg_of(self, value, avoid=None):
        for k, v in enumerate(self.regs):
            if v == value and k != avoid:
                return k
        for k, v in enumerate(self.regs):
            if v == value:
                return k
        raise KeyError(value)


def build_digits(m, K, free):
    """Make every value 1..K present, writing new ones into `free` registers."""
    present = {v for v in m.regs if v is not None}
    free = list(free)
    for k in range(1, K + 1):
        if k in present:
            continue
        if not free:
            break
        d = free.pop(0)
        if k == 1:
            s = m.reg_of(next(v for v in m.regs if v is not None))
            m.emit("/", s, s, d)
        else:
            a = m.reg_of(k - 1)
            one = m.reg_of(1)
            m.emit("+", a, one, d)
        present.add(k)
    return free


def search(v, values, limit, width):
    """Reverse search: fewest ops to produce v from register `values`.

    Returns (cost, start_value, forward_ops) where forward_ops is a list of
    (op, kind, operand): kind 'r' means acc = acc op operand, kind 'l' means acc = operand op acc.
    """
    vals = sorted(set(values))
    vset = set(vals)
    if v in vset:
        return 0, v, []
    big = [r for r in vals if r >= 2]
    best = {v: 0}
    parent = {}
    buckets = {0: [v]}
    found = None
    c = 0
    while found is None or c < found[0]:
        layer = buckets.pop(c, None)
        if layer is None:
            c += 1
            if c > 200:
                break
            continue
        layer = sorted({u for u in layer if best[u] == c})[:width]
        for u in layer:
            cands = []
            for r in big:
                q, rem = divmod(u, r)
                if rem == 0:
                    cands.append((q, 1, [("*", "r", r)]))
                else:
                    if rem in vset and q > 0:
                        cands.append((q, 2, [("*", "r", r), ("+", "r", rem)]))
                    up = r - rem
                    if up in vset and u + up <= limit:
                        cands.append((q + 1, 2, [("*", "r", r), ("-", "r", up)]))
            for r in vals:
                if r < u:
                    cands.append((u - r, 1, [("+", "r", r)]))
                elif r > u:
                    cands.append((r - u, 1, [("-", "l", r)]))
            for p, dc, ops in cands:
                nc = c + dc
                if p in vset:
                    if found is None or nc < found[0]:
                        found = (nc, p, u, ops)
                    continue
                if nc < best.get(p, 1 << 30):
                    best[p] = nc
                    parent[p] = (u, ops)
                    buckets.setdefault(nc, []).append(p)
        c += 1
    cost, p, u, ops = found
    chain = list(ops)
    while u != v:
        pu, pops = parent[u]
        chain.extend(pops)
        u = pu
    return cost, p, chain


def solve(puzzle, K, P, width):
    m = Machine(puzzle)
    n = len(puzzle["start"])
    K = min(K, puzzle["limit"])
    free = list(range(n, NREG))
    slots = free[-(P + 1):]
    free = build_digits(m, K, free[: len(free) - (P + 1)])
    slots = free + slots  # unused digit registers also hold kept targets
    covered = {v for v in puzzle["start"]}
    turn = 0
    for t in puzzle["targets"]:
        if t in covered:
            continue
        work = slots[turn % len(slots)]
        turn += 1
        values = [x for k, x in enumerate(m.regs) if x is not None and k != work]
        cost, start, chain = search(t, values, m.limit, width)
        cur = m.reg_of(start, avoid=None)
        for op, kind, operand in chain:
            # operand register must not be the work register once it has been clobbered
            src = m.reg_of(operand, avoid=work if cur == work else None)
            if kind == "r":
                v = m.emit(op, cur, src, work)
            else:
                v = m.emit(op, src, cur, work)
            covered.add(v)
            cur = work
        covered.add(t)
    return m.prog


CONFIGS = [(K, P) for K in (24, 32, 40) for P in (3, 6)]


def solve_best(args):
    pid, puzzle, width = args
    best = None
    for K, P in CONFIGS:
        if len(puzzle["start"]) + K + P + 1 > NREG:
            K = NREG - len(puzzle["start"]) - P - 1
        try:
            prog = solve(puzzle, K, P, width)
        except (AssertionError, KeyError, TypeError):
            continue
        if run(puzzle, prog) is None and (best is None or len(prog) < len(best)):
            best = prog
    return pid, best


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--puzzles", default="data/puzzles.csv")
    ap.add_argument("--out", default="submission.csv")
    ap.add_argument("--width", type=int, default=24)
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    puzzles = load_puzzles(a.puzzles)
    ids = sorted(puzzles)[: a.limit or None]
    with Pool() as pool:
        results = dict(pool.imap_unordered(solve_best, [(i, puzzles[i], a.width) for i in ids], chunksize=4))
    failed = [i for i in ids if results[i] is None]
    print("failed:", len(failed), failed[:10])
    print("total:", sum(len(results[i]) for i in ids if results[i]))
    with open(a.out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "program"])
        for i in ids:
            w.writerow([i, json.dumps(results[i], separators=(",", ":"))])


if __name__ == "__main__":
    main()
