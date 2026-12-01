"""Step 9.2 check: do both MCP tools work on the real board, without a model?

From the project folder, run:
    esp-venv/bin/python -m tests.check_tools
"""

import asyncio
import sys
from pathlib import Path

from harness.mcp_client import connect

SOLUTIONS = Path(__file__).parent / "solutions" / "task02"
GOOD = (SOLUTIONS / "good.py").read_text()
SLOW = (SOLUTIONS / "bad_slow.py").read_text()
ENDLESS = GOOD.replace("for i in range(5):", "while True:")

failures = 0


def check(name, passed):
    global failures
    print(f"  {'PASS' if passed else 'FAIL'}: {name}")
    failures += not passed


async def use(session, tool, **inputs):
    reply = await session.call_tool(tool, inputs)
    result = reply.structuredContent
    if result is None:
        print(f"\nSTOPPED: {tool} didn't return a result: {reply.content}")
        sys.exit(1)
    print(f"\n=== {tool}: {result['outcome']} ===\n{result['message']}")
    print(f"(board runs left: {result['board_runs_left']}, "
          f"submissions left: {result['submissions_left']}, over: {result['run_over']})")
    if result["outcome"] == "harness_error":
        print("\nSTOPPED: check the USB cable, close other programs using the port, "
              "press EN on the board, then try again.")
        sys.exit(1)
    return result


async def main():
    print("This takes about 1 minute.")
    async with connect(2) as session:
        tools = sorted(tool.name for tool in (await session.list_tools()).tools)
        check("the server offers two tools", tools == ["run_on_board", "submit"])

        r = await use(session, "run_on_board", code=GOOD, seconds=8)
        check("it says what the LED did", r["outcome"] == "finished"
              and "LED: 5 blinks, about 1 second apart." in r["message"])
        check("it used one board run", r["board_runs_left"] == 9)

        r = await use(session, "run_on_board", code="from machine import Pin\nPin(4)", seconds=5)
        check("a blocked pin doesn't use a board run",
              r["outcome"] == "blocked" and r["board_runs_left"] == 9)

        r = await use(session, "run_on_board", code="print('before')\nprint(1 / 0)", seconds=5)
        check("a crash shows the output, error, and line", r["outcome"] == "error" and all(
            text in r["message"] for text in ("before", "line 2", "ZeroDivisionError")))

        r = await use(session, "run_on_board", code=ENDLESS, seconds=4)
        check("a timeout says what the LED did", r["outcome"] == "timeout"
              and "LED before the timeout: 4 blinks, about 1 second apart." in r["message"])
        check("a cut off spy line isn't shown as output", "Output:\n(none)\n" in r["message"])

        r = await use(session, "submit", code=SLOW)
        check("a wrong answer gets feedback", r["outcome"] == "wrong_behavior"
              and "FAIL: expected the LED to blink at 1 Hz" in r["message"])
        check("it used one board run and one submission",
              (r["board_runs_left"], r["submissions_left"]) == (6, 4))

        r = await use(session, "submit", code=GOOD)
        check("a correct answer passes and ends the run", r["outcome"] == "pass" and r["run_over"])

        r = await use(session, "run_on_board", code=GOOD, seconds=8)
        check("no tool works after a pass", r["outcome"] == "run_over")

    async with connect(1) as session:
        r = await use(session, "run_on_board", code="print('hello')", seconds=5)
        check("a new server starts new limits, and task 1 has no LED note",
              r["board_runs_left"] == 9 and r["message"] == "Output:\nhello")

    print(f"\n{'ALL CHECKS PASSED' if failures == 0 else f'{failures} CHECK(S) FAILED'}")


if __name__ == "__main__":
    asyncio.run(main())
    sys.exit(1 if failures else 0)
