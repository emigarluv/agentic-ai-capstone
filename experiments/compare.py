"""Tests a model on task 2 with different prompts, using the simulated ESP32.

Everything else is the real harness. Start llama-server with the model on port
8099, then run this from the project folder:

    MODEL_URL=http://127.0.0.1:8099/v1 esp-venv/bin/python -m experiments.compare 3b AF

"3b" names the results file. "AF" means versions A and F (see VERSIONS).
Seeds 42 to 44 aren't used here. They're saved for the final evaluation.
"""

import collections
import json
import sys
import tempfile
import time
from pathlib import Path

from experiments import sim_board
from harness import config, loop, runner
from harness.llm import Model
from tasks import TASKS

SEEDS = range(101, 121)
TASK = TASKS[2]
RESULTS = Path(__file__).with_name("results")

FIRST, RETRY = loop.SYSTEM_PROMPT, loop.RETRY_PROMPT
RULE = FIRST.replace("\nReply with", "\nEvery program must finish on its own.\nReply with")
REPEAT_TASK = f"The task is: {TASK.prompt}\n{RETRY}"
ADVICE = "so it was stopped. The program must finish on its own. Look for a loop that never ends."
WITH_15 = f"TIMEOUT: the program was still running after 15 s, {ADVICE}"
NO_NUMBER = f"TIMEOUT: the program did not finish, {ADVICE}"

# Each version: (first prompt, timeout message or None for the normal one, retry prompt)
VERSIONS = {
    "A": (FIRST, None, RETRY),            # current
    "B": (FIRST, WITH_15, RETRY),         # clearer timeout message, keeps "15 s"
    "C": (FIRST, NO_NUMBER, RETRY),       # clearer timeout message, no number
    "D": (FIRST, NO_NUMBER, REPEAT_TASK),  # C + repeats the task
    "E": (FIRST, None, REPEAT_TASK),      # current + repeats the task
    "F": (RULE, NO_NUMBER, REPEAT_TASK),  # D + "must finish" rule in the first prompt
}


class TimedModel(Model):
    """The normal model client, but it also times each reply."""

    def ask(self, messages):
        start = time.monotonic()
        reply = super().ask(messages)
        self.times.append(time.monotonic() - start)
        return reply


def use_version(version: str, real_judge) -> None:
    first, timeout_message, retry = VERSIONS[version]

    def judge(task, checked, run):
        outcome, feedback = real_judge(task, checked, run)
        if outcome == loop.TIMEOUT and timeout_message:
            feedback = timeout_message + feedback[feedback.index("\nLast output:"):]
        return outcome, feedback

    loop.judge, loop.SYSTEM_PROMPT, loop.RETRY_PROMPT = judge, first, retry


def run_seed(seed: int) -> dict:
    model = TimedModel(seed)
    model.times = []
    with tempfile.TemporaryDirectory() as folder:
        result = loop.solve(TASK, model, Path(folder), show=lambda text: None)
        if result.result == loop.HARNESS_ERROR:
            raise RuntimeError(f"Harness error with seed {seed}: {result.error}")
        attempts = []
        for number, seconds in enumerate(model.times, start=1):
            attempt = Path(result.folder) / f"attempt_{number}"
            saved = json.loads((attempt / "result.json").read_text())
            attempts.append({
                "outcome": saved["outcome"],
                "feedback": saved["feedback"],
                "reply": (attempt / "reply.txt").read_text(),
                "tokens": saved["reply"]["completion_tokens"],
                "seconds": round(seconds, 3),
            })
    return {"seed": seed, "result": result.result, "attempts": attempts}


def summarize(version: str, runs: list[dict]) -> str:
    first = sum(run["attempts"][0]["outcome"] == loop.PASS for run in runs)
    passed = sum(run["result"] == loop.PASSED for run in runs)
    attempts = [attempt for run in runs for attempt in run["attempts"]]
    failures = collections.Counter(a["outcome"] for a in attempts if a["outcome"] != loop.PASS)
    same = sum(len(run["attempts"]) == config.MAX_ATTEMPTS
               and len({a["reply"] for a in run["attempts"]}) == 1 for run in runs)
    seconds = sum(a["seconds"] for a in attempts)
    return (f"{version}: first try {first}/{len(runs)} | repaired {passed - first}/"
            f"{len(runs) - first} | total {passed}/{len(runs)} | same reply 5 times: {same} | "
            f"{seconds / len(attempts):.2f} s per reply, "
            f"{sum(a['tokens'] for a in attempts) / seconds:.0f} tokens/s | {dict(failures)}")


def main() -> None:
    label, versions = sys.argv[1], sys.argv[2]
    runner.run_code = sim_board.run_code
    real_judge = loop.judge
    warm_up = Model()
    warm_up.ask([{"role": "user", "content": "Say hi."}])  # the first reply can be slower
    print(f"Model: {warm_up.name}", flush=True)

    data = {"model": warm_up.name, "task": TASK.prompt, "temperature": config.TEMPERATURE,
            "max_tokens": config.MAX_TOKENS, "versions": {}}
    for version in versions:
        use_version(version, real_judge)
        runs = [run_seed(seed) for seed in SEEDS]
        data["versions"][version] = {"first_prompt": VERSIONS[version][0], "runs": runs}
        # Save after each version, so stopping early doesn't lose everything.
        path = RESULTS / f"{label}_{versions}.json"
        path.write_text(json.dumps(data, indent=1) + "\n")
        print(summarize(version, runs), flush=True)


if __name__ == "__main__":
    main()
