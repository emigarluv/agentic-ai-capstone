# Also 1 Hz: one blink every second, with the LED on for only part of it.
from machine import Pin
import time

led = Pin(2, Pin.OUT)
for i in range(5):
    led.on()
    time.sleep(0.2)
    led.off()
    time.sleep(0.8)
