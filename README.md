# An AI agent that programs and fixes real hardware

This agent uses **Qwen2.5-Coder 7B** (7B), a small AI model on a laptop, to program a
real **ESP32** board. You give it a task, such as "Blink the LED at 1 Hz for 5 seconds."
It writes MicroPython code, tests it on the board, and uses the real results to decide
what to do next. If its code fails, it tries to **fix it using that feedback**. Then
fixed checks grade its final code.

**The model chooses what to do. Our code decides what's allowed and whether the code
passes.**

CS 5390 Agentic AI capstone, UTEP, Fall 2026.

## How it works

```mermaid
flowchart LR
    Task([Task]) --> Agent
    subgraph Langflow["Langflow flow, run with LFX"]
        Agent <--> Coder[Coder Model]
        Agent <--> Tools[MCP Tools]
    end
    Coder <--> Model[7B in llama-server]
    Tools <--> Server[FastMCP server]
    Server --> Filter[Safety filter]
    Filter --> Board[ESP32, LED, and screen]
    Board --> Spies[Pin spy and screen spy]
    Spies --> Checker[Fixed checker]
    Spies -->|test results| Server
    Checker -->|grading results| Server
    Run[(Run file: limits and evidence)] --- Coder
    Run --- Server
```

1. 7B chooses a tool and writes a request in JSON. **Coder Model** checks the request and
   gives it to the Langflow Agent.
2. Our **FastMCP server** checks the request and runs the tool:

   | Tool | What it does |
   |---|---|
   | `run_on_board` | Tests code on the ESP32 without grading it |
   | `submit` | Runs the final code and grades it with a fixed checker |
   | `search_docs` | Finds passages in two official MicroPython documents (RAG with BM25 keyword search) |
   | `load_skill` | Loads a short guide from an approved list |

3. The result goes back to 7B, such as `NameError: name 'time' isn't defined` or
   `LED: 5 blinks, about 1 second apart`.
4. 7B chooses its next action. This loop is called **ReAct**. It continues until the code
   passes, the run reaches a limit, or there's a system problem.

### How the agent fixes its code

7B sometimes sends an exact copy of a program that failed. **Stuck recovery** uses four
fixed rules to help:

| Rule | What it does |
|---|---|
| 1 | Doesn't run an exact copy of a failed request. Returns the saved result instead |
| 2 | Leaves replies that were cut off, and copies of invalid replies, out of the next prompt |
| 3 | If rule 1 or 2 is used twice in a row, uses a temperature of 0.7 for one reply |
| **4** | **If a failed program is copied, gives 7B a short repair prompt. If an invalid reply is copied, asks for normal Python instead of JSON** |

**Rule 4** gives 7B the task, its failed program, the real result, and any help it
already looked up. It asks 7B to say what caused the result, then fix the code in normal
Python. Coder Model puts the new code in a request to the same tool without changing it.
The safety filter checks it like any other code. The prompt never includes an answer.
It repeats until a program runs without a problem or the run ends.

The second part helps when 7B can't put its code in valid JSON. If 7B copies an invalid
reply outside a repair, Coder Model gives it the task and asks for normal Python. It then
sends the unchanged code to `run_on_board`. If the invalid reply was trying to submit the
code, it sends it to `submit` instead.

We based rule 4 on our Week 3 homework, which gives the model a program and its test
results. The sentence about the cause was inspired by Reflexion. See
[the research review](docs/research-review.md).

### Safety and fair grading

- **Safety filter:** checks all of 7B's code before it runs. It only allows approved
  modules and pins. It blocks files, joining Wi-Fi networks, resets, and direct commands
  to the screen. It helps catch the model's mistakes, but it isn't a full security
  sandbox.
- **Board protection:** code runs from RAM with a time limit. The board resets after
  every run, and nothing is saved on it.
- **Spies:** the pin spy reads the LED pin. The screen spy checks the pixels that were
  sent to the screen. Printing "LED ON" can't fool them. The spies check what the code
  sends to the hardware, but they can't see the light or screen. A person still needs to
  check those.
- **Limits:** each agent run can use up to 15 tool requests, 10 board runs, and 5
  submissions. Invalid requests count too. Restarting the server doesn't reset them.
- **Evidence:** every run saves its prompts, replies, code, board output, and results in
  `runs/`.

## Tasks

