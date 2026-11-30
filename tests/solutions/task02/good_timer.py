# Also 1 Hz: a timer changes the LED every half second.
from machine import Pin, Timer
import time

led = Pin(2, Pin.OUT, value=0)
timer = Timer(0)
timer.init(period=500, mode=Timer.PERIODIC, callback=lambda t: led.value(not led.value()))
time.sleep_ms(5200)
timer.deinit()
led.off()
