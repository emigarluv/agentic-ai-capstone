# Step 5: Version 1 and the agent

**Version 1 passed 3 of 4 tasks, and the agent passed 2 of 4.** Each system ran each
task once, so this doesn't show a success rate or prove that one system is better.

| Task | Version 1 | Agent |
|---|---|---|
| 1. Hello | **Passed on attempt 2.** The first attempt timed out | **Failed at the limit of 10 board runs.** It never used `submit` |
| 2. Blink | **Passed on attempt 1** | **Passed on submission 1**, after one invalid reply |
| 3. SOS | **Failed all 5 attempts** with the same program | **Failed at the limit of 15 tool requests.** Every reply was invalid (see the note below) |
| 4. Primes | **Passed on attempt 1** | **Passed on submission 1**, after one invalid reply |
| **Total passed** | **3 of 4** | **2 of 4** |
| **First try** | 2 of 4 passed on attempt 1 | 2 of 4 passed on submission 1, after testing the code |
| **Repairs** | 1 (task 1) | 0 |

A **repair** is a pass after a failed attempt in Version 1, or after a failed submission
with the agent. The agent never had a failed submission. It only used `submit` in tasks 2
and 4, and both submissions passed.

## Settings

Both systems used the same model, settings, and checkers. Any timeout feedback in Version 1
or from `submit` repeats the task.

| Setting | Value |
|---|---|
| Model | Qwen2.5-Coder 7B Instruct (Q4_K_M) |
| Seed | 42 |
| Temperature | 0.2 |
| Reply limit | 1,024 tokens |
| Context | 32,768 tokens |
| Code version | `60b1055` |

Everything ran on the real ESP32. The agent ran in Langflow 1.12.1. Its first prompt
in every run exactly matched `agent/AGENTS.md`, the tool descriptions, and the task.

## How the agent used its tools

| Task | Tool requests | Invalid replies | Board runs | Submissions | 7B time | Tool time |
|---|---|---|---|---|---|---|
| 1. Hello | 10 | 0 | 10 | 0 | 35.0 s | 7.0 s |
| 2. Blink | 3 | 1 | 2 | 1 | 12.0 s | 11.8 s |
| 3. SOS | 15 | 15 | 0 | 0 | 608.9 s | 0 s |
| 4. Primes | 3 | 1 | 2 | 1 | 24.6 s | 1.3 s |

"Tool requests" includes invalid replies. "Tool time" includes running the code and
resetting the board. Version 1 doesn't save 7B's reply times, so we can't compare them.

## What happened

- **Version 1, task 1:** this is the first repair we've seen. The first program blinked
  the LED and didn't print "hello". After the feedback repeated the task, the next program
  passed. In the older 7B run, the feedback didn't repeat the task, and 7B sent the same
  program 5 times. The new feedback may have helped, but one run can't prove it. The older
  run didn't save its context size, so that may have changed too.
- **Agent, task 1:** 7B's program used `machine` without importing it. The board reported
  `NameError: name 'machine' isn't defined` each time, but 7B sent exactly the same
  request 10 times. It also never submitted its code, so the checker never saw it.
- **Agent, tasks 2 and 4:** 7B's first reply had a Python code block before its request.
  Coder Model said what was wrong, and the next reply was valid. 7B tested its program,
  then submitted exactly the same code.
- **Agent, task 3:** in 14 replies, 7B kept repeating LED commands until it reached the
  reply limit. Each request was cut off. Reply 14 was shorter, but its JSON was broken. No
  code reached the board.

**Task 3 and Langflow's timeout:** Langflow stopped the Agent after 300 seconds. Coder
Model kept asking 7B until the run reached our limit of 15 tool requests. 7B never sent a
valid request, so the Agent had nothing to run. The timeout didn't change the result, so
this counts as a failure, and we didn't rerun it. Langflow's limit could still affect a
different long run.

## Limits

- There was only one run per task, and every run used seed 42.
- This compares two whole systems. The agent has different instructions, tools, limits,
  and feedback, so we can't say which difference caused a result.
- Version 1's attempts and the agent's submissions aren't the same. The agent can test
  its code before it submits.
- Older 7B runs used different feedback, so they aren't in this table.

## Evidence

| Task | Version 1 | Agent |
|---|---|---|
| 1 | `runs/2026-12-01_015926_task01_seed42` | `runs/2026-12-01_020220_agent_task01_seed42` |
| 2 | `runs/2026-12-01_020015_task02_seed42` | `runs/2026-12-01_020402_agent_task02_seed42` |
| 3 | `runs/2026-12-01_020032_task03_seed42` | `runs/2026-12-01_020452_agent_task03_seed42` |
| 4 | `runs/2026-12-01_020152_task04_seed42` | `runs/2026-12-01_022101_agent_task04_seed42` |
