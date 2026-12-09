"""Keep the shortest valid program per puzzle across submissions.

Usage: python merge.py out.csv sub1.csv sub2.csv ...
"""
import csv
import json
import sys

from validate import load_puzzles, run

puzzles = load_puzzles("data/puzzles.csv")
best = {}
for path in sys.argv[2:]:
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            prog = json.loads(row["program"])
            pid = row["id"]
            if run(puzzles[pid], prog) is None and (pid not in best or len(prog) < len(best[pid])):
                best[pid] = prog
with open(sys.argv[1], "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["id", "program"])
    for pid in sorted(puzzles):
        w.writerow([pid, json.dumps(best[pid], separators=(",", ":"))])
print("total", sum(len(p) for p in best.values()))
