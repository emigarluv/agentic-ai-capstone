# Step 6B: stuck recovery

**The agent passed 2 of 4 tasks, the same as in step 5. Recovery didn't improve the
score or lead to a repair.** It used fewer board runs when 7B repeated itself. In task
3, 7B also sent requests that could run, which didn't happen in step 5.

| Task | Step 5, no recovery | Step 6B, recovery on |
|---|---|---|
| 1. Hello | Failed at 10 board runs | Failed at 15 tool requests. Used 1 board run |
| 2. Blink | Passed on submission 1 | Passed on submission 1. No rules were used |
| 3. SOS | Failed at 15 tool requests. All 15 replies were invalid | Failed at 15 tool requests. 14 replies were valid, and the code ran on the board twice |
| 4. Primes | Passed on submission 1 | Passed on submission 1. No rules were used |
| **Passed** | **2 of 4** | **2 of 4** |
| **Repairs** | 0 | 0 |

| Task | Tool requests, step 5 / 6B | Board runs, step 5 / 6B | 7B time, step 5 / 6B |
|---|---|---|---|
| 1. Hello | 10 / 15 | 10 / 1 | 35 s / 49 s |
| 2. Blink | 3 / 3 | 2 / 2 | 12 s / 11 s |
| 3. SOS | 15 / 15 | 0 / 2 | 609 s / 137 s |
| 4. Primes | 3 / 3 | 2 / 2 | 25 s / 22 s |

## What the rules did

| Rule | Times used | What happened |
|---|---|---|
| **1. Don't run a failed request again** | 26 (14 in task 1, 12 in task 3) | Saved 26 board runs. 7B kept sending the same request |
| **2. Leave a stuck reply out of the next prompt** | 1 (task 3) | The next reply was a valid request |
| **3. Use a temperature of 0.7 for one reply** | 11 (6 in task 1, 5 in task 3) | 7B repeated the same request all 11 times |

- **Unstuck:** once, after rule 2. This means a rule was used and 7B's next reply was a
  valid request that didn't repeat a failed one.
- **Recovered:** no runs. This means a rule was used and the run later passed.
- **Cut-off replies:** 14 in step 5 and 1 in step 6B, all in task 3.
- **Task 1:** every request had the same code, without `import machine`. The error said
  `name 'machine' isn't defined`, but 7B never fixed it.
- **Task 3:** 7B's first program didn't import `time`, and the error said
  `name 'time' isn't defined`. 7B then added `import time`, but after the code that
  needed it, so it got the same error. It repeated that program until the run ended.

## Limits

- Step 5 used Langflow and code version `60b1055`. Step 6B used LFX and code version
  `64f9cfb`. Recovery isn't the only difference, so we can't say it caused every change.
- There was one run per task. Both steps used 7B with seed 42, a 32,768-token context,
  and a starting temperature of 0.2.
- We designed the rules after seeing these tasks fail with this seed. These are
  development results, not proof.
- We didn't change the rules or the 0.7 temperature after seeing the results.

## Evidence

| Task | Step 5 | Step 6B |
|---|---|---|
| 1 | `runs/2026-12-01_020220_agent_task01_seed42` | `runs/2026-12-01_030019_agent_task01_seed42` |
| 2 | `runs/2026-12-01_020402_agent_task02_seed42` | `runs/2026-12-01_030116_agent_task02_seed42` |
| 3 | `runs/2026-12-01_020452_agent_task03_seed42` | `runs/2026-12-01_030145_agent_task03_seed42` |
| 4 | `runs/2026-12-01_022101_agent_task04_seed42` | `runs/2026-12-01_030412_agent_task04_seed42` |
