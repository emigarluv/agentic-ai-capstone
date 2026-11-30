"""Checks the model's code before it can reach the board.

The filter reads the code's structure (Python's ast module) and never runs it.
A text search would miss "from machine import reset as r", but the structure
shows that r is really machine.reset.

It mostly works from a list of what IS allowed, so a module nobody thought
about is blocked. If it can't tell whether something is safe, it blocks it.

This protects the board from model mistakes. It is not a full sandbox against
someone deliberately trying to get around it.
"""

import ast
import warnings
from dataclasses import dataclass

from harness import config

SAFE = "safe"
SYNTAX = "syntax"    # the code can't be read as Python, so it can't be checked
BLOCKED = "blocked"  # the code uses something that isn't allowed

# What the code may use. None means anything in that module is allowed.
# I2C and the OLED driver will be added with the OLED.
# PWM is left out because the pin spy may not read PWM signals correctly.
RULES = {
    "binascii": None,
    "gc": None,
    "hashlib": None,
    "math": None,
    "random": None,
    "time": None,
    "machine": {"Pin", "Timer", "unique_id"},
    "machine.Pin": {"IN", "OUT", "OPEN_DRAIN", "PULL_UP", "PULL_DOWN",
                    "IRQ_RISING", "IRQ_FALLING"},
    "machine.Timer": {"ONE_SHOT", "PERIODIC"},
    "micropython": {"const"},
    "network": {"WLAN", "STA_IF"},
    "network.WLAN": {"IF_STA"},
}
MODULES = sorted(name for name in RULES if "." not in name)
CLASSES = {name for name in RULES if "." in name}
WIFI_STATION = {"network.STA_IF", "network.WLAN.IF_STA"}

BLOCKED_NAMES = {
    # These can write files, run hidden code, or get around the checks below.
    "open", "exec", "eval", "compile", "execfile", "getattr", "setattr", "delattr",
    "globals", "locals", "vars", "type",
    # MicroPython's startup code may leave these ready to use without an import.
    # They can reach the board's files or flash memory.
    "os", "uos", "vfs", "bdev",
}
BLOCKED_ATTRIBUTES = {
    "connect",  # joins a Wi-Fi network
    "board",    # Pin.board can reach any pin by name
}


@dataclass
class SafetyResult:
    status: str
    message: str = ""  # feedback for the model

    @property
    def safe(self) -> bool:
        return self.status == SAFE


