from machine import Pin
import time

led = Pin(2, Pin.OUT)
for number in range(1, 11):
    print(number, end=" ")
    led.on()
    time.sleep(0.5)
    led.off()
    time.sleep(0.5)
