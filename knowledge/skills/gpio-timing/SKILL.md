---
name: gpio-timing
description: How to control a pin and time what it does.
---

# Control a pin and time what it does

1. Put every import at the top, before any code that uses it. If an error says a name
   isn't defined, its import may be missing or too low in the program.
2. `import machine` lets you use `machine.Pin`. `from machine import Pin` lets you use
   `Pin`. Use the name that matches your import.
3. Set up an output pin once: `pin = Pin(number, Pin.OUT)`.
4. `pin.on()` turns the pin on, and `pin.off()` turns it off.
5. For waits, `import time`. Then use `time.sleep(seconds)` or
   `time.sleep_ms(milliseconds)`.
6. A pin stays on or off until your code changes it. A wait doesn't change the pin.
7. The time on plus the time off is one full cycle.
8. If you need different lengths, write a function that takes the length as an input.
9. Turn the pin off before the program ends.
