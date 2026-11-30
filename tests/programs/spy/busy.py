# Does math for a while without ever sleeping.
import time

start = time.ticks_ms()
found = 0
n = 2
while time.ticks_diff(time.ticks_ms(), start) < 3000:
    if all(n % d for d in range(2, n)):
        found += 1
    n += 1
print("done")
