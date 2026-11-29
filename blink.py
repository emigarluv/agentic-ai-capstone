from machine import Pin
import time

led = Pin(2, Pin.OUT)

for i in range(5):
    led.value(1)
    print("ON", i + 1)
    time.sleep(0.5)
    led.value(0)
    print("OFF", i + 1)
    time.sleep(0.5)

print("done")