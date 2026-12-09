"""Elf Calculator solver v2: meet-in-the-middle over register values.

Registers are kept full of varied values. For each target we enumerate
C1 = values one op away from the registers and C2 = values two ops away
(C1 op register), then look for the target as X op Y with X, Y drawn from
registers / C1 / C2, which finds programs of up to 5 ops. Failing that, the
v1 reverse beam search builds a chain. Every result goes to the
least recently used register that this program does not need.

Run with Python 3.13 (has numpy):
  py -3.13 solver2.py [--puzzles data/puzzles.csv] [--out submission2.csv] [--limit N]
"""
import argparse
import csv
import json
from multiprocessing import Pool

import numpy as np

from solver import search as beam_search
from validate import load_puzzles, run

NREG = 48
ADD, SUB, MUL, DIV = 0, 1, 2, 3
OPCH = "+-*/"


def pair_ops(x, y, limit):
    """All legal x op y for broadcast int64 arrays x, y. Returns (vals, xi, yi, op) flat over the broadcast."""
    X, Y = np.broadcast_arrays(x, y)
    out = []
    s = X + Y
    out.append((s, (s <= limit), ADD))
    out.append((X - Y, X > Y, SUB))
    fl = X.astype(np.float64) * Y.astype(np.float64)
    ok = fl <= limit * 1.0001
    p = np.where(ok, X, 0) * np.where(ok, Y, 0)
    out.append((p, ok & (p <= limit) & (p > 0), MUL))
    safe = np.where(Y > 0, Y, 1)
    q, r = np.divmod(X, safe)
    out.append((q, (r == 0) & (q > 0) & (Y > 1), DIV))
    return out


