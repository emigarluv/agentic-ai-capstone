# Runs for 5 seconds, but blinks twice per second.
from machine import Pin
import time

led = Pin(2, Pin.OUT)
for i in range(10):
    led.on()
    time.sleep(0.25)
    led.off()
    time.sleep(0.25)
