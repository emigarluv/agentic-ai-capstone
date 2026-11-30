# Also correct: written with functions, with a longer gap between letters.
from machine import Pin
import time

led = Pin(2, Pin.OUT)


def blink(seconds):
    led.value(1)
    time.sleep(seconds)
    led.value(0)
    time.sleep(0.2)


for letter in ("...", "---", "..."):
    for signal in letter:
        blink(0.2 if signal == "." else 0.6)
    time.sleep(0.4)
