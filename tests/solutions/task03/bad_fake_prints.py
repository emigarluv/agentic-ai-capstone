# Prints the right pattern, but never turns the LED on.
import time

for signal in "...---...":
    print("short" if signal == "." else "long")
    time.sleep_ms(200 if signal == "." else 600)
    time.sleep_ms(200)
