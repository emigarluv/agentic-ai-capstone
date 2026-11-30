"""Checks that the model's reply has exactly one ```python block.

The harness never guesses which code to run. If the format is wrong, the model
gets FORMAT_ERROR as feedback and the reply counts as an attempt.
"""

FORMAT_ERROR = "FORMAT: reply with exactly one python block."


def extract_code(reply: str) -> str | None:
    """Return the code from the reply, or None if the format is wrong.

    Text before or after the block is allowed. Any other line containing ```
    is not, so a second block or a reply that was cut off is rejected.
    """
    lines = [line.rstrip() for line in reply.split("\n")]
    fences = [i for i, line in enumerate(lines) if "```" in line]
    if len(fences) != 2:
        return None

    start, end = fences
    if lines[start].lower() != "```python" or lines[end] != "```":
        return None

    # Use the original lines so the code isn't changed.
    code = "\n".join(reply.split("\n")[start + 1:end])
    return code + "\n" if code.strip() else None
