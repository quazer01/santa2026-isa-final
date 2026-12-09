# Santa 2026 – The Elf Calculator

- `data/` – competition files (`kaggle competitions download -c santa-2026 -p data`).
- `validate.py` – replays programs under the official calculator rules and prints the score.
  `python validate.py submission.csv [data/puzzles.csv]`
- `solver.py` – baseline solver. `python solver.py --out submission.csv [--width 24] [--puzzles data/practice_puzzles.csv] [--limit N]`

## How the solver works

1. **Digit table:** build 1..K in free registers (`1 = s/s`, then `k = (k-1) + 1`).
2. **Per target (ascending):** backward search from the target. Each step undoes one instruction:
   divide by a register value, or `(v ∓ digit) / r` (two ops), or subtract or reverse-subtract any register value.
   Layers are ordered by cost, each keeps the `width` smallest values, and the search stops when it reaches a value already in a register.
3. **Kept targets:** recent targets rotate through a few slots, so later targets can build on them (helps the `shared` and `multiplicative` families).
4. Several (K, P) configs are tried per puzzle, and the shortest valid program is kept.

## solver2.py (run with `py -3.13`, needs numpy)

Registers stay full: each new value overwrites the least recently used register, except for pinned small numbers 1..k.
For each target:
1. Forward table: register values (cost 0), C1 = one op between registers (≈2.5k values, cost 1),
   C2 = C1 op register (≈110k values, cost 2).
2. Meet in the middle: the target as X op Y with X, Y from those tables (up to 5 ops), plus a 2-level exhaustive backward search.
3. Otherwise, a backward beam: undo `t = p+o`, `o−p`, `p·o`, `p·o ± e` (o = register or C1 value, e in the table), ranked by `cost + log2(p)/6`,
   until it reaches a value in the forward table.

Random 40-bit targets usually take 6–7 ops. A 5-op hit needs much denser tables than ~10⁵ values.
`tune.py` compares settings on 25 practice puzzles, and `merge.py out.csv a.csv b.csv` keeps the shortest program per puzzle.

Scores (local validator): sample submission 1,490,379 · baseline solver (width 24) 238,595 · solver2 181,430 (Kaggle confirmed both).

## IS&A final exam (9 Dec 2026)

- `eda/`: EDA of all 1,000 puzzles: features, family classifier (trained on practice labels), clusters, comparison with public notebooks. Report: `eda/EDA.md`.
- `setopt/SetOpt.java`: set-of-values local search (delete, 2→1, 1→1 plateau moves) with a 48-register scheduler, written during the exam.
  Build: `javac -d setopt setopt/SetOpt.java`; run: `java -cp setopt SetOpt data/puzzles.csv start.csv ids.txt seconds threads out.csv [seed]`.
- `runs/*.log`: logs of the exam runs.
- The starting programs come from public Kaggle notebooks: goodpjw2008 "Deep Rebuild Annealing" (124,932), ozertuu "SOTA Portfolio", bytetraveller "124948 Verified Frontier", jinusun "Register Wall Atlas". The set-of-values view is described in goodpjw2008's notebook; SetOpt is an independent implementation.
- The competition data is not included: download it with `kaggle competitions download -c santa-2026 -p data`.