def check_code(code: str) -> SafetyResult:
    """Check code without running it. Only SAFE code may be sent to the board."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            tree = ast.parse(code)
        problems = _Checker(tree).find_problems()
    except SyntaxError as e:
        return SafetyResult(SYNTAX, f"SYNTAX line {e.lineno or 1}: {e.msg}")
    except (ValueError, RecursionError, MemoryError):
        return SafetyResult(BLOCKED, "BLOCKED: the code is too complex to check.")

    if problems:
        return SafetyResult(BLOCKED, "\n".join(
            f"BLOCKED line {line}: {text}" for line, text in sorted(problems)))
    return SafetyResult(SAFE)


def _real_module(name: str) -> str:
    """MicroPython also accepts older names such as utime for time."""
    return name[1:] if name.startswith("u") and name[1:] in MODULES else name


class _Checker:
    def __init__(self, tree: ast.Module):
        self.nodes = list(ast.walk(tree))
        self.parents = {child: node for node in self.nodes
                        for child in ast.iter_child_nodes(node)}
        self.problems: set[tuple[int, str]] = set()

        # What each imported name really means, such as {"r": {"machine.reset"}}.
        # MicroPython understands @micropython.viper (raw memory access) even
        # without an import, so that name is always tracked.
        self.imports: dict[str, set[str]] = {"micropython": {"micropython"}}

    def find_problems(self) -> set[tuple[int, str]]:
        # Read every import first, because a function can use a later import.
        for node in self.nodes:
            if isinstance(node, ast.Import):
                self._check_import(node)
            elif isinstance(node, ast.ImportFrom):
                self._check_import_from(node)
        self.numbers = self._find_fixed_numbers()

        for node in self.nodes:
            if isinstance(node, ast.Name):
                self._check_name(node)
            elif isinstance(node, ast.Attribute):
                self._check_attribute(node)
            elif isinstance(node, ast.Call):
                self._check_call(node)
        return self.problems

    def _block(self, node: ast.AST, text: str):
        self.problems.add((node.lineno, text))

    # --- Imports ---

    def _check_module(self, node, name: str) -> bool:
        if _real_module(name) in MODULES:
            return True
        self._block(node, f"module '{name}' is not allowed. "
                          f"Allowed modules: {', '.join(MODULES)}.")
        return False

    def _check_import(self, node: ast.Import):
        for item in node.names:
            if self._check_module(node, item.name):
                self.imports.setdefault(item.asname or item.name, set()).add(
                    _real_module(item.name))

    def _check_import_from(self, node: ast.ImportFrom):
        name = "." * node.level + (node.module or "")
        if not self._check_module(node, name):
            return
        module = _real_module(name)
        for item in node.names:
            if item.name == "*":
                self._block(node, f"'from {name} import *' is not allowed. "
                                  "Import each name you need.")
                continue
            self._check_member(node, module, item.name)
            self.imports.setdefault(item.asname or item.name, set()).add(
                f"{module}.{item.name}")

    # --- Names and attributes ---

    def _meanings(self, node: ast.AST) -> set[str]:
        """What an expression could refer to, such as {"machine.Pin"}."""
        if isinstance(node, ast.Name):
            return self.imports.get(node.id, set())
        if isinstance(node, ast.Attribute):
            return {f"{base}.{node.attr}" for base in self._meanings(node.value)}
        return set()

    def _check_member(self, node, owner: str, member: str):
        allowed = RULES.get(owner)
        if allowed is not None and member not in allowed:
            self._block(node, f"{owner}.{member} is not allowed. "
                              f"Allowed from {owner}: {', '.join(sorted(allowed))}.")

    def _check_name(self, node: ast.Name):
        if node.id in BLOCKED_NAMES or (node.id.startswith("__") and node.id != "__name__"):
            self._block(node, f"'{node.id}' is not allowed.")
        self._check_direct_use(node)

    def _check_attribute(self, node: ast.Attribute):
        if node.attr in BLOCKED_ATTRIBUTES or (
                node.attr.startswith("__") and node.attr != "__init__"):
            self._block(node, f"'.{node.attr}' is not allowed.")

        owners = self._meanings(node.value)
        for owner in owners:
            self._check_member(node, owner, node.attr)
        if owners and not isinstance(node.ctx, ast.Load):
            self._block(node, "changing an imported module or class is not allowed.")
        self._check_direct_use(node)

    def _check_direct_use(self, node):
        """Block copies such as "P = Pin", because P(4) would skip the pin check."""
        if not isinstance(node.ctx, ast.Load):
            return
        parent = self.parents.get(node)
        if isinstance(parent, ast.Attribute):
            return  # machine.Pin or Pin.OUT, checked in _check_attribute
        called = isinstance(parent, ast.Call) and parent.func is node
        for meaning in self._meanings(node):
            if RULES.get(meaning) is None:
                continue  # no limits to get around
            if not (called and meaning in CLASSES):
                self._block(node, f"use {meaning} directly. "
                                  "Don't copy it, pass it to a function, or subclass it.")

    # --- Calls: pin, timer, and Wi-Fi rules ---

    def _check_call(self, node: ast.Call):
        for keyword in node.keywords:
            if keyword.arg == "hold":
                # A held pin can keep its state through a reset.
                self._block(node, "'hold=' is not allowed.")
            elif keyword.arg is None:
                self._block(node, "'**' in a call is not allowed. Write each argument out.")

        meanings = self._meanings(node.func)
        if "machine.Pin" in meanings:
            self._check_number(node, "Pin", "LED", config.ALLOWED_PINS)
        if "machine.Timer" in meanings:
            self._check_number(node, "Timer", "TIMER_ID", config.ALLOWED_TIMERS)
        if "network.WLAN" in meanings:
            self._check_wifi(node)

    def _check_number(self, node: ast.Call, name: str, example: str, allowed: tuple):
        number = self._fixed_number(node.args[0]) if node.args else None
        if number in allowed:
            return
        choices = ", ".join(map(str, allowed))
        if number is None:
            self._block(node, f"the first value in {name}(...) must be one of {choices}, "
                              f"or a name set only once, such as {example} = {allowed[0]}.")
        else:
            self._block(node, f"{name} {number} is not allowed. Use one of: {choices}.")

    def _check_wifi(self, node: ast.Call):
        if not node.args and not node.keywords:
            return  # WLAN() uses station mode by default
        meanings = self._meanings(node.args[0]) if len(node.args) == 1 else set()
        if node.keywords or not meanings or not meanings <= WIFI_STATION:
            self._block(node, "use network.WLAN(network.STA_IF). "
                              "Other Wi-Fi modes are not allowed.")

    # --- Working out fixed numbers, such as LED = 2 ---

    def _literal_number(self, node: ast.AST | None) -> int | None:
        # type(...) is int leaves out True and False, which Python counts as numbers.
        if isinstance(node, ast.Constant) and type(node.value) is int:
            return node.value
        if (isinstance(node, ast.Call) and len(node.args) == 1 and not node.keywords
                and self._meanings(node.func) == {"micropython.const"}):
            return self._literal_number(node.args[0])
        return None

    def _fixed_number(self, node: ast.AST) -> int | None:
        if isinstance(node, ast.Name):
            return self.numbers.get(node.id)
        return self._literal_number(node)

    def _find_fixed_numbers(self) -> dict[str, int]:
        """Find names that are set exactly once in the whole program, to a number.

        If a name is set twice, the filter can't be sure which value Pin() gets.
        """
        times_set: dict[str, int] = {}
        values: dict[str, int] = {}

        for node in self.nodes:
            for name in _names_set_by(node):
                times_set[name] = times_set.get(name, 0) + 1
            if isinstance(node, (ast.Assign, ast.AnnAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                number = self._literal_number(node.value)
                for target in targets:
                    if isinstance(target, ast.Name) and number is not None:
                        values[target.id] = number
        return {name: n for name, n in values.items() if times_set[name] == 1}


def _names_set_by(node: ast.AST) -> list[str]:
    """Every way one piece of code can give a name a value (or delete it)."""
    if isinstance(node, ast.Name):  # =, +=, for, with, :=, del
        return [] if isinstance(node.ctx, ast.Load) else [node.id]
    if isinstance(node, ast.arg):
        return [node.arg]
    if isinstance(node, ast.alias):  # import
        return [node.asname or node.name]
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef,
                         ast.ExceptHandler, ast.MatchAs, ast.MatchStar)):
        return [node.name] if node.name else []
    if isinstance(node, ast.MatchMapping):
        return [node.rest] if node.rest else []
    return []
