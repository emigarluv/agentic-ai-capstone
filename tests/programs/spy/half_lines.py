# Prints each line in two parts, so spy readings land in the middle of it.
import time

for i in range(3):
    print("hel", end="")
    time.sleep(0.2)
    print("lo")
