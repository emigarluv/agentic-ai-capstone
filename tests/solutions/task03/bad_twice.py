# Correct, but sends SOS two times instead of one.
from machine import Pin
import time

led = Pin(2, Pin.OUT)
for length in [200, 200, 200, 600, 600, 600, 200, 200, 200] * 2:
    led.on()
    time.sleep_ms(length)
    led.off()
    time.sleep_ms(200)
