# Final evaluation

We ran **126 tests on the real ESP32**: 6 systems, 7 tasks, and 3 seeds (201, 202, and
203). They took about 114 minutes on December 1, 2026. Every combination ran once, with
no system problems or repeated runs. Every run used code version `849bf92bbcaa`. We saved
the plan first, in [final_plan.md](final_plan.md).

## What we found

1. **The simple loop did best.** Version 1 passed 19 of 21 runs. The best agent (D) passed
   17. Version 1 also had the fastest median time. **The agent's extra parts didn't beat
   the baseline on these tasks.** On its first try alone, Version 1 passed 13 runs. With
   up to 5 tries, it passed 6 more after failed tries. We didn't test the
   effect of feedback by itself.
2. **The agent passed more often with recovery on.** A passed 16 runs, and A-off passed
   10. A fixed failed code in 6 runs, but A-off did it in 0.
3. **The agent can use hardware feedback to fix its code.** In A to D, 21 runs passed
   after a program failed. In 6 of them, a submission had failed. Repair prompts were used
   in 19 of the 21 runs.
4. **More tools didn't always help.** A had only the two main tools and passed 16 runs. With
   document search too, B passed 12. With skills instead, C also passed 16. D had both and
   passed 17, but it searched the documents in only one run.

Each system only had 21 runs, so these differences could be due to chance. **We aren't
claiming that any difference is statistically significant.**

## Scores

| System | Task 1 | Task 2 | Task 3 | Task 4 | Task 8 | Task 9 | Task 10 | Passed | First submission | Repairs | Fixed |
|---|---|---|---|---|---|---|---|---|---|---|---|
| V1 | 3 of 3 | 3 of 3 | 3 of 3 | 3 of 3 | 3 of 3 | 1 of 3 | 3 of 3 | 19 of 21 | 13 | 6 | 6 |
| A-off | 3 of 3 | 0 of 3 | 1 of 3 | 3 of 3 | 1 of 3 | 0 of 3 | 2 of 3 | 10 of 21 | 10 | 0 | 0 |
| A | 3 of 3 | 3 of 3 | 1 of 3 | 3 of 3 | 3 of 3 | 0 of 3 | 3 of 3 | 16 of 21 | 14 | 2 | 6 |
| B | 3 of 3 | 3 of 3 | 0 of 3 | 3 of 3 | 2 of 3 | 1 of 3 | 0 of 3 | 12 of 21 | 9 | 3 | 3 |
| C | 3 of 3 | 3 of 3 | 1 of 3 | 3 of 3 | 3 of 3 | 0 of 3 | 3 of 3 | 16 of 21 | 16 | 0 | 7 |
| D | 3 of 3 | 3 of 3 | 2 of 3 | 3 of 3 | 3 of 3 | 0 of 3 | 3 of 3 | 17 of 21 | 16 | 1 | 5 |

- **First submission:** passed the first time it was graded.
- **Repairs:** passed after a failed submission.
- **Fixed:** passed after a program failed in a test or a submission. This includes
  repairs. Version 1 has no tests, so its Fixed and Repairs counts are the same.

Agents can test code before their first submission, but Version 1 can't. This means the
First submission and Repairs counts aren't equal comparisons between V1 and the agents.

![Runs passed by each system](final_passed.svg)

![Runs passed for each task](final_tasks.svg)

## Best example of a fix

This is **our best example, not a typical run**: agent D, task 3 (SOS), seed 202. SOS is
3 short blinks, 3 long blinks, and 3 short blinks.

| Submission | What the checker saw | What happened |
|---|---|---|
| 1 | short, long, short, long, long | Failed |
| 2 | long, short, long, short, long | Failed |
| 3 | An exact copy of submission 1 | It didn't run again. The repair prompts started |
| 4 (repair) | short, short, short, short, long, long, short, short, short | Failed, with one wrong blink |
| 5 (repair) | The correct pattern | **Passed on its last submission** |

After submission 4, 7B correctly said that "O" needs three long blinks. The checker said
it expected "SOS in Morse code", but it didn't give the pattern. The prompt also included
a general skill about pins and timing that 7B had loaded, but no task answer. 7B's first
repair explanation described SOS incorrectly, even though its code was closer. A good fix
doesn't mean that the explanation is right.

