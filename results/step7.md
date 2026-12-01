# Step 7: documents and skills

**The new tools didn't improve the score. Setups A, B, and D passed 2 of 4 tasks, and
C passed 1 of 4. None of the five passing runs in B to D used the new tools.** All 16
runs finished without a system problem, and the totals match the saved runs.

Setup A has `run_on_board` and `submit`. B adds `search_docs`, C adds `load_skill`, and
D has all four tools.

| Setup | Recovery | Task 1 | Task 2 | Task 3 | Task 4 | Passed | First submission | Repairs |
|---|---|---|---|---|---|---|---|---|
| A | on | failed | passed | failed | passed | 2 of 4 | 2 | 0 |
| B | on | passed | failed | failed | passed | 2 of 4 | 2 | 0 |
| C | on | failed | failed | failed | passed | 1 of 4 | 1 | 0 |
| D | on | failed | passed | failed | passed | 2 of 4 | 2 | 0 |

| Setup | Tool requests | Board runs | Submissions | Searches | Skills loaded | 7B time |
|---|---|---|---|---|---|---|
| A | 36 | 7 | 2 | 0 | 0 | 220 s |
| B | 35 | 5 | 2 | 22 | 0 | 115 s |
| C | 43 | 10 | 6 | 0 | 15 | 153 s |
| D | 32 | 12 | 7 | 6 | 6 | 129 s |

## How 7B used the new tools

- **Passing runs:** in B to D, each used `run_on_board` once and `submit` once. 7B
  didn't search or load a skill. B passed task 1 without searching, so the documents
  didn't cause that pass. The only planned difference from A was the list of tools in
  the prompt.
- **Same requests:** 23 of the 28 searches and 16 of the 21 skill requests were exact
  copies of earlier requests in the same run.
- **B, task 2:** the first search returned an example with `import time`, which the
  program needed. 7B kept sending its code without that line.
- **B, task 3:** 7B searched 15 times with only two different searches. It never sent
  any code.
- **C, tasks 1 and 2, and D, task 1:** `gpio-timing` says to check for a missing import.
  In D, 7B's search also returned an example with `import machine`. 7B still didn't
  add the missing import.
- **C and D, task 3:** 7B loaded `gpio-timing` before writing code. Its first program
  ran without an error, and 7B submitted it. In A, the code stopped with errors, and in
  B, 7B never sent code. But the blinks in C and D weren't SOS, so all 5 submissions
  failed in each run.
  One run each can't prove that the skill helped.
- **D, task 3:** after its first submission failed, 7B swapped the short and long
  blinks. That was also wrong, and it repeated that program until it ran out of
  submissions. This wasn't a repair because the run didn't pass.

## What the recovery rules did

| Setup | Rule 1 | Rule 2 | Rule 3 (0.7) |
|---|---|---|---|
| A | 26 | 1 | 11 |
| B | 7 | 0 | 0 |
| C | 18 | 0 | 0 |
| D | 7 | 0 | 0 |

- **Rule 3 was never used in B to D.** It needs rule 1 or 2 to be used on two requests
  in a row. In B and C, 7B switched between a failed request and a search, skill, or
  board test that worked. D followed similar patterns. Each request that worked
  restarted the count.
- **Repeated searches and skill requests don't count as stuck.** Rule 1 only covers
  failed requests, and these requests worked. In B's task 3 run, no rule was ever used.
- Recovery didn't lead to a pass or a repair. We designed the rules before adding the
  new tools, and we didn't change them after seeing these results.

## Limits

- There was one run per task and setup, so **these results can't show which setup is
  best.** They aren't success rates.
- All runs used code version `5ab2d50`, LFX, and the real board. They used 7B with seed
  42, a 32,768-token context, a starting temperature of 0.2, and recovery on.
- Setup A made exactly the same requests as step 6B in all four tasks.
- We wrote the skills after seeing 7B leave out imports in steps 5 and 6B. These are
  development results, not proof.
- The search matches keywords. In a check before these runs, searching for
  `NameError name 'machine' isn't defined` didn't find an explanation of the error. We
  didn't change the search, documents, or skills after seeing the results.

## Evidence

`results/step7.json` has the details for each run.

| Setup | Task | Result | Saved run |
|---|---|---|---|
| A | 1 | failed | `runs/2026-12-01_031833_agent_task01_seed42` |
| A | 2 | passed | `runs/2026-12-01_031929_agent_task02_seed42` |
| A | 3 | failed | `runs/2026-12-01_031957_agent_task03_seed42` |
| A | 4 | passed | `runs/2026-12-01_032223_agent_task04_seed42` |
| B | 1 | passed | `runs/2026-12-01_032254_agent_task01_seed42` |
| B | 2 | failed | `runs/2026-12-01_032318_agent_task02_seed42` |
| B | 3 | failed | `runs/2026-12-01_032413_agent_task03_seed42` |
| B | 4 | passed | `runs/2026-12-01_032509_agent_task04_seed42` |
| C | 1 | failed | `runs/2026-12-01_032527_agent_task01_seed42` |
| C | 2 | failed | `runs/2026-12-01_032613_agent_task02_seed42` |
| C | 3 | failed | `runs/2026-12-01_032701_agent_task03_seed42` |
| C | 4 | passed | `runs/2026-12-01_032847_agent_task04_seed42` |
| D | 1 | failed | `runs/2026-12-01_032904_agent_task01_seed42` |
| D | 2 | passed | `runs/2026-12-01_032952_agent_task02_seed42` |
| D | 3 | failed | `runs/2026-12-01_033022_agent_task03_seed42` |
| D | 4 | passed | `runs/2026-12-01_033206_agent_task04_seed42` |
