# The pin spy. This runs on the ESP32, not on the Mac.
#
# The harness sends it with the model's code, and both run from RAM. Nothing is
# saved on the board. A hardware timer reads the LED pin many times a second and
# prints what it sees, so the checker doesn't have to trust the model's prints.
#
# Each line starts with an invisible character and a random tag that changes every
# run. For example:
#     3f9a1c0e PIN:1 350      350 ms after the start, the pin was on
#     3f9a1c0e END 103        the program ended after 103 readings

import machine
import time


def run_with_spy(code, tag, pin_number, timer_number, every_ms):
    # No Pin.OUT or Pin.IN here, so this only reads the pin. If the spy set up
    # the pin, it could hide a mistake in the model's code.
    pin = machine.Pin(pin_number)
    start = time.ticks_ms()
    count = 0
    watching = True

    def report():
        nonlocal count
        count += 1
        print(tag, "PIN:%d" % pin.value(), time.ticks_diff(time.ticks_ms(), start))

    def on_timer(timer):
        # A last timer call can still be waiting after the timer stops. Ignore it.
        if watching:
            report()

    report()  # the pin before the model's code starts
    timer = machine.Timer(timer_number)
    timer.init(period=every_ms, mode=machine.Timer.PERIODIC, callback=on_timer)
    try:
        # The model's code gets its own empty set of names, so it can't see the
        # spy or the board's startup names, such as bdev and vfs.
        exec(code, {"__name__": "__main__"})
    finally:
        # This runs even if the model's code crashes.
        watching = False
        timer.deinit()
        report()  # the pin after the model's code ends
        print(tag, "END", count)
