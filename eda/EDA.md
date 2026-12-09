# Santa 2026: EDA of the 1,000 scored puzzles

Code: `eda/features.py` (features and lengths) and `eda/analyze.py` (classifier, clusters, assigned-puzzle profile). Output: `eda/scored_annotated.csv`, `eda/families.png`.
Every length below is a program replayed by `validate.py`. "Our best" is `runs/best.csv`, which scores **177,150** in total.

## 1. What the puzzles look like
- All 1,000 puzzles have 48 registers and 1 to 8 starting values. 931 of them have 28 to 32 targets; the rest have 4 to 14.
- The sum of lower bounds (targets not already among the start values) is **26,898**. Our programs use about 6.6 operations per target on average.

## 2. Families
- The 200 practice puzzles come labelled with a family. A random forest on 11 features learns those labels with **0.905 ± 0.043** 5-fold accuracy.
  - The features include: how smooth the targets are, how smooth they are within ±3, how spread out they are, how many target pairs nearly coincide, how many targets a start value divides, the smallest and largest target, and the limit.
- Predicted families on the scored set:

| Family | Count | Signature | Ops/target (ours) | Share of our score |
|---|---|---|---|---|
| shared | 295 | near-duplicate target pairs, targets divisible by start values | 5.7 | 26.9% |
| independent | 244 | random targets within one order of magnitude, large start values | 8.4 | 33.1% |
| multiplicative | 224 | targets smooth or nearly smooth, spread over about 7 orders of magnitude | 4.3 | 14.9% |
| mixed | 220 | spread-out targets, low smoothness | 7.3 | 25.0% |
| tiny | 17 | 1 to 4 targets | 3.0 | 0.1% |

- K-means with 5 clusters on the same features groups the puzzles in a similar way without being given the labels:
  - Cluster 0 is entirely independent (222 puzzles).
  - Cluster 4 is mostly multiplicative (193 of 313).
  - Cluster 1 is shared plus mixed.
- What makes a puzzle long (Spearman correlation with ops/target):
  - near-smoothness −0.95 and smoothness −0.91: smooth targets are cheap;
  - log10 of the smallest target +0.92 and of the limit +0.74: bigger numbers cost more.

  Smoothness and size together explain almost all of the length. A cross-validated regressor on the features predicts our length with R² = 0.98.

## 3. What goes with improvement
I don't have the public notebooks' history yet. As a stand-in, I measured how much our own solver generations improved each puzzle (baseline → solver2 → best):
- **Gains are largest on puzzles with big targets**, with the 16 to 20 digit independent puzzles first (−8.9 ops from solver2 to best). Smooth multiplicative puzzles gain least (−1.9).
- Relative gain goes up with start-value divisibility (+0.37) and near-coinciding targets (+0.33), and down with the size of the largest start value (−0.55). Shared structure is where a better search still pays off.

**Checked against public notebooks.** I downloaded the outputs of four top public notebooks with the Kaggle CLI and replayed each one with `validate.py`. All four are valid and score what their titles say:

| Notebook (author/slug) | Last run (UTC, Dec) | Score |
|---|---|---|
| jinusun/santa-2026-lb-124-954-register-wall-atlas | 8, 22:35 | 124,954 |
| bytetraveller/santa-2026-124948-verified-frontier | 9, 00:09 | 124,948 |
| ozertuu/santa-2026-sota-portfolio-lb-124-944 | 9, 01:53 | 124,944 |
| goodpjw2008/santa-2026-deep-rebuild-annealing-lb-124-932 | 9, 06:08 (13:08 local) | 124,932 |

- From the 22:35 version to the 06:08 version, **17 puzzles got shorter, saving 22 operations in total.**
- **8 of those 17 are independent puzzles with a limit of about 10¹².** That group is 88 of the 1,000 puzzles: 9.1% of it improved, against 1.0% (9 of 912) of all other puzzles. So the public frontier is still moving mainly in that group, which matches the guess in section 4.
- Two assigned puzzles improved in that window: scored_0234 (173 → 171) and scored_0248 (164 → 162).
- No single feature predicts which puzzle changed (every |Spearman| ≤ 0.10). The signal is the subgroup, not any one feature on its own.
- **Our own solver never beats the public frontier**: 0 of 1,000 puzzles, 177,150 against 124,932. So the exam work starts from the public programs.

