import machine
import time

led = machine.Pin(2, machine.Pin.OUT)

for _ in range(5):
    led.value(1)
    time.sleep(0.5)
    led.value(0)
    time.sleep(0.5)
