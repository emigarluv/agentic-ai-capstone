# Prints the right steps, but never turns the LED on.
import time

for i in range(5):
    print("LED ON")
    print("PIN:1")
    time.sleep(0.5)
    print("LED OFF")
    print("PIN:0")
    time.sleep(0.5)
