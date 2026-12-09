"""Dead-code elimination for Elf Calculator programs.

An instruction is kept if it is the first to produce some target, or if a kept
instruction later reads the register it wrote (before that register is overwritten).
Every rewritten program is replayed; if anything is off, the original is kept.

Usage: python dce.py in.csv out.csv [puzzles.csv]
"""
import csv
import json
import sys

from validate import load_puzzles, run


def simulate(puzzle, prog):
    regs = [None] * 48
    for k, v in enumerate(puzzle["start"]):
        regs[k] = v
    vals = []
    for op, i, j, d in prog:
        a, b = regs[i], regs[j]
        v = a + b if op == "+" else a - b if op == "-" else a * b if op == "*" else a // b
        regs[d] = v
        vals.append(v)
    return vals


def dce(puzzle, prog):
    vals = simulate(puzzle, prog)
    need = set(puzzle["targets"]) - set(puzzle["start"])
    root = [False] * len(prog)
    for k, v in enumerate(vals):
        if v in need:
            root[k] = True
            need.discard(v)
    live = set()
    keep = [False] * len(prog)
    for k in range(len(prog) - 1, -1, -1):
        op, i, j, d = prog[k]
        if root[k] or d in live:
            keep[k] = True
            live.discard(d)
            live.add(i)
            live.add(j)
    return [ins for ins, kp in zip(prog, keep) if kp]


def main():
    src, dst = sys.argv[1], sys.argv[2]
    puzzles = load_puzzles(sys.argv[3] if len(sys.argv) > 3 else "data/puzzles.csv")
    before = after = 0
    rows = []
    with open(src, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            prog = json.loads(row["program"])
            p = puzzles[row["id"]]
            new = prog
            while True:
                cand = dce(p, new)
                if len(cand) == len(new) or run(p, cand) is not None:
                    break
                new = cand
            before += len(prog)
            after += len(new)
            rows.append((row["id"], new))
    with open(dst, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "program"])
        for pid, prog in rows:
            w.writerow([pid, json.dumps(prog, separators=(",", ":"))])
    print(f"{before} -> {after}  (saved {before - after})")


if __name__ == "__main__":
    main()
