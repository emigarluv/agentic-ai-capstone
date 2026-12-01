import machine
import time

led = machine.Pin(2, machine.Pin.OUT)

for i in range(1, 11):
    print(i)
    led.value(1)
    time.sleep(0.5)
    led.value(0)
    time.sleep(0.5)
