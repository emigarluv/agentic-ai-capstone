"""Step 4 check: do the run file and MCP tools work on the real board, without a model?

It uses a temporary folder, so it doesn't change the real runs. Close Langflow's board
run first, because this uses the same board. From the project folder, run:
    esp-venv/bin/python -m tests.check_tools
"""

import asyncio
import sys
import tempfile
import time
from pathlib import Path

from harness import config, runfile, runner
from harness.mcp_client import connect
from tasks import TASKS
from tests.run_helpers import DETAILS

SOLUTIONS = Path(__file__).parent / "solutions" / "task02"
GOOD = (SOLUTIONS / "good.py").read_text()
SLOW = (SOLUTIONS / "bad_slow.py").read_text()
ENDLESS = GOOD.replace("for i in range(5):", "while True:")
LED_5 = "LED: 5 blinks, about 1 second apart."

failures = 0


def check(name, passed):
    global failures
    print(f"  {'PASS' if passed else 'FAIL'}: {name}")
    failures += not passed


def start(task):
    return runfile.create_run(TASKS[task], config.DEFAULT_SEED, config.PRACTICE_MODEL,
                              runner.recover_board)


def save(tool, **inputs):
    """Save a request the way Coder Model does. Return its inputs, including the ID."""
    run = runfile.active_run()
    number = run.save_prompt([])
    request_id = run.save_valid_reply(number, "(no model)", DETAILS, tool, inputs)
    return {"request_id": request_id, **inputs}


async def send(session, tool, inputs):
    reply = await session.call_tool(tool, inputs)
    result = reply.structuredContent
    if result is None:
        print(f"\nSTOPPED: {tool} didn't return a result: {reply.content}")
        sys.exit(1)
    print(f"\n=== {tool}: {result['outcome']} ===\n{result['message']}")
    if result["outcome"] == "harness_error":
        print("\nSTOPPED: check the USB cable, close other programs using the port, "
              "press EN on the board, then try again.")
        sys.exit(1)
    return result


async def use(session, tool, **inputs):
    return await send(session, tool, save(tool, **inputs))


async def check_one_server():
    start(2)
    async with connect() as session:
        r = await use(session, "run_on_board", code=GOOD, seconds=8)
        check("it says what the LED did", r["outcome"] == "finished" and LED_5 in r["message"])
        check("it used one tool request and one board run",
              (r["tool_requests_left"], r["board_runs_left"]) == (14, 9))

        r = await use(session, "run_on_board", code="from machine import Pin\nPin(4)", seconds=5)
        check("a blocked pin doesn't use a board run",
              r["outcome"] == "blocked" and r["board_runs_left"] == 9)

        r = await use(session, "run_on_board", code="print('before')\nprint(1 / 0)", seconds=5)
        check("a crash shows the output, error, and line", r["outcome"] == "error" and all(
            text in r["message"] for text in ("before", "line 2", "ZeroDivisionError")))

        r = await use(session, "run_on_board", code=ENDLESS, seconds=4)
        check("a timeout says what the LED did", r["outcome"] == "timeout"
              and "LED before the timeout: 4 blinks, about 1 second apart." in r["message"])


async def check_restarted_server():
    """This server is new, so the limits have to come from the run file."""
    async with connect() as session:
        r = await use(session, "submit", code=SLOW)
        check("a wrong answer gets feedback", r["outcome"] == "wrong_behavior"
              and "FAIL: expected the LED to blink at 1 Hz" in r["message"])
        check("the limits stayed the same after the server restarted",
              (r["tool_requests_left"], r["board_runs_left"], r["submissions_left"])
              == (10, 6, 4))

        request = save("submit", code=GOOD)
        r = await send(session, "submit", request)
        check("a correct answer passes and ends the run",
              r["outcome"] == "pass" and r["run_over"])

        began = time.monotonic()
        again = await send(session, "submit", request)
        check("a repeated request gets the saved result without running again",
              again == r and time.monotonic() - began < 2)

        r = await use(session, "run_on_board", code=GOOD, seconds=8)
        check("no tool works after a pass", r["outcome"] == "run_over")

    folder = runfile.active_run().folder / "request_06"
    names = {"prompt.json", "reply.txt", "model.json", "code.py", "output.txt", "led.csv",
             "result.json"}
    check("the evidence has every file", {p.name for p in folder.iterdir()} == names)


async def check_two_servers():
    run = start(2)
    check("a new run starts with new limits", set(run.read()["used"].values()) == {0})
    request = save("run_on_board", code=GOOD, seconds=8)
    print("\nSending the same request to two servers at the same time...")
    async with connect() as one, connect() as two:
        results = await asyncio.gather(send(one, "run_on_board", request),
                                       send(two, "run_on_board", request))
    check("both servers got the same result", results[0] == results[1])
    check("the code only ran once",
          results[0]["board_runs_left"] == 9 and LED_5 in results[0]["message"])


async def main():
    print("This takes about 1 minute.")
    await check_one_server()
    await check_restarted_server()
    await check_two_servers()
    print(f"\n{'ALL CHECKS PASSED' if failures == 0 else f'{failures} CHECK(S) FAILED'}")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        config.RUNS_DIR = Path(folder) / "runs"
        asyncio.run(main())
    sys.exit(1 if failures else 0)
