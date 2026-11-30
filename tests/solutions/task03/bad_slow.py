# The right pattern, but every blink is twice as long as it should be.
from machine import Pin
import time

led = Pin(2, Pin.OUT)
for length in [400, 400, 400, 1200, 1200, 1200, 400, 400, 400]:
    led.on()
    time.sleep_ms(length)
    led.off()
    time.sleep_ms(200)
