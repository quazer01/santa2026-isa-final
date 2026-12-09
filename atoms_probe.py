"""Probe for hidden atoms: large gcd(t1 - e1, t2 - e2) over small offsets e."""
import csv, json, math, sys
from collections import Counter
rows = {r["id"]: r for r in csv.DictReader(open("data/practice_puzzles.csv"))}
E = int(sys.argv[2]) if len(sys.argv) > 2 else 40
for pid in sys.argv[1].split(","):
    r = rows[pid]
    T = json.loads(r["targets"]); S = json.loads(r["starting_values"])
    cnt = Counter()
    for i in range(len(T)):
        for j in range(i):
            best = 0
            for e1 in range(-E, E + 1):
                a = T[i] - e1
                for e2 in range(-E, E + 1):
                    g = math.gcd(a, T[j] - e2)
                    if g > best: best = g
            if best > 10**4:
                cnt[best] += 1
    print(pid, r["family"], S, "limit", r["value_limit"])
    print("  most common big gcds:", cnt.most_common(8))
