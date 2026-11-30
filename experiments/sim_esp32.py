"""A simulated ESP32 with a pretend clock, so a 15-second run takes a moment.

sim_board.py starts this file inside a macOS sandbox that blocks file changes
and network access. It's only an approximation: the real board has the final say.
Exit codes: 0 = finished, 1 = error, 99 = still running at the time limit.
"""
import os, sys, types, traceback
limit = int(float(sys.argv[1]) * 1000); program = sys.stdin.read()
# Pretend the board has been on for 10 minutes. Its clocks keep counting through
# soft resets, so they don't start at 0 for each program.
UPTIME = 600_000  # ms
now = 0.0; timers = {}; pin = {"mode": "in", "v": 0}
def advance(ms):
    global now
    end = now + max(0, ms)
    while True:
        due = min(((t["next"], k) for k, t in timers.items() if t["next"] <= end), default=None)
        stop = due[0] if due else end
        if stop > limit: now = limit; sys.stdout.flush(); os._exit(99)
        now = max(now, stop)
        if not due: return
        t = timers[due[1]]
        if t["mode"] == 1: t["next"] += t["period"]
        else: del timers[due[1]]
        t["cb"](t["obj"])
class Pin:
    IN, OUT, OPEN_DRAIN, PULL_UP, PULL_DOWN, IRQ_RISING, IRQ_FALLING = 1, 3, 7, 2, 1, 1, 2
    def __init__(self, n, mode=None, pull=None, *, value=None):
        self.n = n
        if mode is not None or pull is not None or value is not None: self.init(mode, pull, value=value)
    def init(self, mode=None, pull=None, *, value=None):
        if self.n == 2:
            if value is not None: pin["v"] = int(bool(value))
            if mode is not None: pin["mode"] = "out" if mode in (3, 7) else "in"
    def value(self, *v):
        if v:
            if self.n == 2: pin["v"] = int(bool(v[0]))
            return None
        return pin["v"] if self.n == 2 and pin["mode"] == "out" else 0
    __call__ = value
    def on(self): self.value(1)
    def off(self): self.value(0)
    def toggle(self): pin["v"] ^= 1
class Timer:
    ONE_SHOT, PERIODIC = 0, 1
    def __init__(self, n, **k):
        self.n = n
        if k: self.init(**k)
    def init(self, *, mode=1, period=-1, freq=-1, callback=None):
        p = 1000 / freq if freq != -1 else period
        timers[self.n] = {"next": now + p, "period": p, "mode": mode, "cb": callback, "obj": self}
    def deinit(self): timers.pop(self.n, None)
def mod(name, **k):
    m = types.ModuleType(name); m.__dict__.update(k); sys.modules[name] = sys.modules["u" + name] = m
def tick(): advance(0.02); return int(UPTIME + now)
mod("machine", Pin=Pin, Timer=Timer, unique_id=lambda: b"123456")
mod("time", sleep=lambda s: advance(s * 1000), sleep_ms=advance, sleep_us=lambda u: advance(u / 1000), ticks_ms=tick,
    ticks_us=lambda: (tick(), int((UPTIME + now) * 1000))[1], ticks_diff=lambda a, b: a - b, ticks_add=lambda a, b: a + b,
    time=lambda: (tick(), int((UPTIME + now + 300) / 1000))[1])
mod("micropython", const=lambda x: x)
try:
    exec(compile(program, "<stdin>", "exec"), {"__name__": "__main__"})
except BaseException as e:
    print("Traceback (most recent call last):")
    for f in traceback.extract_tb(e.__traceback__):
        if f.filename in ("<stdin>", "<string>"): print(f'  File "{f.filename}", line {f.lineno}, in {f.name}')
    message = str(e).replace("is not defined", "isn't defined")  # MicroPython's wording
    print(f"{type(e).__name__}: {message}")
    sys.stdout.flush(); os._exit(1)
sys.stdout.flush(); os._exit(0)
