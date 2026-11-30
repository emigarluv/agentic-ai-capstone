# A common mistake: 1 second on and 1 second off is one blink every 2 seconds.
from machine import Pin
import time

led = Pin(2, Pin.OUT)
for i in range(5):
    led.on()
    time.sleep(1)
    led.off()
    time.sleep(1)
