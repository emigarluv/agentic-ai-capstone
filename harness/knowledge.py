"""Searches the saved documents and loads skills.

This only reads files in knowledge/. The text is information for the model, not
instructions for our code. The safety filter still checks all of the model's code, so
nothing in a document or skill can make blocked code run.
"""

import math
import re
from collections import Counter
from pathlib import Path

FOLDER = Path(__file__).resolve().parent.parent / "knowledge"
MAX_PASSAGES = 3
MAX_LENGTH = 700  # characters in one passage
HEADING = re.compile(r"([=\-~^\"'*+#])\1{2,}\s*")  # the line under a title

# The usual BM25 settings. K1 limits how much it helps to repeat a word. B makes long
# passages count a little less.
K1, B = 1.5, 0.75


def search(query: str) -> list[str]:
    """Return the best matching passages, up to MAX_PASSAGES, with the best first.

    BM25 gives a passage a higher score if it has more of the query's words. Rare words
    count more than common ones.
    """
    passages = [p for path in sorted((FOLDER / "docs").glob("*.rst"))
                for p in split(path.read_text(encoding="utf-8"))]
    if not passages:
        raise FileNotFoundError("There are no documents in knowledge/docs.")
    counts = [Counter(words(p)) for p in passages]
    lengths = [sum(count.values()) for count in counts]
    average = sum(lengths) / len(lengths)

    scores = [0.0] * len(passages)
    for word in set(words(query)):
        found_in = sum(word in count for count in counts)
        rarity = math.log(1 + (len(passages) - found_in + 0.5) / (found_in + 0.5))
        for i, count in enumerate(counts):
            times = count[word]
            scores[i] += (rarity * times * (K1 + 1)
                          / (times + K1 * (1 - B + B * lengths[i] / average)))
    best = sorted(range(len(passages)), key=lambda i: -scores[i])[:MAX_PASSAGES]
    return [passages[i] for i in best if scores[i] > 0]


def has_documents() -> bool:
    return any((FOLDER / "docs").glob("*.rst"))


def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def split(text: str) -> list[str]:
    """Split a document into short passages that start with their section's title."""
    lines = [line.rstrip() for line in text.split("\n")
             if not line.startswith((".. _", ".. image::", ".. currentmodule::"))]
    sections, title, body = [], "", []
    for i, line in enumerate(lines):
        if i and lines[i - 1] and HEADING.fullmatch(line):
            sections.append((title, body[:-1]))  # the last line was the new title
            title, body = lines[i - 1], []
        else:
            body.append(line)
    sections.append((title, body))

    passages = []
    for title, body in sections:
        part = ""
        for line in body:
            if part.strip() and len(title) + len(part) + len(line) + 2 > MAX_LENGTH:
                passages.append(f"{title}\n{part.strip()}")
                part = ""
            part += line[:MAX_LENGTH - len(title) - 2] + "\n"
        if part.strip():
            passages.append(f"{title}\n{part.strip()}")
    return passages


def skill_names() -> list[str]:
    return sorted(path.parent.name for path in (FOLDER / "skills").glob("*/SKILL.md"))


def load_skill(name: str) -> str | None:
    """Return a skill's guide, or None if it isn't on the list."""
    if name not in skill_names():  # this also blocks names like "../../secret"
        return None
    text = (FOLDER / "skills" / name / "SKILL.md").read_text(encoding="utf-8")
    return text.split("---", 2)[2].strip()  # leave out the name and description
