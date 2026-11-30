# Never finishes. The LED turns on and should turn off after the reset.
from machine import Pin
import time
Pin(2, Pin.OUT).value(1)
while True:
    print("still running")
    time.sleep(0.5)
