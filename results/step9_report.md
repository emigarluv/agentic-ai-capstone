# Steps 8 and 9: the screen, code repair, and new tasks

These are **development results** with seed 42. There's one run per task for each system,
so they aren't success rates. No run had a system problem.

## Main runs

Code version `9b3c100b2583`. This version had the repair prompt, but not the JSON fix.

| System | Task 1 | Task 2 | Task 3 | Task 4 | Task 8 | Task 9 | Task 10 | Passed | First submission | Repairs | Fixed |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A | 1 of 1 | 1 of 1 | 0 of 1 | 1 of 1 | 1 of 1 | 0 of 1 | 0 of 1 | 4 of 7 | 3 | 1 | 2 |
| D | 1 of 1 | 1 of 1 | 0 of 1 | 1 of 1 | 1 of 1 | 0 of 1 | 1 of 1 | 5 of 7 | 5 | 0 | 2 |

- **Fixed (4 runs):** A fixed tasks 2 and 8, and D fixed tasks 2 and 10. Three of these
  programs were missing `import time`. In A's task 8, the program didn't end by itself.
- **Repair (1 run):** A fixed task 8 after a failed submission. This is the agent's first
  repair.
- **Best example:** A's task 2. The board reported `NameError: name 'time' isn't defined`,
  but 7B sent an exact copy of its program. With the repair prompt, it explained the
  missing import and fixed the code. It also removed an unnecessary wait. The pin spy saw
  5 blinks about 1 second apart, and the program passed.
- **Screen skill:** D loaded `oled-display` in tasks 8 and 10, and passed both. A passed
  task 8 without skills but failed task 10. One run each can't show that the skill
  helped.

### Why five runs failed

| Run | What happened |
|---|---|
| A, tasks 3 and 10 | 7B put its code in triple quotes, so the JSON wasn't valid. It sent the same reply 15 times. No program ran |
| A, task 9 | Its program blinked every 2 seconds, so it timed out. In the repair prompts, 7B then copied that program until the run ended |
| D, task 3 | It tried several blink patterns, but none were SOS. It used all 5 submissions |
| D, task 9 | It tried several programs, but the number of blinks or the timing was wrong. It used all 10 board runs |

## The JSON fix

The triple quotes caused 2 of A's 3 failures, so we added one general fix. If 7B sends an
exact copy of an invalid reply, Coder Model gives it the task and asks for normal Python.
We ran those two tasks again with code version `849bf92bbcaa`. These are separate runs
and don't replace the first ones:

| System | Task 3 | Task 10 | Passed | First submission | Repairs | Fixed |
|---|---|---|---|---|---|---|
| A | 0 of 1 | 1 of 1 | 1 of 2 | 1 | 0 | 1 |

- **Task 10 passed.** The new program failed on the board, and 7B fixed it using the real
  error.
- **Task 3 failed again.** It had no more JSON problems after the fix was used, but its
  program timed out. 7B then copied that program until the run ended.

We didn't change the agent after this. **This is the version we locked for the final
evaluation.** We chose the fix after seeing these failures, so this isn't proof that it
works better.

## Check before the final evaluation

We ran Version 1 and A-off once each on task 2, with the locked version:

| System | Task 2 | Passed | First submission | Repairs | Fixed |
|---|---|---|---|---|---|
| V1 | 1 of 1 | 1 of 1 | 1 | 0 | 0 |
| A-off | 0 of 1 | 0 of 1 | 0 | 0 | 0 |

A-off means recovery is off. Every program it tested failed with an error. It stopped
after 10 board runs.

## Other changes and checks

- **Screen:** the driver, screen spy, and status display run from RAM. Nothing is saved
  on the board. A person saw `HELLO` in an earlier test. No one has checked the status
  display on the real screen yet.
- **Safety:** 7B can use the screen only through the driver. The filter blocks direct I2C
  commands.
- **Tasks 8, 9, and 10:** all 18 example programs got the expected results on the real
  board. We locked the checkers before 7B tried these tasks.
- **Instructions:** we added the screen to `AGENTS.md`, so 7B's prompts changed for every
  task. This means we can't compare these results directly with step 7. Version 1 now gets
  the same board facts.
- **Skill review:** Claude wrote `oled-display` while the user was asleep. The user
  hasn't reviewed it yet.
- **Extra runs:** task 1 (A) passed in `runs/2026-12-01_043444_agent_task01_seed42`, with
  the status display on. An earlier try stopped before 7B was asked anything, because LFX
  rejected an import. It's saved as unused in
  `runs/2026-12-01_043426_agent_task01_seed42`.

## Evidence

| System | Task | Result | Fixed | Saved run |
|---|---|---|---|---|
| A | 1 | passed | no | `runs/2026-12-01_043928_agent_task01_seed42` |
| A | 2 | passed | yes | `runs/2026-12-01_043949_agent_task02_seed42` |
| A | 3 | failed | no | `runs/2026-12-01_044022_agent_task03_seed42` |
| A | 4 | passed | no | `runs/2026-12-01_044212_agent_task04_seed42` |
| A | 8 | passed | yes | `runs/2026-12-01_044243_agent_task08_seed42` |
| A | 9 | failed | no | `runs/2026-12-01_044352_agent_task09_seed42` |
| A | 10 | failed | no | `runs/2026-12-01_044517_agent_task10_seed42` |
| D | 1 | passed | no | `runs/2026-12-01_044645_agent_task01_seed42` |
| D | 2 | passed | yes | `runs/2026-12-01_044711_agent_task02_seed42` |
| D | 3 | failed | no | `runs/2026-12-01_044752_agent_task03_seed42` |
| D | 4 | passed | no | `runs/2026-12-01_044947_agent_task04_seed42` |
| D | 8 | passed | no | `runs/2026-12-01_045019_agent_task08_seed42` |
| D | 9 | failed | no | `runs/2026-12-01_045042_agent_task09_seed42` |
| D | 10 | passed | yes | `runs/2026-12-01_045347_agent_task10_seed42` |

After the JSON fix:

| System | Task | Result | Fixed | Saved run |
|---|---|---|---|---|
| A | 3 | failed | no | `runs/2026-12-01_045635_agent_task03_seed42` |
| A | 10 | passed | yes | `runs/2026-12-01_045909_agent_task10_seed42` |

Check before the final evaluation:

| System | Task | Result | Fixed | Saved run |
|---|---|---|---|---|
| V1 | 2 | passed | no | `runs/2026-12-01_050033_task02_seed42` |
| A-off | 2 | failed | no | `runs/2026-12-01_050041_agent_task02_seed42` |
