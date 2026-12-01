# Final evaluation plan

Claude wrote this plan on December 1, 2026, **before using seeds 201, 202, or 203**. The user
was asleep. They asked Claude to lead the project and make these decisions.

## What we'll run

- **Systems (6):** V1 (Version 1, the baseline), A-off (agent A with recovery off), and
  agents A, B, C, and D with recovery on
- **Tasks (7):** 1, 2, 3, 4, 8, 9, and 10
- **Seeds (3):** 201, 202, and 203
- **Total:** 6 x 7 x 3 = **126 runs**, one for each system, task, and seed

Command: `esp-venv/bin/python evaluate.py final --systems V1 A-off A B C D --seeds 201 202 203 --final`

## What's locked

- **Code version:** `849bf92bbcaa`. This is the start of a SHA-256 of the code, flow, instructions,
  documents, skills, tasks, checkers, and limits. The code isn't committed yet. The user
  will commit this exact version, and `evaluate.py` saves the code version with each result
- **Model:** `qwen2.5-coder-7b-instruct-q4_k_m.gguf`. Its SHA-256 is
  `509287f78cb4d4cf6b3843734733b914b2c158e43e22a7f4bf5e963800894d3c`
- **Settings:** llama.cpp build 11429, a 32,768-token context, temperature 0.2, and up to
  1,024 tokens per reply. Rule 3 can use 0.7 for one reply

## What we'll measure

- **Passed:** the code passed its fixed checker within 5 submissions, before any other limit
- **First submission:** it passed the first time it was graded
- **Repairs:** it passed after a failed submission
- **Fixed:** it passed after a program failed in a test or a submission. This includes
  repairs. For V1, Fixed and Repairs are the same, because every program is graded
- We'll also report tools, recovery rules, failures, and time. The time for each run
  includes the model, the board, and starting the system

**Main comparisons:** A and A-off show what happens with recovery on and off. V1 and A
compare a simple loop with the agent. A to D compare the tools.

## Rules

- Report every result, including failures. Don't repeat a run to get a better result.
- If there's a system problem, keep that run, fix the problem, and repeat only that run.
  Don't count it as the model's failure. If the fix needs a change to anything locked,
  stop and leave the decision for the user.
- Each system has only 21 runs, so the differences could be due to chance. Don't claim
  that a difference is statistically significant.

## Limits we already know

- We used these tasks with seed 42 while we built the agent. The final seeds are new, but
  the tasks aren't. We chose the repair prompt using four saved failures from tasks 1 to
  3. We added the JSON fix after A failed tasks 3 and 10. A stronger test would use new tasks.
- 7B may give the same reply with different seeds because the temperature is low. The
  three seeds may not act like three separate tests.
- A-off and A use the same tools and instructions, but A uses all four recovery rules. The
  results can't show what each rule did by itself. V1 and A are different in several ways.
