# Demo guide

This takes about 6 to 9 minutes. The main point is: **the agent writes code for real
hardware, tests it, and uses the real result to fix it.**

## Before the demo

1. Plug in the Mac. With USB unplugged, check the screen's four wires. Then plug the
   ESP32 into USB.
2. Start 7B in a separate terminal, and leave it open. Skip this if it's already running:

   ```bash
   llama-server -m ~/models/qwen2.5-coder-7b-instruct-q4_k_m.gguf -c 32768 -np 1 --host 127.0.0.1 --port 8080
   ```

3. Run the rest of the commands from the project folder. Check the screen yourself:

   ```bash
   esp-venv/bin/python -m tests.check_screen_by_eye
   ```

4. Run the live commands below once before class. If anything goes wrong in class, use
   the saved runs. Record a short backup video too.

Only run one board command at a time.

## 1. Show the code fix (about 2 minutes)

Run task 2 with agent A:

```bash
esp-venv/bin/python run_flow.py 2 --setup A
```

In our saved run with seed 42, this happened:

| Step | What happened |
|---|---|
| 1 | 7B wrote code that blinks the LED, but left out `import time`. The board reported `NameError: name 'time' isn't defined` |
| 2 | 7B sent the same program again. The server recognized the copy and didn't run it |
| 3 | The repair prompt gave 7B the real error. 7B explained the cause, added `import time`, and removed an unnecessary wait. The pin spy saw 5 blinks, about 1 second apart |
| 4 | 7B submitted the program, and **it passed** |

**Saved run:** `runs/2026-12-01_043949_agent_task02_seed42`. If the live run goes differently, say that
and show the saved run. Open these files in order:
1. `request_01/code.py` and `request_01/result.json`: the first program and its error
2. `request_03/prompt.json`: the repair prompt
3. `request_03/reply.txt`: 7B's explanation and new program
4. `request_04/result.json`: the pass

That run used the code from before the JSON fix. A new run could go differently.

**What to say:** "The repair prompt doesn't include the answer. It has the task, the
program, and the real board error. This run had no help to include. 7B fixed the code
itself, and the same fixed checker graded it."

Only point to the blinking if you can see it. Otherwise, show the pin spy's result.

## 2. Compare it with recovery off (about 1 minute)

Open this saved run: `runs/2026-12-01_050041_agent_task02_seed42`

This run also used agent A, task 2, and seed 42, but recovery was off. Every program it
tested failed. It stopped when it reached the limit of 10 board runs.

Explain that these were single development runs with different code versions. Then show
the final results in the README, where every system used the same code: **A passed 16 of
21 runs, and A-off passed 10.** Also say that the simple loop (V1) passed the most: 19.

## 3. Show the best fix (about 1 minute)

This is our best example from the final evaluation, **not a typical run**. Open
`runs/2026-12-01_061233_agent_task03_seed202`. It's agent D on task 3 (SOS).

1. `request_10/result.json`: the checker saw one wrong blink in "O". It showed what it
   saw, but not the answer.
2. `request_11/prompt.json`: the repair prompt with that result
3. `request_11/reply.txt`: 7B said that "O" needs three long blinks, and fixed its code
4. `request_11/result.json`: it passed on its last submission

## 4. Show the screen (about 1 minute)

Run task 8 with all four tools:

```bash
esp-venv/bin/python run_flow.py 8 --setup D
```

In our saved run, 7B loaded the `oled-display` skill, tested its program, and passed. The
screen showed `HELLO` to the spy, but nobody was watching it. In a live run,
the status display replaces a program's picture after about 3 seconds. The status
display shows the task, submissions, and latest result. 7B can't control it.

## 5. Show the safety filter (about 30 seconds)

This only checks the code. **It doesn't run it:**

```bash
esp-venv/bin/python -c "from harness.safety import check_code; print(check_code('import os').message)"
```

It says `os` is blocked and lists the modules that are allowed. Blocked code never
reaches the board.

## 6. Show a failure (about 1 minute)

Open this saved task 3 run: `runs/2026-12-01_045635_agent_task03_seed42`

1. 7B put its code in triple quotes, so its JSON wasn't valid. Then it sent an exact copy.
2. Coder Model asked for normal Python, and 7B's next reply could be used.
3. Its program timed out, and 7B couldn't fix it.

**What to say:** "The JSON fix worked, but 7B couldn't solve SOS in this run. Recovery can help
7B use the feedback, but it can't give the model skills it doesn't have."

## Questions Dr. Acosta may ask

**Is this really an agent?** Yes. 7B chooses tools and uses the results to decide what to
do next. Our code controls safety, limits, grading, and when recovery starts. During a
repair, it also sends the new code to the same tool.

**Why did the simple loop do better?** We don't know. It asks for normal Python instead of
JSON, has shorter instructions, and gets checker feedback after every try. We didn't test
these separately. For these short tasks, the agent's extra parts didn't beat the simple
loop. The agent shows how tools, MCP, RAG, skills, and recovery work together, and our
tests show where they helped or caused problems.

**Why use such a small model?** It fits on a laptop, and the project doesn't use a cloud
model. The course focuses on small local models. It also lets us study a common problem:
a small model may repeat mistakes, even when it can see the error.

**Why not put the code in JSON during a repair?** 7B had trouble with that in our small
check. It did better with a short prompt, no tool list, and normal Python. We changed
several things at once, so we can't say JSON was the only cause. Aider found similar
problems with other models. See `docs/research-review.md`.

**Does the repair prompt give the answer?** No. It gives the real result and asks the same
question for every task. A skill or document 7B already looked up can be included, but
our tests check that the skills don't contain task answers.

**How do you know the LED really blinked?** The pin spy reads the LED pin about every 50
ms. Printed text can't fool it. It checks the pin, not the light, so we also look at the
LED in the demo.

**What's new about it?** Using an LLM with real hardware feedback isn't new. We combine
class ideas with a simple repair method for a small local model. In our short search, we
didn't find this exact combination, but someone may have done it before.

**Did you test on new data?** The final seeds are new, but the tasks aren't. We used the
tasks during development, so this is a real limit.

**Can it run on a CPU?** Yes, 7B can, but it's slower. In our short test, one reply took
34.4 seconds on the CPU and 7.2 seconds on the GPU. The other took 16.5 and 4.7 seconds.
We didn't run a whole task on the CPU.