## 4. The assigned 20: picked at random or expected to improve?
- **The assigned set is not a random sample.**
  - 12 of 20 are independent, against 24.4% of all puzzles. The chance of that by luck is 7.4 × 10⁻⁴.
  - 11 of the 20 come from one small subgroup: **independent puzzles with a limit of about 10¹²** (11 < log10 limit ≤ 12.7). That group holds 88 of the 1,000 puzzles.
- Why that group should improve: random 12-digit targets are small enough that a dense meet-in-the-middle table (or a deeper exhaustive search) can reach many of them in 5 to 6 operations. We currently spend about 7.1.
- The other 9 match the overall family mix: shared, multiplicative, and one 15-digit independent puzzle. My guess is that those were drawn at random.

## 5. Five extra puzzles
Choice rule: independent puzzles with a limit of about 10¹² that improved in the public notebooks today, because the frontier is still moving there. Plus one puzzle small enough to search exhaustively.

| Puzzle | Family | Lower bound | Public at 1:00 pm | Why |
|---|---|---|---|---|
| scored_0412 | independent, about 10¹² | 30 | 162 | improved 163 → 162 today |
| scored_0322 | independent, about 10¹² | 30 | 161 | improved 163 → 161 today |
| scored_0232 | independent, about 10¹² | 28 | 149 | improved 150 → 149 today |
| scored_0836 | independent, about 10¹² | 32 | 172 | improved 173 → 172 today |
| scored_0387 | tiny-like (limit 260,038) | 8 | 23 | small enough for exhaustive search to prove the optimum |

My first choice was different: the puzzles where our solver did worst compared with similar ones (scored_0714, scored_0185, scored_0140). Comparing with the public notebooks showed that this rule only measured our solver's weaknesses. The public programs for those puzzles are already 135, 125 and 148, so I dropped them.

## 6. Hand-in table (to be filled during the exam)
- R0 is 124,933. goodpjw2008's 124,932 version came out at 06:08 UTC (13:08), just after 1:00 pm. "Public at 1:00 pm" uses its lengths, except where notebooks run before 1:00 pm had a longer program; those rows show a range (171–173 etc.), because the exact 1:00 pm version cannot be downloaded.
- "Start" is the shortest length in any notebook, including goodpjw2008's run at 06:08 UTC.
- "Expected" means an independent puzzle with a limit of about 10¹².

| Puzzle | Random or expected to improve? | Public length at 1:00 pm | Lower bound | Start | Your best length | Method and notes |
|---|---|---|---|---|---|---|
| scored_0040 | expected | 164 | 31 | 164 | TBD | |
| scored_0098 | expected | 175 | 32 | 175 | TBD | |
| scored_0108 | expected | 173 | 32 | 173 | TBD | |
| scored_0154 | random (shared) | 145 | 30 | 145 | TBD | |
| scored_0234 | expected (improved publicly today) | 171–173 | 32 | 171 | TBD | |
| scored_0248 | expected (improved publicly today) | 162 | 31 | 162 | TBD | |
| scored_0260 | random (multiplicative) | 81 | 32 | 81 | TBD | |
| scored_0261 | expected | 159 | 30 | 159 | TBD | |
| scored_0315 | random (15-digit independent) | 209 | 32 | 209 | TBD | |
| scored_0323 | random (shared) | 115 | 32 | 115 | TBD | |
| scored_0410 | expected | 170 | 31 | 170 | TBD | |
| scored_0434 | random (multiplicative) | 96 | 29 | 96 | TBD | |
| scored_0489 | random (shared) | 132 | 29 | 132 | TBD | |
| scored_0503 | random (multiplicative) | 76 | 28 | 76 | TBD | |
| scored_0544 | expected | 162 | 30 | 162 | TBD | |
| scored_0576 | expected | 153 | 28 | 153 | TBD | |
| scored_0585 | expected | 166 | 31 | 166 | TBD | |
| scored_0713 | random (multiplicative) | 90 | 30 | 90 | TBD | |
| scored_0765 | expected | 171 | 32 | 171 | TBD | |
| scored_0863 | random (small shared) | 30 | 11 | 30 | TBD | |
| scored_0412 | chosen | 162 | 30 | 162 | TBD | |
| scored_0322 | chosen | 161–163 | 30 | 161 | TBD | |
| scored_0232 | chosen | 149–150 | 28 | 149 | TBD | |
| scored_0836 | chosen | 172 | 32 | 172 | TBD | |
| scored_0387 | chosen | 23 | 8 | 23 | TBD | |
