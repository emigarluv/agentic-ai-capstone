# The right blinks, but the LED is off for only 20 ms between them.
from machine import Pin
import time

led = Pin(2, Pin.OUT)
for length in [200, 200, 200, 600, 600, 600, 200, 200, 200]:
    led.on()
    time.sleep_ms(length)
    led.off()
    time.sleep_ms(20)
