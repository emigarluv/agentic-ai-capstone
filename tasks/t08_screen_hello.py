"""Task 8: show "HELLO" on the screen, and leave it there.

The checker uses the screen spy's last reading. It ignores anything printed. The word
must be drawn with one text() call, because the spy reports each call by itself.
"""

from harness.runner import RunResult
from tasks.base import Task, Verdict, fail
from tasks.screen import describe_pictures, find_pictures, words

TEXT = "HELLO"


def check(run: RunResult) -> Verdict:
    pictures = find_pictures(run.screens)
    if not pictures or [text.strip() for text in words(pictures[-1])] != [TEXT]:
        return fail(f'only "{TEXT}" on the screen when the program ends',
                    describe_pictures(pictures))
    return Verdict(True)


TASK = Task(
    id=8,
    name="screen_hello",
    prompt='Show "HELLO" on the screen. Leave it there when the program ends.',
    timeout=10,
    check=check,
)