Saved run: `runs/2026-12-01_061233_agent_task03_seed202`

## Why runs failed

36 of the 126 runs failed:

- **Task 9 (16 failures):** this task was the hardest. Programs often waited 1 second with
  the LED on and 1 second with it off, so the blinks started 2 seconds apart and the
  program timed out. In 15 of the 16 failures, the
  feedback showed the 2-second gap. In 10 of the 11 failed runs
  with recovery, 7B gave the same program for every repair prompt. **The repair prompt
  asks for a change, but it can't make 7B change its code.**
- **Task 3 (10 failures):** most of these runs got the SOS pattern wrong. In one A-off
  run, all 15 replies were invalid. B also got stuck searching in one run.
- **Task 10 (4 failures):** three were B. It mostly searched the documents, and two of
  those runs never tested any code. In A-off's failure, the program ran, but its
  submissions were wrong.
- **Task 8 (3 failures):** two A-off runs kept timing out. One B run only searched the
  documents.
- **Task 2 (3 failures):** all were A-off. It had an error in all 10 board runs, with all
  three seeds.

**B found a gap in our recovery rules.** Rule 1 only looks for copies of requests that
failed. B's searches worked, so the rules didn't stop it from repeating them. Five B runs
searched 12 or more times, and all of them failed. Three never ran a program. We found
this during the final evaluation, so we **didn't** change the rules and run the tests
again. A future version could limit repeated searches, but it would need new tests.

## Tools and recovery

These are totals for each agent's 21 runs. The test and submit requests also include
copies and unsafe code, which didn't run on the board:

| System | Test requests | Submit requests | Searches | Skills loaded | Invalid replies | Rule 1 | Rule 2 | Rule 3 | Repair prompts |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A-off | 104 | 23 | 0 | 0 | 19 | 0 | 0 | 0 | 0 |
| A | 76 | 30 | 0 | 0 | 7 | 41 | 1 | 11 | 47 |
| B | 57 | 28 | 78 | 0 | 12 | 28 | 0 | 8 | 29 |
| C | 83 | 23 | 0 | 16 | 4 | 42 | 0 | 12 | 42 |
| D | 73 | 26 | 2 | 18 | 7 | 40 | 1 | 12 | 41 |

- **Rule 1:** an exact copy of a failed request wasn't run again.
- **Rule 2:** an invalid reply was copied. Rule 2 also leaves replies that were cut off
  out of the next prompt, but this count doesn't include them.
- **Rule 3:** one reply used a temperature of 0.7.
- **Repair prompts:** rule 4. This includes the JSON fix.

The table counts requests, not whole runs. In runs where skills were loaded, C passed 9
of 11 and D passed 8 of 9. This doesn't show that the skills helped. For example, A passed
tasks 8 and 10 with every seed without skills.

## Time

| System | Total time | Median time for one run | Passed with seed 201 / 202 / 203 |
|---|---|---|---|
| V1 | 8.2 min | 16.6 s | 7 / 6 / 6 |
| A-off | 28.5 min | 50.2 s | 3 / 4 / 3 |
| A | 21.1 min | 35.1 s | 6 / 5 / 5 |
| B | 22.5 min | 40.6 s | 4 / 4 / 4 |
| C | 16.8 min | 33.0 s | 5 / 5 / 6 |
| D | 17.2 min | 30.5 s | 5 / 6 / 6 |

The time for each run includes the model, the board, and starting the system. The agent
also has to start Langflow's runner (LFX), but Version 1 doesn't.

## Did the seeds matter?

We compared all of 7B's saved replies for each system and task:

| What we compared | V1 | A-off | A | B | C | D |
|---|---|---|---|---|---|---|
| Tasks where the first reply was the same with all 3 seeds | 1 of 7 | 1 of 7 | 1 of 7 | 2 of 7 | 3 of 7 | 4 of 7 |
| Tasks where every reply was the same with all 3 seeds | 1 of 7 | 1 of 7 | 1 of 7 | 1 of 7 | 0 of 7 | 2 of 7 |