| Task | What the program must do | How it's checked |
|---|---|---|
| 1 | Print "hello" 5 times, 1 second apart | Printed text and timing |
| 2 | Blink the LED at 1 Hz for 5 seconds | Pin spy |
| 3 | Blink SOS in Morse code | Pin spy |
| 4 | Print the prime numbers below 100 | Printed text |
| 8 | Show "HELLO" on the screen | Screen spy |
| 9 | Count to 10 and blink the LED once for each number | Printed text and pin spy |
| 10 | Count down from 5 to 0 on the screen, 1 second apart | Screen spy and timing |

We didn't build tasks 5 to 7, 11, or 12. We chose fewer tasks, all with careful tests.

## Results

We locked the code, then ran **126 tests on the real board**: 6 systems, 7 tasks, and 3
seeds. The seeds were new, but the tasks weren't. There were no system problems, and we
didn't repeat any runs.

| System | What it is | Passed | First submission | Repairs | Fixed | Median time |
|---|---|---|---|---|---|---|
| **V1** | Simple loop, the baseline | **19 of 21** | 13 | 6 | 6 | 16.6 s |
| A-off | Agent with recovery off | 10 of 21 | 10 | 0 | 0 | 50.2 s |
| A | Agent with recovery on | 16 of 21 | 14 | 2 | 6 | 35.1 s |
| B | A + document search | 12 of 21 | 9 | 3 | 3 | 40.6 s |
| C | A + skills | 16 of 21 | 16 | 0 | 7 | 33.0 s |
| **D** | A + document search + skills | **17 of 21** | 16 | 1 | 5 | 30.5 s |

- **First submission:** passed the first time it was graded. Agents can test their code
  first, but V1 can't, so don't compare this directly.
- **Repairs:** passed after a failed submission.
- **Fixed:** passed after a program failed in a test or a submission. This includes
  repairs.

![Runs passed by each system](results/final_passed.svg)

![Runs passed for each task](results/final_tasks.svg)

**What we learned:**

- **The simple loop did best on these tasks.** It passed more runs than any agent and was
  faster. It passed 13 on its first try and 6 more after getting feedback. We don't know exactly why, because the systems differ in several ways.
- **The agent passed more often with recovery on.** A passed 16 runs, and A-off passed 10.
  This compares all four rules together, so it doesn't show what rule 4 did by itself.
- **The agent can fix its code using hardware feedback.** In A to D, 21 runs passed after
  a program failed, and 6 of them passed after a failed submission. In our best example, D
  fixed its SOS code on its last submission. The checker showed the blink pattern it saw,
  but not the right answer.
- **Document search had problems.** B sometimes searched until it reached its limit. Our
  rules only catch copies of requests that failed, but its searches worked. We found this
  during the final evaluation, so we didn't change the rules and test again.
- **Task 9 was the hardest.** Only 2 of 18 runs passed. In 10 of the 11 failed runs with
  recovery, 7B gave the same program for every repair prompt.

Each system only had 21 runs, so the differences could be due to chance. **We don't claim
that they're statistically significant.** See the
[final report](results/final_report.md) for every failure, the limits, and the saved
runs. The [plan](results/final_plan.md) was saved before the evaluation.

### Can it run on a CPU?

**Yes, 7B can run without the GPU on our Mac, but it's slower.** We sent two saved prompts
to 7B once each. The CPU took 34.4 and 16.5 seconds, and the GPU took 7.2 and 4.7
seconds. The CPU server used about 8.5 GiB (9.1 GB) of memory. We didn't run a whole task on the
CPU. See the [CPU test](results/cpu_test.md).

## Set it up

We used a Mac with an Apple M3 Pro chip and 18 GB of memory. We haven't tested the setup
on other computers.

**Parts:** a NodeMCU ESP-32S with MicroPython v1.29.0 already installed, and a 0.96-inch,
128 × 64 SSD1306 screen that uses I2C. The board also needs a built-in LED on GPIO 2.

Connect the screen **with USB unplugged**. Follow the labels, because pins can be in a
different order:

| Screen | ESP32 |
|---|---|
| `GND` | `GND` |
| `VCC` | `3V3` (**never `5V` or `VIN`**) |
| `SDA` | GPIO 21 (`P21`) |
| `SCL` | GPIO 22 (`P22`) |

**Software:**

1. From the project folder, create the main Python environment with Python 3.12:

   ```bash
   python3.12 -m venv esp-venv
   ```

   ```bash
   esp-venv/bin/python -m pip install -r requirements.txt
   ```

