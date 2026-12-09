"""Find large prime factors shared by (t - e) across a puzzle's targets."""
import csv, json, math, random, sys
from collections import Counter, defaultdict


def is_prime(n):
    if n < 2: return False
    for p in (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37):
        if n % p == 0: return n == p
    d, s = n - 1, 0
    while d % 2 == 0: d //= 2; s += 1
    for a in (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37):
        x = pow(a, d, n)
        if x in (1, n - 1): continue
        for _ in range(s - 1):
            x = x * x % n
            if x == n - 1: break
        else: return False
    return True


def rho(n):
    if n % 2 == 0: return 2
    while True:
        c = random.randrange(1, n); f = lambda x: (x * x + c) % n
        x = y = random.randrange(2, n); d = 1
        while d == 1:
            x = f(x); y = f(f(y)); d = math.gcd(abs(x - y), n)
        if d != n: return d


def factor(n, out):
    if n == 1: return
    if is_prime(n): out.append(n); return
    for p in range(2, 1000):
        if n % p == 0:
            out.append(p); factor(n // p, out); return
    d = rho(n); factor(d, out); factor(n // d, out)


path, ids, E = sys.argv[1], sys.argv[2].split(","), int(sys.argv[3])
rows = {r["id"]: r for r in csv.DictReader(open(path))}
for pid in ids:
    r = rows[pid]; T = json.loads(r["targets"])
    occ = defaultdict(set)
    for ti, t in enumerate(T):
        for e in range(-E, E + 1):
            if t - e <= 1: continue
            fs = []; factor(t - e, fs)
            for p in set(fs):
                if p > 1000: occ[p].add(ti)
    rec = sorted(((len(v), p) for p, v in occ.items() if len(v) >= 3), reverse=True)[:10]
    print(pid, r.get("family", ""), json.loads(r["starting_values"]), "| recurring primes >1000 (count, p):", rec)
