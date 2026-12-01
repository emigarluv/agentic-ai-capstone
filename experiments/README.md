# Task 2 model comparison

Can a larger model, or different prompts, help the agent fix its own code?

**Result: neither model repaired a failed first try.** With the current prompts,
3B passed on the first try much more often than 1.5B. The new prompts (version F)
made 3B much worse.

| Model and version | First-try passes | Repaired | Total passes | Average time per reply |
|---|---|---|---|---|
| 1.5B, A (current prompts) | 3/20 | 0/17 | 3/20 | 0.80 s |
| 1.5B, F (new prompts) | 6/20 | 0/14 | 6/20 | 0.72 s |
| 3B, A (current prompts) | 14/20 | 0/6 | 14/20 | 1.08 s |
| 3B, F (new prompts) | 3/20 | 0/17 | 3/20 | 1.18 s |

"Repaired" means a run failed its first attempt but passed a later one. Times
only cover the model's replies, not running the code.

## How it works

Each test uses task 2 ("Blink the LED at 1 Hz for 5 seconds."), seeds 101 to 120,
and up to 5 attempts per seed. It uses the real loop, safety filter, pin spy, and
checker. Only the ESP32 is simulated. The simulator skips the waiting and runs the
model's code in a macOS sandbox that blocks file changes and network access.

Both models are Qwen2.5-Coder Instruct with Q4_K_M compression. Both use
temperature 0.2 and the same llama-server settings (`-c 8192 -np 1`).

- **A** uses the current prompts and feedback.
- **F** adds "Every program must finish on its own." to the first prompt. Its
  timeout message is clearer and leaves out "15 s", and every retry repeats the
  task. Only the added rule can affect the first try.

## Files

| File | What it does |
|---|---|
| `sim_esp32.py` | The simulated ESP32 |
| `sim_board.py` | Starts the simulator in the sandbox |
| `check_sim.py` | Compares the simulator with 8 results from the real board |
| `compare.py` | Runs the test. It also defines all six prompt versions (A to F). |
| `results/1.5b_AF.json`, `results/3b_AF.json` | The results above, with every reply, feedback message, and reply time |
| `results/1.5b_six_versions.json` | The outcomes of an earlier 1.5B test of all six versions. See the note about the clock below. |

## Limits

- **Older feedback:** all of these tests used task 2's old feedback: "expected 5
  blinks, each starting about 1 second after the one before". This explained what
  1 Hz for 5 seconds means, so it gave the models extra help. Task 2 now only
  repeats the goal and says what the LED did. Its timeout feedback also has a new
  note about the LED and repeats the task. First-try results aren't affected,
  because feedback comes later. Don't compare these repair results with newer ones.
  Running `compare.py` again will use the new feedback and replace any saved
  results with the same file name.
- This is one task. The results don't show how the models do on other tasks.
- Seeds give a range of replies, but not always different ones. For example,
  3B's 14 passes with version A came from only 2 different programs.
- No repairs in this test doesn't mean repairs are impossible. 3B with version A
  had only 6 failed first tries, so there were few chances to see one.
- We tried several prompt versions on this task, so its scores could look better
  than they should if we kept the best one. Seeds 42 to 44 weren't used to choose
  between versions. Seed 42 was only used to reproduce an earlier failure.
- The simulator is only an approximation, and the real board has the final say.
  It doesn't time printed lines, so it can't be used for task 1.
- **Clock fix:** the simulator first started its millisecond clock at 0 for every
  program. The real board keeps counting through soft resets. After the fix, both
  models were retested with A and F. Every outcome stayed the same, and only three
  3B runs with F got different feedback (seeds 101, 112, and 114). The earlier
  six-version test used the old clock, and versions B to E haven't been rerun.

## Run it again

Check the simulator (no board or model needed):

    esp-venv/bin/python -m experiments.check_sim

Start llama-server with the model on port 8099, then run the comparison. `3b` names
the results file, and `AF` chooses the versions. Running this again replaces
`results/3b_AF.json`:

    MODEL_URL=http://127.0.0.1:8099/v1 esp-venv/bin/python -m experiments.compare 3b AF

## Model licenses

- 1.5B: Apache 2.0
- 3B: [Qwen Research License](https://huggingface.co/Qwen/Qwen2.5-Coder-3B-Instruct-GGUF/blob/main/LICENSE)
  (non-commercial use only)

The model files aren't in this repo. Download them from Qwen's official pages.
