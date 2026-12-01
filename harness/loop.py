"""The self-repair loop: ask the model, check its code, run it, and judge the result.

If an attempt fails, the model sees why and tries again, up to MAX_ATTEMPTS times.

The harness controls every step here. The model only writes code: it can't
choose what runs, skip a check, or grade itself.
"""

from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path

from harness import config, runner, safety, wrapper
from harness.format_check import FORMAT_ERROR, extract_code
from harness.llm import Model, ModelError
from harness.runlog import RunLog, led_csv, output_text
from harness.runner import RunResult
from harness.safety import SafetyResult
from tasks.base import Task
from tasks.led import draw, led_note
from tasks.screen import screen_note

# How one attempt can end.
PASS = "pass"
FORMAT = "format"                  # not exactly one python block
SYNTAX = "syntax"                  # not valid Python
BLOCKED = "blocked"                # stopped by the safety filter
WRONG_API = "wrong_api"            # used a name, function, or module incorrectly
WRONG_BEHAVIOR = "wrong_behavior"  # failed the checker or had another error
TIMEOUT = "timeout"                # still running at the time limit
HARNESS_ERROR = "harness_error"    # not the model's fault, so it isn't counted

# How a whole task can end. It can also end as HARNESS_ERROR.
PASSED = "passed"
FAILED = "failed"

# These board errors usually mean the code used MicroPython incorrectly. They are
# a best guess. result.json keeps the full error, so results can be re-sorted.
SYNTAX_ERRORS = {"SyntaxError", "IndentationError"}
WRONG_API_ERRORS = {"AttributeError", "ImportError", "NameError", "TypeError"}

# Version 1 gets the same facts about the board as the agent.
AGENTS = (Path(__file__).resolve().parent.parent / "agent" / "AGENTS.md").read_text()
BOARD_FACTS = next(part for part in AGENTS.split("\n\n") if part.startswith("Board:"))

SYSTEM_PROMPT = f"""You write MicroPython code for an ESP32.

{BOARD_FACTS}

Reply with exactly one ```python code block and nothing else."""

RETRY_PROMPT = "Fix the program. Reply with the whole program in exactly one ```python code block."

MAX_FEEDBACK = 1000  # characters, because a small model loses track of long messages


@dataclass
class TaskResult:
    result: str
    outcomes: list[str] = field(default_factory=list)  # one for each counted attempt
    error: str = ""   # details of a harness problem
    folder: str = ""  # where the evidence is saved


# --- Running and judging code. The tools in tools.py use these two functions. ---

def run_safely(code: str, timeout: float,
               watch_led: bool = False) -> tuple[SafetyResult, RunResult | None]:
    """Run code only if the safety filter allows it.

    This must stay the only place that gives the model's code to the runner.
    """
    checked = safety.check_code(code)
    if not checked.safe:
        return checked, None
    # Programs that use the screen always get the driver and the screen spy.
    program, tag = wrapper.wrap(code, watch_led, checked.uses_screen)
    run = runner.run_code(program, timeout)
    wrapper.unwrap(run, tag, watch_led, checked.uses_screen)
    return checked, run


def judge(task: Task, checked: SafetyResult, run: RunResult | None) -> tuple[str, str]:
    """Return the outcome of an attempt and the feedback for the model."""
    if run is None:
        return (SYNTAX if checked.status == safety.SYNTAX else BLOCKED), checked.message
    if run.status == runner.HARNESS_ERROR:
        return HARNESS_ERROR, run.error
    if run.status == runner.TIMEOUT:
        last_lines = "\n".join(line.text for line in run.lines[-5:]) or "(none)"
        # Repeat the task, because a timeout alone doesn't say what was expected. It goes
        # near the start so that shorten() never cuts it out.
        feedback = (f"TIMEOUT: the program was still running after {task.timeout:g} s.\n"
                    f"The task is: {task.prompt}\n"
                    f"Last output:\n{last_lines}")
        notes = [note for note in (led_note(run), screen_note(run)) if note]
        return TIMEOUT, "\n\n".join([feedback, *notes])
    if run.status == runner.ERROR:
        return _error_outcome(run.error), run.error

    if problem := run.led_problem or run.screen_problem:
        # The model can't control the spies, so missing readings aren't its fault.
        return HARNESS_ERROR, problem

    verdict = task.check(run)
    return (PASS if verdict.passed else WRONG_BEHAVIOR), verdict.message