class State:
    def __init__(self, puzzle, pin_digits):
        self.limit = puzzle["limit"]
        self.regs = [None] * NREG
        for k, v in enumerate(puzzle["start"]):
            self.regs[k] = v
        self.last = [0] * NREG
        self.clock = 0
        self.prog = []
        self.covered = set(puzzle["start"])
        self.pinned = set()
        self.pin_digits = pin_digits

    def victim(self, busy):
        best = None
        for k in range(NREG):
            if k in busy or k in self.pinned:
                continue
            if self.regs[k] is None:
                return k
            if best is None or self.last[k] < self.last[best]:
                best = k
        return best

    def touch(self, k):
        self.clock += 1
        self.last[k] = self.clock

    def emit(self, op, i, j, busy):
        a, b = self.regs[i], self.regs[j]
        v = {"+": a + b, "-": a - b, "*": a * b, "/": a // b if b and a % b == 0 else 0}[op]
        assert 0 < v <= self.limit, (op, a, b, v)
        d = self.victim(busy)
        self.regs[d] = v
        self.prog.append([op, i, j, d])
        self.touch(i)
        self.touch(j)
        self.touch(d)
        self.covered.add(v)
        busy.add(d)
        return d

    def reg_of(self, v):
        best = None
        for k, x in enumerate(self.regs):
            if x == v and (best is None or self.last[k] > self.last[best]):
                best = k
        return best


def build_sets(R, limit):
    """C1 from R x R, C2 from C1 x R. Each returned as dict of arrays, sorted by value, unique."""
    Rv = np.array(R, dtype=np.int64)
    n = len(Rv)
    ii, jj = np.meshgrid(np.arange(n), np.arange(n), indexing="ij")
    vals, A, B, O = [], [], [], []
    for v, ok, op in pair_ops(Rv[:, None], Rv[None, :], limit):
        vals.append(v[ok]); A.append(ii[ok]); B.append(jj[ok]); O.append(np.full(ok.sum(), op))
    c1 = _uniq(np.concatenate(vals), a=np.concatenate(A), b=np.concatenate(B), op=np.concatenate(O))
    m = len(c1["v"])
    ci, rj = np.meshgrid(np.arange(m), np.arange(n), indexing="ij")
    vals, A, B, O, S = [], [], [], [], []
    for side, (x, y) in enumerate(((c1["v"][:, None], Rv[None, :]), (Rv[None, :], c1["v"][:, None]))):
        for v, ok, op in pair_ops(x, y, limit):
            if side == 1 and op in (ADD, MUL):
                continue  # commutative, already covered
            vals.append(v[ok]); A.append(ci[ok]); B.append(rj[ok]); O.append(np.full(ok.sum(), op)); S.append(np.full(ok.sum(), side))
    c2 = _uniq(np.concatenate(vals), a=np.concatenate(A), b=np.concatenate(B), op=np.concatenate(O), side=np.concatenate(S))
    return Rv, c1, c2


def _uniq(v, **cols):
    u, idx = np.unique(v, return_index=True)
    out = {"v": u}
    for k, c in cols.items():
        out[k] = c[idx]
    return out


def lookup(sorted_vals, q):
    pos = np.searchsorted(sorted_vals, q)
    pos = np.minimum(pos, len(sorted_vals) - 1)
    return pos, sorted_vals[pos] == q


def join(t, A, B, limit):
    """Find a in A, b in B with t = f(a, b). Returns (ai, bi, form) or None.

    form: 'a+b', 'a-b', 'b-a', 'a*b', 'a/b', 'b/a'."""
    if len(A) == 0 or len(B) == 0:
        return None
    tries = []
    m = A < t
    tries.append(("a+b", m, t - A))
    m = A > t
    tries.append(("a-b", m, A - t))
    m = A <= limit - t
    tries.append(("b-a", m, t + A))
    m = (A > 0) & (t % np.where(A > 0, A, 1) == 0)
    tries.append(("a*b", m, t // np.where(A > 0, A, 1)))
    m = A % t == 0
    tries.append(("a/b", m, A // t))
    m = A <= limit // t
    tries.append(("b/a", m, np.where(m, A, 0) * t))
    for form, m, q in tries:
        idx = np.nonzero(m)[0]
        if len(idx) == 0:
            continue
        pos, hit = lookup(B, q[idx])
        h = np.nonzero(hit)[0]
        if len(h):
            return int(idx[h[0]]), int(pos[h[0]]), form
    return None


def solve(puzzle, pin_digits=6, width=32, bits_per_op=6.0):
    st = State(puzzle, pin_digits)
    limit = st.limit
    # pin small digits 1..pin_digits so the fallback search always makes progress
    busy = set()
    for d in range(1, min(pin_digits, limit) + 1):
        k = st.reg_of(d)
        if k is None:
            if d == 1:
                s = st.reg_of(next(v for v in st.regs if v is not None))
                k = st.emit("/", s, s, busy)
            else:
                k = st.emit("+", st.reg_of(d - 1), st.reg_of(1), busy)
        st.pinned.add(k)
    for t in puzzle["targets"]:
        if t in st.covered:
            continue
        R = sorted({v for v in st.regs if v is not None})
        Rv, c1, c2 = plan_sets(R, limit)
        F = forward_table(Rv, c1, c2)
        plan = mitm_cost(t, R, limit)
        ex = exhaustive(t, Rv, F, limit, max_cost=plan[0] - 1 if plan else 5, depth=EX_DEPTH)
        if ex is not None:
            emit_exhaustive(st, ex, Rv, c1, c2, F)
        elif plan is not None:
            emit_plan(st, plan[1])
        else:
            bp = bsearch(t, Rv, c1, F, limit, width, bits_per_op)
            if bp is not None:
                emit_backward(st, bp, Rv, c1, c2, F)
            else:
                emit_chain(st, t, R, limit)
        assert t in st.covered
    return st.prog


_last = {}


def plan_sets(R, limit):
    key = (tuple(R), limit)
    if _last.get("key") != key:
        _last["key"] = key
        _last["sets"] = build_sets(R, limit)
    return _last["sets"]


def mitm(t, R, limit):
    Rv, c1, c2 = plan_sets(R, limit)
    sets = {"R": Rv, "C1": c1["v"], "C2": c2["v"]}
    p = lookup(c1["v"], np.array([t]))
    if p[1][0]:
        return ("C1", int(p[0][0]), c1, c2, Rv)
    p = lookup(c2["v"], np.array([t]))
    if p[1][0]:
        return ("C2", int(p[0][0]), c1, c2, Rv)
    for a, b in (("R", "C2"), ("C1", "C1"), ("C1", "C2"), ("C2", "C2")):
        res = join(t, sets[a], sets[b], limit)
        if res is not None:
            ai, bi, form = res
            return ("J", (a, ai), (b, bi), form, c1, c2, Rv)
    return None


JOIN_COST = {("R", "C2"): 3, ("C1", "C1"): 3, ("C1", "C2"): 4, ("C2", "C2"): 5}


def mitm_cost(t, R, limit):
    plan = mitm(t, R, limit)
    if plan is None:
        return None
    if plan[0] == "C1":
        return 1, plan
    if plan[0] == "C2":
        return 2, plan
    return JOIN_COST[(plan[1][0], plan[2][0])], plan


def emit_plan(st, plan):
    if plan[0] in ("C1", "C2"):
        kind, idx, c1, c2, Rv = plan
        node = (kind, idx)
    else:
        _, na, nb, form, c1, c2, Rv = plan
        node = ("J", na, nb, form)
    leaves = set()
    collect_leaves(node, c1, c2, Rv, leaves)
    busy = {st.reg_of(v) for v in leaves}
    emit_node(st, node, c1, c2, Rv, busy)


def collect_leaves(node, c1, c2, Rv, out):
    kind = node[0]
    if kind == "R":
        out.add(int(Rv[node[1]]))
    elif kind == "C1":
        i = node[1]
        out.add(int(Rv[c1["a"][i]])); out.add(int(Rv[c1["b"][i]]))
    elif kind == "C2":
        i = node[1]
        collect_leaves(("C1", int(c2["a"][i])), c1, c2, Rv, out)
        out.add(int(Rv[c2["b"][i]]))
    else:
        collect_leaves(node[1], c1, c2, Rv, out)
        collect_leaves(node[2], c1, c2, Rv, out)


def emit_node(st, node, c1, c2, Rv, busy):
    kind = node[0]
    if kind == "R":
        return st.reg_of(int(Rv[node[1]]))
    if kind == "C1":
        i = node[1]
        x = st.reg_of(int(Rv[c1["a"][i]]))
        y = st.reg_of(int(Rv[c1["b"][i]]))
        return st.emit(OPCH[c1["op"][i]], x, y, busy)
    if kind == "C2":
        i = node[1]
        x = emit_node(st, ("C1", int(c2["a"][i])), c1, c2, Rv, busy)
        y = st.reg_of(int(Rv[c2["b"][i]]))
        if c2["side"][i] == 1:
            x, y = y, x
        return st.emit(OPCH[c2["op"][i]], x, y, busy)
    _, na, nb, form = node
    a = emit_node(st, na, c1, c2, Rv, busy)
    b = emit_node(st, nb, c1, c2, Rv, busy)
    op, first = {"a+b": ("+", 0), "a-b": ("-", 0), "b-a": ("-", 1), "a*b": ("*", 0), "a/b": ("/", 0), "b/a": ("/", 1)}[form]
    if first:
        a, b = b, a
    return st.emit(op, a, b, busy)


def forward_table(Rv, c1, c2):
    """Every cheaply buildable value: registers (0), C1 (1), C2 (2). Sorted, unique, min cost."""
    v = np.concatenate([Rv, c1["v"], c2["v"]])
    cost = np.concatenate([np.zeros(len(Rv), np.int64), np.ones(len(c1["v"]), np.int64), np.full(len(c2["v"]), 2)])
    kind = np.concatenate([np.zeros(len(Rv), np.int64), np.ones(len(c1["v"]), np.int64), np.full(len(c2["v"]), 2)])
    idx = np.concatenate([np.arange(len(Rv)), np.arange(len(c1["v"])), np.arange(len(c2["v"]))])
    order = np.lexsort((cost, v))
    v, cost, kind, idx = v[order], cost[order], kind[order], idx[order]
    keep = np.ones(len(v), bool)
    keep[1:] = v[1:] != v[:-1]
    return {"v": v[keep], "c": cost[keep], "kind": kind[keep], "idx": idx[keep]}


EX_DEPTH = 2
KINDS = ("R", "C1", "C2")
F_ADD, F_RSUB, F_MUL, F_MULADD, F_MULSUB = range(5)


def bsearch(t, Rv, c1, F, limit, width, bits_per_op):
    """Backward beam from t; operands are registers or C1 values; stops on any value in F."""
    Ov = np.concatenate([Rv, c1["v"]])
    Oc = np.concatenate([np.zeros(len(Rv), np.int64), np.ones(len(c1["v"]), np.int64)])
    Fv, Fc = F["v"], F["c"]
    history = []  # (parent, form, o_idx, e_fidx)
    U = np.array([t], np.int64)
    Uc = np.array([0], np.int64)
    Uid = np.array([-1], np.int64)
    best = None  # (total, parent_id, form, o_idx, e_fidx, p_fidx)
    for _ in range(20):
        if len(U) == 0:
            break
        u = U[:, None]
        o = Ov[None, :]
        oc = Oc[None, :]
        base = Uc[:, None] + 1 + oc
        cands = []
        # u = p + o
        m = o < u
        cands.append((np.where(m, u - o, 0), base, m, F_ADD, None))
        # u = o - p
        m = o > u
        cands.append((np.where(m, o - u, 0), base, m, F_RSUB, None))
        # u = p * o  /  u = p*o + e  /  u = p*o - e
        osafe = np.where(o > 1, o, 1)
        q, rem = np.divmod(u, osafe)
        big = o > 1
        m = big & (rem == 0) & (q > 0)
        cands.append((q, base, m, F_MUL, None))
        pos, hit = lookup(Fv, rem)
        m = big & (rem > 0) & hit & (q > 0)
        cands.append((q, base + 1 + Fc[pos], m, F_MULADD, pos))
        e = osafe - rem
        pos2, hit2 = lookup(Fv, e)
        m = big & (rem > 0) & hit2 & (u + e <= limit)
        cands.append((q + 1, base + 1 + Fc[pos2], m, F_MULSUB, pos2))

        Pv, Pc, Pparent, Pform, Po, Pe = [], [], [], [], [], []
        rows = np.arange(len(U))[:, None]
        cols = np.arange(len(Ov))[None, :]
        for pv, pc, m, form, epos in cands:
            r, c = np.nonzero(m)
            if len(r) == 0:
                continue
            Pv.append(pv[r, c]); Pc.append(pc[r, c]); Pparent.append(Uid[r]); Pform.append(np.full(len(r), form))
            Po.append(c); Pe.append(epos[r, c] if epos is not None else np.full(len(r), -1))
        if not Pv:
            break
        Pv = np.concatenate(Pv); Pc = np.concatenate(Pc); Pparent = np.concatenate(Pparent)
        Pform = np.concatenate(Pform); Po = np.concatenate(Po); Pe = np.concatenate(Pe)
        # terminal check
        pos, hit = lookup(Fv, Pv)
        tot = Pc + Fc[pos]
        h = np.nonzero(hit)[0]
        if len(h):
            k = h[np.argmin(tot[h])]
            if best is None or tot[k] < best[0]:
                best = (int(tot[k]), int(Pparent[k]), int(Pform[k]), int(Po[k]), int(Pe[k]), int(pos[k]))
        # prune
        score = Pc + np.log2(np.maximum(Pv, 1).astype(np.float64)) / bits_per_op
        if best is not None:
            alive = (score < best[0]) & ~hit
        else:
            alive = ~hit
        idx = np.nonzero(alive)[0]
        if len(idx) == 0:
            break
        idx = idx[np.argsort(score[idx], kind="stable")][: width * 8]
        _, first = np.unique(Pv[idx], return_index=True)
        idx = idx[np.sort(first)][:width]
        newid = []
        for k in idx:
            history.append((int(Pparent[k]), int(Pform[k]), int(Po[k]), int(Pe[k])))
            newid.append(len(history) - 1)
        U, Uc, Uid = Pv[idx], Pc[idx], np.array(newid, np.int64)
    if best is None:
        return None
    total, parent, form, o_idx, e_f, p_f = best
    moves = [(form, o_idx, e_f)]
    while parent != -1:
        parent, form, o_idx, e_f = history[parent]
        moves.append((form, o_idx, e_f))
    # moves[0] is applied first going forward (closest to the terminal value)
    return total, p_f, moves


B_SUBO, B_OSUB, B_ADDO, B_DIVO, B_MULO, B_ODIV = range(6)


def back_layer(U, Rv, limit):
    """All one-op predecessors p of each u in U using register operands.

    Returns (P, parent_index, form, o_index), deduplicated by value."""
    u = U[:, None]
    o = Rv[None, :]
    out = []
    m = o < u
    out.append((u - o, m, B_SUBO))
    m = o > u
    out.append((o - u, m, B_OSUB))
    m = o <= limit - u
    out.append((u + o, m, B_ADDO))
    osafe = np.where(o > 1, o, 1)
    q, r = np.divmod(u, osafe)
    out.append((q, (o > 1) & (r == 0), B_DIVO))
    fl = u.astype(np.float64) * o.astype(np.float64)
    ok = (fl <= limit * 1.0001) & (o > 1)
    prod = np.where(ok, u, 0) * np.where(ok, o, 0)
    out.append((prod, ok & (prod <= limit), B_MULO))
    usafe = np.where(u > 1, u, 1)
    q2, r2 = np.divmod(o, usafe)
    out.append((q2, (u > 1) & (r2 == 0) & (q2 > 0), B_ODIV))
    P, par, form, oi = [], [], [], []
    for v, m, f in out:
        a, b = np.nonzero(m)
        P.append(v[a, b]); par.append(a); form.append(np.full(len(a), f)); oi.append(b)
    P = np.concatenate(P); par = np.concatenate(par); form = np.concatenate(form); oi = np.concatenate(oi)
    _, first = np.unique(P, return_index=True)
    return P[first], par[first], form[first], oi[first]


def exhaustive(t, Rv, F, limit, max_cost=5, depth=3):
    """Min-cost plan of the form F-value followed by `k` register ops, k <= depth."""
    Fv, Fc = F["v"], F["c"]
    layers = []
    U = np.array([t], np.int64)
    best = None
    for k in range(1, depth + 1):
        if best is not None and best[0] <= k:
            break
        P, par, form, oi = back_layer(U, Rv, limit)
        layers.append((par, form, oi))
        pos, hit = lookup(Fv, P)
        h = np.nonzero(hit)[0]
        if len(h):
            tot = k + Fc[pos[h]]
            j = h[np.argmin(tot)]
            if (best is None or k + Fc[pos[j]] < best[0]) and k + Fc[pos[j]] <= max_cost:
                best = (int(k + Fc[pos[j]]), k, int(j), int(pos[j]))
        U = P
        if len(U) > 6_000_000:
            break
    if best is None:
        return None
    total, k, j, fpos = best
    moves = []
    for lvl in range(k - 1, -1, -1):
        par, form, oi = layers[lvl]
        moves.append((int(form[j]), int(oi[j])))
        j = int(par[j])
    return total, fpos, moves  # moves[0] applied first going forward


def emit_exhaustive(st, plan, Rv, c1, c2, F):
    total, fpos, moves = plan
    leaves = set()
    collect_leaves(fnode(F, fpos), c1, c2, Rv, leaves)
    for _, oi in moves:
        leaves.add(int(Rv[oi]))
    busy = {st.reg_of(v) for v in leaves}
    x = emit_node(st, fnode(F, fpos), c1, c2, Rv, busy)
    for form, oi in moves:
        o = st.reg_of(int(Rv[oi]))
        if form == B_SUBO:
            x = st.emit("+", x, o, busy)
        elif form == B_OSUB:
            x = st.emit("-", o, x, busy)
        elif form == B_ADDO:
            x = st.emit("-", x, o, busy)
        elif form == B_DIVO:
            x = st.emit("*", x, o, busy)
        elif form == B_MULO:
            x = st.emit("/", x, o, busy)
        else:
            x = st.emit("/", o, x, busy)


def fnode(F, i):
    return (KINDS[F["kind"][i]], int(F["idx"][i]))


def onode(Rv, i):
    n = len(Rv)
    return ("R", i) if i < n else ("C1", i - n)


def emit_backward(st, plan, Rv, c1, c2, F):
    total, p_f, moves = plan
    nodes = [fnode(F, p_f)]
    for form, o_idx, e_f in moves:
        nodes.append(onode(Rv, o_idx))
        if e_f >= 0:
            nodes.append(fnode(F, e_f))
    leaves = set()
    for nd in nodes:
        collect_leaves(nd, c1, c2, Rv, leaves)
    busy = {st.reg_of(v) for v in leaves}
    n0 = len(st.prog)
    x = emit_node(st, fnode(F, p_f), c1, c2, Rv, busy)
    for form, o_idx, e_f in moves:
        o = emit_node(st, onode(Rv, o_idx), c1, c2, Rv, busy)
        if form == F_ADD:
            x = st.emit("+", x, o, busy)
        elif form == F_RSUB:
            x = st.emit("-", o, x, busy)
        else:
            x = st.emit("*", x, o, busy)
            if form != F_MUL:
                e = emit_node(st, fnode(F, e_f), c1, c2, Rv, busy)
                x = st.emit("+" if form == F_MULADD else "-", x, e, busy)
    return len(st.prog) - n0


def emit_chain(st, t, R, limit):
    cost, start, chain = beam_search(t, R, limit, 24)
    leaves = {start} | {operand for _, _, operand in chain}
    busy = {st.reg_of(v) for v in leaves}
    cur = st.reg_of(start)
    for op, kind, operand in chain:
        src = st.reg_of(operand)
        cur = st.emit(op, cur, src, busy) if kind == "r" else st.emit(op, src, cur, busy)


def solve_one(args):
    pid, puzzle = args
    best = None
    for pin in (6, 12):
        try:
            prog = solve(puzzle, pin)
        except (AssertionError, KeyError, TypeError) as e:
            continue
        err = run(puzzle, prog)
        if err is None and (best is None or len(prog) < len(best)):
            best = prog
    return pid, best


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--puzzles", default="data/puzzles.csv")
    ap.add_argument("--out", default="submission2.csv")
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    puzzles = load_puzzles(a.puzzles)
    ids = sorted(puzzles)[: a.limit or None]
    with Pool() as pool:
        results = dict(pool.imap_unordered(solve_one, [(i, puzzles[i]) for i in ids]))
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
