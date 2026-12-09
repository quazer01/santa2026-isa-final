# IS&A Final, Part Y: Santa 2026 (Option 1)

**Code:** https://github.com/quazer01/santa2026-isa-final. Commit `20e441e815390860de3866af00ed0a9e3e243e67`. It contains `eda/` (EDA), `setopt/SetOpt.java` (improver) and `validate.py`.
**R0 (best public notebook score at 1:00 pm):** 124,933. **My best leaderboard score during the exam:** 124,932 (submission 59587060, 9 Dec 06:38 UTC, Kaggle-scored 124,932): 1 below R0. <V2>

## 1. EDA (all 1,000 puzzles)
- **Families.** The 200 practice puzzles have family labels. A random forest on 11 hand-made features learns them with 0.905 ± 0.043 5-fold accuracy.
  - Main features: how smooth the targets are, near-coinciding target pairs, spread of the targets, size of the start values.
  - Predicted families on the scored set: shared 295, independent 244, multiplicative 224, mixed 220, tiny 17.
  - K-means on the same features, without the labels, finds similar groups. Independent and multiplicative puzzles separate cleanly; shared and mixed puzzles overlap.
- **What makes a program long.** Smoothness of the targets (Spearman −0.95 with ops per target) and their size (+0.92). A cross-validated regressor predicts length with R² = 0.98.
- **Recent public improvements.** I replayed four top public notebooks, run from 8 Dec 22:35 to 9 Dec 06:08 UTC (124,954 → 124,932).
  - 17 puzzles got shorter. 8 of them are **independent puzzles with a limit of about 10¹²**, a group of only 88 puzzles: 9.1% of the group improved, against 1.0% of all other puzzles.
- **The assigned set.**
  - 12 of the 20 assigned puzzles are independent, against 24% of all puzzles (p = 7.4 × 10⁻⁴).
  - 11 of the 20 come from the ~10¹² independent group, where the public frontier is still moving. I marked those 11 "expected to improve".
  - The other 9 follow the overall family mix, so I marked them "random".
- **5 extra puzzles.**
  - Four ~10¹² independent puzzles that improved publicly today: 0412, 0322, 0232, 0836.
  - One small puzzle, 0387 (limit 260,038), where a wide search is cheap.

## 2. Approach
1. **Start:** the shortest valid program per puzzle across four public notebooks, each replayed by my own referee (`validate.py`). That gives 124,932. Credit: goodpjw2008 "Deep Rebuild Annealing" (124,932), ozertuu "SOTA Portfolio" (124,944), bytetraveller "124948 Verified Frontier", jinusun "Register Wall Atlas" (124,954); after 1:00 pm also boruikang "Live Intel & Frontier", viktorbarbarich "search animated in 3blue1brown style" (both re-run to 124,931) and goodpjw2008's 124,930 version; and every author those notebooks merge.
2. **Improver (`setopt/SetOpt.java`, written during the exam).**
   - It treats a program as the *set of values* it computes. This view is described in goodpjw2008's notebook. I read its text and its short Python helper cells, but not its search engine (`triwalk.cpp`, which is in a separate dataset), and I did not run any of their code. SetOpt is my own implementation.
   - Moves:
     - **delete:** drop a value if the rest can still be made from the starts;
     - **2 → 1:** drop two values and add one new value that repairs everything they broke;
     - **1 → 1:** a sideways move, to walk among programs of the same length.
   - A list scheduler with a 48-register allocator turns each candidate set back into a program. Every result is replayed under the official rules.
3. **Runs:** 3 min per puzzle on the 25 tracked puzzles, then 2 min on each of the other 73 ~10¹² independent puzzles, on 12 threads.
4. **Outcome:** 98 puzzles searched (about 21 min on 12 threads). **0 shorter programs found.** On 4 puzzles (scored_0098, scored_0836 and two of the 73) my scheduler could not rebuild the public program within 48 registers, so no search ran. My interpretation (not proven): the public programs are already at a local optimum for these simple moves, which fits goodpjw2008's report that converged programs yield about 3 instructions per hour on 20 cores. Logs: `runs/setopt_25.log`, `runs/setopt_i12.log`.

