"""Settings for the whole harness, kept in one place."""

import os
from pathlib import Path

# The USB serial port. If macOS gives the board a new name, set ESP32_PORT
# instead of editing this file.
PORT = os.environ.get("ESP32_PORT", "/dev/cu.usbserial-0001")

LED_PIN = 2

# The screen's pins, SDA and SCL. They can only be used for I2C. At this speed, sending
# a picture is quick enough that the pin spy doesn't miss readings.
SCREEN_PINS = (21, 22)
SCREEN_SPEED = 400000

# Pins the model's code may use. All other pins are blocked.
ALLOWED_PINS = (LED_PIN, *SCREEN_PINS)

# Timers the model's code may use. Timer 3 is reserved for the pin spy.
ALLOWED_TIMERS = (0, 1, 2)

# The pin spy reads the LED pin every 50 ms (20 times a second). If a gap
# between readings is too long, a short blink could be missed, so the readings
# aren't trusted. Task 3's shortest blink will be 200 ms.
SPY_TIMER = 3
SPY_EVERY_MS = 50
SPY_MAX_GAP_MS = 150
SPY_MAX_END_GAP_MS = 1000  # from the last reading to a timeout, including time to send the code

# Time limits in seconds. Each task sets its own limit for the model's code;
# these two cover the harness's own work.
CONNECT_TIMEOUT = 15  # connect, soft-reset, and get ready to run code
RESET_TIMEOUT = 15    # one try at resetting the board after a run
BOOT_WAIT = 2         # wait for MicroPython to start after a hard reset

# The model, served by llama-server through its OpenAI-compatible API.
# Agent runs need this exact model file. Practice runs use prepared replies instead,
# so their results can't be mistaken for the model's.
MODEL_FILE = "qwen2.5-coder-7b-instruct-q4_k_m.gguf"
PRACTICE_MODEL = "prepared-replies"
MODEL_URL = os.environ.get("MODEL_URL", "http://localhost:8080/v1")
# The most text the model can use at once, in tokens. Start llama-server with this
# size (-c). Version 1 and the agent both check it, so their results can be compared.
CONTEXT_SIZE = 32768
MODEL_TIMEOUT = 120  # seconds to wait for one reply
TEMPERATURE = 0.2
RECOVERY_TEMPERATURE = 0.7  # used for one reply when the agent is still stuck
MAX_TOKENS = 1024    # longest reply allowed, so a rambling model can't run forever
DEFAULT_SEED = 42

MAX_ATTEMPTS = 5        # also how many times the tool agent can use submit
MAX_TOOL_REQUESTS = 15  # for the tool agent. This includes invalid requests.
MAX_BOARD_RUNS = 10     # for the tool agent. This includes runs by submit.
MAX_RUN_SECONDS = 15    # longest time for run_on_board

# The tools the agent can use in each setup.
SETUPS = {
    "A": ["run_on_board", "submit"],
    "B": ["run_on_board", "submit", "search_docs"],
    "C": ["run_on_board", "submit", "load_skill"],
    "D": ["run_on_board", "submit", "search_docs", "load_skill"],
}
DEFAULT_SETUP = "A"

# Tests set ESP32_RUNS_DIR so they don't change the real runs.
RUNS_DIR = Path(os.environ.get("ESP32_RUNS_DIR")
                or Path(__file__).resolve().parent.parent / "runs")
