# The screen spy. This runs on the ESP32, not on the Mac.
#
# The harness sends it with the screen driver and the model's code. They all run from
# RAM, and nothing is saved on the board. Each time the screen's picture changes, the
# spy prints the text it should show. It can't see the screen itself.
#
# Each line starts with the same kind of tag as the pin spy's lines. For example:
#     3f9a1c0e SCREEN 120 [["HELLO", 0, 0]]    120 ms after the start, HELLO was at (0, 0)
#     3f9a1c0e SCREENS 2                       the spy printed 2 SCREEN lines

import framebuf
import json
import sys
import time

MAX_TEXTS = 50  # so a program that keeps adding text can't use up the memory


def is_visible(screen, text, x, y):
    # Check the real pixels, because text can be erased or covered after it's drawn.
    width = 8 * len(text)  # each character is 8 x 8 pixels
    if x < 0 or y < 0 or x + width > screen.width or y + 8 > screen.height:
        return False  # part of it is off the screen
    real, expected = bytearray(width), bytearray(width)
    framebuf.FrameBuffer(real, width, 8, framebuf.MONO_VLSB).blit(screen, -x, -y)
    drawing = framebuf.FrameBuffer(expected, width, 8, framebuf.MONO_VLSB)
    for color in (1, 0):  # light text on dark, then dark text on light
        drawing.fill(1 - color)
        drawing.text(text, 0, 0, color)
        if real == expected:
            return True
    return False


def add_screen(driver, tag):
    # Load the real driver, then let the model import our version of its screen class.
    # Return a function to call when the model's code ends.
    names = {"__name__": "ssd1306"}
    exec(compile(driver, "ssd1306.py", "exec"), names)
    start = time.ticks_ms()
    count = 0

    def report(texts):
        nonlocal count
        count += 1
        ms = time.ticks_diff(time.ticks_ms(), start)
        print(tag, "SCREEN", ms, json.dumps(texts))

    class SSD1306_I2C(names["SSD1306_I2C"]):
        def __init__(self, *args, **kwargs):
            self._drawn = []  # text that may be in the next picture
            self._shown = []  # text in the picture the screen has now
            self._on = True
            super().__init__(*args, **kwargs)  # this also calls show()

        def text(self, *args):
            super().text(*args)
            item = list(args[:3])
            text = item[0]
            if (isinstance(text, str) and text.strip()
                    and all(" " <= c <= "~" for c in text) and item not in self._drawn):
                self._drawn.append(item)
                if len(self._drawn) > MAX_TEXTS:
                    self._drawn.pop(0)

        def show(self):
            # If the screen doesn't answer, this raises an error and nothing is reported.
            super().show()
            self._drawn = [item for item in self._drawn if is_visible(self, *item)]
            self._shown = list(self._drawn)
            report(self._shown if self._on else [])

        def poweroff(self):
            super().poweroff()
            self._on = False
            report([])

        def poweron(self):
            super().poweron()
            self._on = True
            report(self._shown)

    # MicroPython looks here first, so "import ssd1306" doesn't need a saved file.
    class ssd1306:
        pass

    ssd1306.SSD1306_I2C = SSD1306_I2C
    sys.modules["ssd1306"] = ssd1306

    def finish():
        print(tag, "SCREENS", count)

    return finish
