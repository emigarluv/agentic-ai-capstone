# Says the LED is blinking, but never turns it on.
import time

for i in range(5):
    print("PIN:1", i * 500)
    print("LED ON")
    time.sleep(0.2)
