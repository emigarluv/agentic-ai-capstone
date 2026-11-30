# Forgets Pin.OUT, so the pin can't turn the LED on.
from machine import Pin
import time

led = Pin(2)
led.value(1)
time.sleep(1)
led.value(0)
