"""Step 8 check: can the ESP32 find the screen?

This needs the real board and screen, but not the model. It only looks for the screen,
so the screen stays dark. The code runs from RAM, and nothing is saved on the board.
From the project folder, run:
    esp-venv/bin/python -m tests.check_screen

Exit codes: 0 = found, 1 = not found, 2 = the test couldn't finish.
"""

import sys

from harness import config, runner

SDA, SCL = 21, 22
ADDRESSES = {0x3C, 0x3D}  # the two addresses this kind of screen can use

FIND_SCREEN = f"""
from machine import I2C, Pin

# Most of these screens have resistors that keep both wires at 1 when they have power.
# PULL_DOWN is weaker, so a 0 can mean that a wire or the power isn't connected.
for name, number in (("SDA", {SDA}), ("SCL", {SCL})):
    print(name, Pin(number, Pin.IN, Pin.PULL_DOWN).value())

i2c = I2C(0, sda=Pin({SDA}), scl=Pin({SCL}), freq=100000)
print("FOUND", *i2c.scan())
"""

UNPLUG = "Unplug USB before you touch any wires."


def main() -> int:
    print("Looking for the screen...")
    run = runner.run_code(FIND_SCREEN, timeout=15)
    lines = [line.text for line in run.lines]
    if run.status == runner.HARNESS_ERROR or not run.board_ready:
        print(f"STOPPED: the board on {config.PORT} isn't answering. {run.error}\n"
              "If the power light is off or anything is hot, unplug USB now. Otherwise, "
              "close other programs that use the board, press EN, and try again.")
        return 2

    values = dict(line.split(" ", 1) for line in lines if line.startswith(("SDA ", "SCL ")))
    print(f"SDA: {values.get('SDA', 'not read')}  SCL: {values.get('SCL', 'not read')}  "
          "(both are usually 1 when the screen is connected)")
    found = next((line.split()[1:] for line in lines if line.startswith("FOUND")), None)
    if run.status != runner.OK or found is None:
        print(f"STOPPED: the test didn't finish ({run.status}). {run.error}\n{UNPLUG}")
        return 2

    addresses = {int(address) for address in found}
    names = ", ".join(hex(address) for address in sorted(addresses)) or "none"
    print(f"Addresses found: {names}")
    if len(addresses) == 1 and addresses <= ADDRESSES:
        print("PASS: the ESP32 found the screen. It's normal that the screen is dark.")
        return 0
    if addresses:
        print(f"FAIL: expected only 0x3c or 0x3d. {UNPLUG}")
    else:
        print(f"FAIL: the ESP32 didn't find the screen. {UNPLUG}\n"
              "Then check the rows, all 4 labels, and that each wire is secure.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