## 3. Results table
| Puzzle | Random or expected to improve? | Public length at 1:00 pm | Lower bound | Your best length | Method and notes |
|---|---|---|---|---|---|
| scored_0040 | expected | 164 | 31 | 164 | public merge (goodpjw2008 frontier); SetOpt 3 min: 41 valid rebuilt sets, 40 sideways moves, no shorter set found |
| scored_0098 | expected | 175 | 32 | 175 | public merge; SetOpt (3 min) could not rebuild this program within 48 registers, so no search ran |
| scored_0108 | expected | 173 | 32 | 173 | public merge (goodpjw2008 frontier); SetOpt 3 min: 41 valid rebuilt sets, 40 sideways moves, no shorter set found |
| scored_0154 | random (shared) | 145 | 30 | 145 | public merge (goodpjw2008 frontier); SetOpt 3 min: 54 valid rebuilt sets, 53 sideways moves, no shorter set found |
| scored_0234 | expected (improved publicly today) | 171–173* | 32 | 171 | public merge (goodpjw2008 frontier); SetOpt 3 min: 40 valid rebuilt sets, 39 sideways moves, no shorter set found; *notebooks run before 1:00 pm had the higher value, goodpjw2008's 13:08 version the lower one |
| scored_0248 | expected (improved publicly today) | 162 | 31 | 162 | public merge (goodpjw2008 frontier); SetOpt 3 min: 43 valid rebuilt sets, 42 sideways moves, no shorter set found |
| scored_0260 | random (multiplicative) | 81 | 32 | 81 | public merge (goodpjw2008 frontier); SetOpt 3 min: 182 valid rebuilt sets, 181 sideways moves, no shorter set found |
| scored_0261 | expected | 159 | 30 | 159 | public merge (goodpjw2008 frontier); SetOpt 3 min: 45 valid rebuilt sets, 44 sideways moves, no shorter set found |
| scored_0315 | random (15-digit independent) | 209 | 32 | 209 | public merge (goodpjw2008 frontier); SetOpt 3 min: 24 valid rebuilt sets, 23 sideways moves, no shorter set found |
| scored_0323 | random (shared) | 115 | 32 | 115 | public merge (goodpjw2008 frontier); SetOpt 3 min: 51 valid rebuilt sets, 50 sideways moves, no shorter set found |
| scored_0410 | expected | 170 | 31 | 170 | public merge (goodpjw2008 frontier); SetOpt 3 min: 42 valid rebuilt sets, 41 sideways moves, no shorter set found |
| scored_0434 | random (multiplicative) | 96 | 29 | 96 | public merge (goodpjw2008 frontier); SetOpt 3 min: 110 valid rebuilt sets, 109 sideways moves, no shorter set found |
| scored_0489 | random (shared) | 132 | 29 | 132 | public merge (goodpjw2008 frontier); SetOpt 3 min: 55 valid rebuilt sets, 54 sideways moves, no shorter set found |
| scored_0503 | random (multiplicative) | 76 | 28 | 76 | public merge (goodpjw2008 frontier); SetOpt 3 min: 233 valid rebuilt sets, 232 sideways moves, no shorter set found |
| scored_0544 | expected | 162 | 30 | 162 | public merge (goodpjw2008 frontier); SetOpt 3 min: 51 valid rebuilt sets, 50 sideways moves, no shorter set found |
| scored_0576 | expected | 153 | 28 | 153 | public merge (goodpjw2008 frontier); SetOpt 3 min: 52 valid rebuilt sets, 51 sideways moves, no shorter set found |
| scored_0585 | expected | 166 | 31 | 166 | public merge (goodpjw2008 frontier); SetOpt 3 min: 49 valid rebuilt sets, 48 sideways moves, no shorter set found |
| scored_0713 | random (multiplicative) | 90 | 30 | 90 | public merge (goodpjw2008 frontier); SetOpt 3 min: 140 valid rebuilt sets, 139 sideways moves, no shorter set found |
| scored_0765 | expected | 171 | 32 | 170 | SetOpt 3 min on 171: no shorter set found. The public frontier then improved it to 170 after 1:00 pm (goodpjw2008, 124,930 version, 06:38 UTC); I merged that program. The "expected to improve" guess was right. |
| scored_0863 | random (small shared) | 30 | 11 | 30 | public merge (goodpjw2008 frontier); SetOpt 3 min: 1889 valid rebuilt sets, 1888 sideways moves, no shorter set found |
| scored_0412 | chosen | 162 | 30 | 162 | public merge (goodpjw2008 frontier); SetOpt 3 min: 58 valid rebuilt sets, 57 sideways moves, no shorter set found |
| scored_0322 | chosen | 161–163* | 30 | 161 | public merge (goodpjw2008 frontier); SetOpt 3 min: 50 valid rebuilt sets, 49 sideways moves, no shorter set found; *notebooks run before 1:00 pm had the higher value, goodpjw2008's 13:08 version the lower one |
| scored_0232 | chosen | 149–150* | 28 | 149 | public merge (goodpjw2008 frontier); SetOpt 3 min: 59 valid rebuilt sets, 58 sideways moves, no shorter set found; *notebooks run before 1:00 pm had the higher value, goodpjw2008's 13:08 version the lower one |
| scored_0836 | chosen | 172 | 32 | 172 | public merge; SetOpt (3 min) could not rebuild this program within 48 registers, so no search ran |
| scored_0387 | chosen | 23 | 8 | 23 | public merge (goodpjw2008 frontier); SetOpt 3 min: 3249 valid rebuilt sets, 3248 sideways moves, no shorter set found |

