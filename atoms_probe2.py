"""Score candidate atoms: how many targets t have (t - e) % a == 0 for |e| <= E, vs chance."""
import csv, json, math, sys
rows = {r["id"]: r for r in csv.DictReader(open(sys.argv[3] if len(sys.argv) > 3 else "data/practice_puzzles.csv"))}
E = int(sys.argv[2])


def divisors_over(n, lo):
    out = set()
    i = 1
    while i * i <= n and i <= 10**6:
        if n % i == 0:
            for d in (i, n // i):
                if d >= lo:
                    out.add(d)
        i += 1
    return out


for pid in sys.argv[1].split(","):
    r = rows[pid]
    T = json.loads(r["targets"])
    cands = set()
    for i in range(len(T)):
        for j in range(i):
            for e1 in range(-E, E + 1):
                for e2 in range(-E, E + 1):
                    g = math.gcd(T[i] - e1, T[j] - e2)
                    if g > 200:
                        cands.add(g)
    scored = []
    for a in cands:
        hits = sum(1 for t in T if any((t - e) % a == 0 for e in range(-E, E + 1)))
        exp = len(T) * min(1, (2 * E + 1) / a)
        scored.append((hits - exp, hits, a))
    scored.sort(reverse=True)
    print(pid, r.get("family"), "targets", len(T), "top atoms:", [(a, h, round(x, 1)) for x, h, a in scored[:6]])
