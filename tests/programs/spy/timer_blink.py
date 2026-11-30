# Uses Timer 0 to change the LED every half second while the spy uses Timer 3.
from machine import Pin, Timer
import time

led = Pin(2, Pin.OUT, value=0)
timer = Timer(0)
timer.init(period=500, mode=Timer.PERIODIC, callback=lambda t: led.value(not led.value()))
time.sleep_ms(3200)
timer.deinit()
led.off()
