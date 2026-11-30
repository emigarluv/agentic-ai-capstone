# Blinks OSO instead of SOS: short and long are the wrong way around.
from machine import Pin
import time

led = Pin(2, Pin.OUT)
for length in [600, 600, 600, 200, 200, 200, 600, 600, 600]:
    led.on()
    time.sleep_ms(length)
    led.off()
    time.sleep_ms(200)