Most replies were different in some way, but the results were often the same. **We
shouldn't treat the three seeds as three completely separate tests.**

## Limits

- **The tasks aren't new.** We used them with seed 42 while building the agent. We used
  their failures to choose the repair prompt and JSON fix. The seeds are new, but a
  stronger test would use new tasks.
- **We can't say what each part did.** A and A-off compare all four recovery rules
  together. V1 and A differ in their prompts, reply format, tools, limits, and feedback.
- **Why did Version 1 do better?** We don't know. It asks for normal Python instead of
  JSON, has shorter instructions, and gets checker feedback after every try. These are
  possible reasons, but we didn't test them separately.
- **This is a small test.** We used one small model, one board, and 7 short tasks.
- **No one watched the hardware during these runs.** The spies checked the LED pin and
  the pixels sent to the screen. They can't see the light or the screen.

## Every run that fixed its code

"Repair?" means that a submission failed before it passed. Version 1's loop doesn't use
repair prompts.

| System | Task | Seed | Repair? | Repair prompts | Saved run |
|---|---|---|---|---|---|
| V1 | 8 | 201 | yes | not used | `runs/2026-12-01_050222_task08_seed201` |
| V1 | 10 | 201 | yes | not used | `runs/2026-12-01_050258_task10_seed201` |
| V1 | 8 | 202 | yes | not used | `runs/2026-12-01_053930_task08_seed202` |
| V1 | 10 | 202 | yes | not used | `runs/2026-12-01_054123_task10_seed202` |
| V1 | 8 | 203 | yes | not used | `runs/2026-12-01_061808_task08_seed203` |
| V1 | 10 | 203 | yes | not used | `runs/2026-12-01_062003_task10_seed203` |
| A | 2 | 201 | no | 1 | `runs/2026-12-01_051353_agent_task02_seed201` |
| A | 8 | 201 | yes | 1 | `runs/2026-12-01_051548_agent_task08_seed201` |
| A | 10 | 201 | yes | 1 | `runs/2026-12-01_051841_agent_task10_seed201` |
| A | 2 | 202 | no | 1 | `runs/2026-12-01_055044_agent_task02_seed202` |
| A | 2 | 203 | no | 1 | `runs/2026-12-01_063114_agent_task02_seed203` |
| A | 8 | 203 | no | 1 | `runs/2026-12-01_063442_agent_task08_seed203` |
| B | 8 | 201 | yes | 0 | `runs/2026-12-01_052259_agent_task08_seed201` |
| B | 9 | 202 | yes | 2 | `runs/2026-12-01_060313_agent_task09_seed202` |
| B | 8 | 203 | yes | 1 | `runs/2026-12-01_064123_agent_task08_seed203` |
| C | 2 | 201 | no | 1 | `runs/2026-12-01_052746_agent_task02_seed201` |
| C | 10 | 201 | no | 1 | `runs/2026-12-01_053219_agent_task10_seed201` |
| C | 2 | 202 | no | 1 | `runs/2026-12-01_060614_agent_task02_seed202` |
| C | 10 | 202 | no | 1 | `runs/2026-12-01_061044_agent_task10_seed202` |
| C | 1 | 203 | no | 1 | `runs/2026-12-01_064513_agent_task01_seed203` |
| C | 2 | 203 | no | 1 | `runs/2026-12-01_064546_agent_task02_seed203` |
| C | 10 | 203 | no | 1 | `runs/2026-12-01_064930_agent_task10_seed203` |
| D | 10 | 201 | no | 1 | `runs/2026-12-01_053747_agent_task10_seed201` |
| D | 3 | 202 | yes | 2 | `runs/2026-12-01_061233_agent_task03_seed202` |
| D | 10 | 202 | no | 1 | `runs/2026-12-01_061632_agent_task10_seed202` |
| D | 2 | 203 | no | 1 | `runs/2026-12-01_065046_agent_task02_seed203` |
| D | 10 | 203 | no | 0 | `runs/2026-12-01_065513_agent_task10_seed203` |

## Every failed run