2. Create a separate environment for Langflow in `~/langflow-env`. Use
   [uv](https://docs.astral.sh/uv/), because `pip` crashed in our setup. Set all three
   versions, because installing only `langflow` would also install newer versions of the
   other two:

   ```bash
   uv venv --python 3.12 ~/langflow-env
   ```

   ```bash
   uv pip install --python ~/langflow-env/bin/python langflow==1.12.1 langflow-base==1.12.1 lfx==1.12.1
   ```

3. Install [llama.cpp](https://github.com/ggml-org/llama.cpp). We used build 11429.
   Download the `q4_k_m` version of
   [Qwen2.5-Coder-7B-Instruct](https://huggingface.co/Qwen/Qwen2.5-Coder-7B-Instruct-GGUF)
   as one 4.7 GB file. Save it as
   `~/models/qwen2.5-coder-7b-instruct-q4_k_m.gguf`. Our copy's SHA-256 is
   `509287f78cb4d4cf6b3843734733b914b2c158e43e22a7f4bf5e963800894d3c`.

4. Start the model in another terminal, and leave it open:

   ```bash
   llama-server -m ~/models/qwen2.5-coder-7b-instruct-q4_k_m.gguf -c 32768 -np 1 --host 127.0.0.1 --port 8080
   ```

5. Plug in the ESP32. If its USB port isn't `/dev/cu.usbserial-0001`, set `ESP32_PORT` to
   the right port.

You don't need to open Langflow. `run_flow.py` uses LFX, Langflow's command-line runner,
to run the saved flow.

## Run it

Run these commands from the project folder. Only use one at a time, because they share
the board.

Run the agent on task 2 with all four tools. The screen shows its progress:

```bash
esp-venv/bin/python run_flow.py 2 --setup D
```

Run Version 1, our simple baseline without tools:

```bash
esp-venv/bin/python run_task.py 2
```

Check the real screen yourself:

```bash
esp-venv/bin/python -m tests.check_screen_by_eye
```

Compare the systems using the development seed, 42. Use a new name each time:

```bash
esp-venv/bin/python evaluate.py my_test --seeds 42
```

| System | What it is |
|---|---|
| **V1** | The baseline. A fixed loop runs each program and sends the result back to 7B, up to 5 tries |
| **A-off** | The agent with `run_on_board` and `submit`. Recovery is off |
| **A** | The same agent with recovery on |
| **B** | A, plus `search_docs` |
| **C** | A, plus `load_skill` |
| **D** | The agent with all four tools and recovery on |

Run the unit tests. They don't need the board or 7B:

```bash
esp-venv/bin/python -m unittest
```

Run the Coder Model tests. They use Langflow's environment:

```bash
~/langflow-env/bin/python -m unittest langflow_app.test_coder_model
```

## Project files

| Path | What's inside |
|---|---|
| `agent/AGENTS.md` | The agent's instructions |
| `board/` | Code that runs on the ESP32: the spies, status display, and screen driver |
| `harness/` | The safety filter, board runner, tools, run file, search, and Version 1 loop |
| `knowledge/` | Documents for `search_docs` and skills for `load_skill` |
| `langflow_app/` | Coder Model, the saved flow, and the file that starts LFX |
| `tasks/` | Task prompts and checkers |
| `tests/` | Unit tests, board checks, and example programs that should pass or fail |
| `results/` | Results from each step. These include failures |
| `runs/` | The saved evidence from each run |

## What we learned in class

| Class topic | How we use it |
|---|---|
| Week 2: local models and APIs | Our code uses llama-server's local API |
| Week 3: code agents | A fixed workflow, saved feedback, repairs, limits, and separate checks |
| Week 4: GGUF, quantization, and Langflow | A compressed 7B model (`q4_k_m`) and a Langflow flow |
| Week 6: tools | 7B asks to use a tool, and our code checks the request |
| Week 7: ReAct and MCP | The agent's loop and our FastMCP server |
| Week 8: RAG, skills, and instructions | BM25 search, short guides, and `AGENTS.md` |

## Other people's work

- `board/ssd1306.py` comes from micropython-lib. Its license is in
  `board/ssd1306_LICENSE.txt`.
- The documents in `knowledge/docs/` come from MicroPython and use the MIT license. It's
  in that folder.
- Claude, an AI assistant, helped write the project's code, tests, skills, and
  documents.
