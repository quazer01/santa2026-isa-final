"""Score solver2 settings on a practice sample: py -3.13 tune.py"""
import sys, time
from multiprocessing import Pool
import solver2
from validate import load_puzzles, run

P = load_puzzles("data/practice_puzzles.csv")
IDS = sorted(P)[::8]


def job(a):
    pid, kw = a
    depth = kw.pop("depth", 3)
    solver2.EX_DEPTH = depth
    prog = solver2.solve(P[pid], **kw)
    assert run(P[pid], prog) is None
    return len(prog)


if __name__ == "__main__":
    import json
    variants = [json.loads(a) for a in sys.argv[1:]] or [
        dict(depth=3, width=32, bits_per_op=8.0),
        dict(depth=2, width=32, bits_per_op=8.0),
        dict(depth=2, width=32, bits_per_op=6.0),
        dict(depth=2, width=32, bits_per_op=11.0),
        dict(depth=2, width=96, bits_per_op=8.0),
        dict(depth=2, width=32, bits_per_op=8.0, pin_digits=6),
    ]
    with Pool() as pool:
        for v in variants:
            t0 = time.time()
            total = sum(pool.map(job, [(i, dict(v)) for i in IDS]))
            print(v, total, "%.0fs" % (time.time() - t0), flush=True)