| System | Task | Seed | Limit reached | Saved run |
|---|---|---|---|---|
| V1 | 9 | 202 | 5 submissions | `runs/2026-12-01_053952_task09_seed202` |
| V1 | 9 | 203 | 5 submissions | `runs/2026-12-01_061831_task09_seed203` |
| A-off | 2 | 201 | 10 board runs | `runs/2026-12-01_050400_agent_task02_seed201` |
| A-off | 8 | 201 | 5 submissions | `runs/2026-12-01_050613_agent_task08_seed201` |
| A-off | 9 | 201 | 15 tool requests | `runs/2026-12-01_050813_agent_task09_seed201` |
| A-off | 10 | 201 | 10 board runs | `runs/2026-12-01_051105_agent_task10_seed201` |
| A-off | 2 | 202 | 10 board runs | `runs/2026-12-01_054219_agent_task02_seed202` |
| A-off | 3 | 202 | 15 tool requests | `runs/2026-12-01_054310_agent_task03_seed202` |
| A-off | 9 | 202 | 15 tool requests | `runs/2026-12-01_054657_agent_task09_seed202` |
| A-off | 2 | 203 | 10 board runs | `runs/2026-12-01_062106_agent_task02_seed203` |
| A-off | 3 | 203 | 10 board runs | `runs/2026-12-01_062156_agent_task03_seed203` |
| A-off | 8 | 203 | 10 board runs | `runs/2026-12-01_062605_agent_task08_seed203` |
| A-off | 9 | 203 | 10 board runs | `runs/2026-12-01_062915_agent_task09_seed203` |
| A | 9 | 201 | 15 tool requests | `runs/2026-12-01_051703_agent_task09_seed201` |
| A | 3 | 202 | 5 submissions | `runs/2026-12-01_055116_agent_task03_seed202` |
| A | 9 | 202 | 15 tool requests | `runs/2026-12-01_055509_agent_task09_seed202` |
| A | 3 | 203 | 5 submissions | `runs/2026-12-01_063146_agent_task03_seed203` |
| A | 9 | 203 | 15 tool requests | `runs/2026-12-01_063553_agent_task09_seed203` |
| B | 3 | 201 | 5 submissions | `runs/2026-12-01_052054_agent_task03_seed201` |
| B | 9 | 201 | 15 tool requests | `runs/2026-12-01_052424_agent_task09_seed201` |
| B | 10 | 201 | 15 tool requests | `runs/2026-12-01_052604_agent_task10_seed201` |
| B | 3 | 202 | 5 submissions | `runs/2026-12-01_055805_agent_task03_seed202` |
| B | 8 | 202 | 15 tool requests | `runs/2026-12-01_060233_agent_task08_seed202` |
| B | 10 | 202 | 15 tool requests | `runs/2026-12-01_060516_agent_task10_seed202` |
| B | 3 | 203 | 15 tool requests | `runs/2026-12-01_063929_agent_task03_seed203` |
| B | 9 | 203 | 15 tool requests | `runs/2026-12-01_064243_agent_task09_seed203` |
| B | 10 | 203 | 15 tool requests | `runs/2026-12-01_064424_agent_task10_seed203` |
| C | 3 | 201 | 5 submissions | `runs/2026-12-01_052818_agent_task03_seed201` |
| C | 9 | 201 | 15 tool requests | `runs/2026-12-01_053038_agent_task09_seed201` |
| C | 3 | 202 | 15 tool requests | `runs/2026-12-01_060647_agent_task03_seed202` |
| C | 9 | 202 | 15 tool requests | `runs/2026-12-01_060911_agent_task09_seed202` |
| C | 9 | 203 | 15 tool requests | `runs/2026-12-01_064749_agent_task09_seed203` |
| D | 3 | 201 | 5 submissions | `runs/2026-12-01_053405_agent_task03_seed201` |
| D | 9 | 201 | 15 tool requests | `runs/2026-12-01_053607_agent_task09_seed201` |
| D | 9 | 202 | 15 tool requests | `runs/2026-12-01_061459_agent_task09_seed202` |
| D | 9 | 203 | 15 tool requests | `runs/2026-12-01_065332_agent_task09_seed203` |

The results and folder for every run are in [final.json](final.json). We recounted the
results using the saved run folders, and they all matched.