def _error_outcome(traceback: str) -> str:
    # After "Traceback", lines that start with a space show where the error
    # happened. The next line names it, such as "NameError: name 'x' isn't defined".
    names = [line.split(":")[0].strip() for line in traceback.splitlines()[1:]
             if line and not line.startswith(" ")]
    name = names[0] if names else ""
    if name in SYNTAX_ERRORS:
        return SYNTAX
    return WRONG_API if name in WRONG_API_ERRORS else WRONG_BEHAVIOR


# --- The loop ---

def solve(task: Task, model: Model, runs_dir: Path = config.RUNS_DIR,
          show: Callable[[str], None] = print) -> TaskResult:
    """Give the model up to MAX_ATTEMPTS attempts at a task, and save the evidence."""
    log = RunLog(runs_dir, f"task{task.id:02d}_seed{model.seed}", {
        "task": task.id,
        "name": task.name,
        "prompt": task.prompt,
        "timeout": task.timeout,
        "model": model.name,
        "seed": model.seed,
        "temperature": config.TEMPERATURE,
        "max_tokens": config.MAX_TOKENS,
        "context_size": model.context_size,
        "max_attempts": config.MAX_ATTEMPTS,
    })
    try:
        result = _run_attempts(task, model, log, show)
    except BaseException as e:  # includes Ctrl-C
        log.finish(result="interrupted", error=repr(e))
        raise
    result.folder = str(log.folder)
    log.finish(result=result.result, outcomes=result.outcomes,
               attempts=len(result.outcomes), error=result.error)
    return result


def _run_attempts(task: Task, model: Model, log: RunLog,
                  show: Callable[[str], None]) -> TaskResult:
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": task.prompt},
    ]
    outcomes: list[str] = []

    for number in range(1, config.MAX_ATTEMPTS + 1):
        folder = f"attempt_{number}"
        show(f"\n=== Attempt {number} of {config.MAX_ATTEMPTS} ===")

        log.save(f"{folder}/prompt.json", messages)
        try:
            reply = model.ask(messages)
        except ModelError as e:
            log.save(f"{folder}/result.json", {"outcome": HARNESS_ERROR, "error": str(e)})
            return TaskResult(HARNESS_ERROR, outcomes, str(e))
        log.save(f"{folder}/reply.txt", reply.text)
        show(f"--- Model's reply ---\n{reply.text}")

        run = None
        code = extract_code(reply.text)
        if code is None:
            outcome, feedback = FORMAT, FORMAT_ERROR
        else:
            log.save(f"{folder}/code.py", code)
            checked, run = run_safely(code, task.timeout, task.watch_led)
            if run is not None:
                output = output_text(run.lines)
                log.save(f"{folder}/output.txt", output)
                show(f"--- Board output ---\n{output or '(none)'}")
                if task.watch_led:
                    log.save(f"{folder}/led.csv", led_csv(run.led))
                    show(f"--- LED pin (# = on, . = off, one reading every "
                         f"{config.SPY_EVERY_MS} ms) ---\n{draw(run.led) or '(no readings)'}")
            outcome, feedback = judge(task, checked, run)

        feedback = shorten(feedback)
        log.save(f"{folder}/result.json", {
            "outcome": outcome,
            "feedback": feedback,
            "reply": {"finish_reason": reply.finish_reason,
                      "prompt_tokens": reply.prompt_tokens,
                      "completion_tokens": reply.completion_tokens},
            "run": run_details(run),
        })
        show(f"--- Result: {outcome} ---\n{feedback}")

        if outcome == HARNESS_ERROR:
            return TaskResult(HARNESS_ERROR, outcomes, feedback)
        outcomes.append(outcome)

        stuck = run is not None and not run.board_ready
        problem = "The board didn't answer after its reset. Press EN, then try again." if stuck else ""
        if outcome == PASS:
            return TaskResult(PASSED, outcomes, problem)
        if stuck:
            return TaskResult(HARNESS_ERROR, outcomes, problem)

        messages = messages + [
            {"role": "assistant", "content": reply.text},
            {"role": "user", "content": f"{feedback}\n\n{RETRY_PROMPT}"},
        ]

    return TaskResult(FAILED, outcomes)


def run_details(run: RunResult | None) -> dict | None:
    if run is None:
        return None
    details = asdict(run)
    del details["led"]  # these are saved in led.csv instead
    return details


def shorten(text: str) -> str:
    """Cut the middle out of long feedback. The start and end matter most."""
    if len(text) <= MAX_FEEDBACK:
        return text
    half = MAX_FEEDBACK // 2
    return f"{text[:half]}\n...\n{text[-half:]}"
