# Turns the LED on 5 times: half a second on, then half a second off.
from machine import Pin
import time

led = Pin(2, Pin.OUT)
for i in range(5):
    led.on()
    time.sleep(0.5)
    led.off()
    time.sleep(0.5)