## 4. How I used agents
- I used Claude Code (Claude Team) as the main agent. It did the following, and I checked each result:
  - wrote the EDA scripts;
  - downloaded the public notebook outputs with the Kaggle CLI (I approved the download);
  - replayed every file with `validate.py`;
  - wrote and debugged the Java improver.
- The agent stopped itself from running a public notebook's C++ engine. It wrote its own implementation of the idea instead.
- A forked session checked how much of the score came from my prepared solvers. Answer: none; the frontier came entirely from public programs.

## 5. Reflection
### Three moments with my agents
1. **The agent picked the wrong extra puzzles, and the public data showed it.**
   - *What happened:* the agent chose my 5 extra puzzles by one rule: the puzzles where my own solver used far more operations than a model predicted from similar puzzles (0714, 0185, 0140).
   - *How it was noticed:* I then had it download and replay the top public notebooks. The public programs for those three puzzles were already 135, 125 and 148 instructions, against my 254, 226 and 202. The rule had measured my solver's weak spots, not where anyone could still improve.
   - *What I did next:* I replaced them with puzzles whose public length went down today (0412, 0322, 0232, 0836), plus 0387, which is small enough for a wide search. The report keeps the first choice and says why I dropped it.
   - *Lesson:* a choice is only as good as the data behind it. The agent was confident without the frontier data.
2. **The improver hung, and the agent's first fix was too broad.**
   - *What happened:* a 5-second test of the new Java improver was still running after 5 minutes.
   - *First fix:* the agent tried to kill every Java process on my machine. The permission check blocked that as too broad, so it stopped only its own task instead.
   - *How the bug was found:* a single-puzzle run timed out (exit code 124), and a stack trace showed the starting programs were being read as invalid. The CSV doubles its quote characters, so the parser had read no instructions at all. An exception also left the thread pool running, which is why the process never ended.
   - *What I did next:* after both fixes, every starting program replayed correctly.
   - *Lesson:* the guardrail caught an action I had not asked for. A timeout plus a stack trace found the bug faster than reading the code would have.
3. **I checked how much my own preparation actually contributed.**
   - *What I did:* when the merged submission reached 124,932, I forked the session and asked how much of that came from the solvers I wrote before the exam.
   - *Answer:* none. My best file scored 177,150, and it was not shorter than the public programs on any of the 1,000 puzzles.
   - *What happened next:* this, together with the improver's counters, set my expectations. The counters showed that 99.9% of move attempts failed because one new value could not repair every value it broke, never because the 48 registers ran out. The public frontier really is converged (its top author reports about 3 instructions saved per hour on 20 cores). So when my file beat R0 (124,933) by 1, I reported that the gain came from merging public programs, not from my own search.

### Next time
- **Download and replay the public frontier first, before preparing anything.**
- *Why:* I spent my preparation building a solver from scratch, and in the exam it contributed nothing, because the frontier was 42% shorter. All the remaining gains are in polishing programs that are already converged.
- *What that would change:* knowing this before the exam, I would have had the agents build and tune the improver (with the repair filter and a better plateau walk) ahead of time. Then the 90 exam minutes would have gone into long runs on the ~10¹² independent puzzles, where the public frontier is still moving.
