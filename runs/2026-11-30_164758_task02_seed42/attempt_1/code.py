import machine
import time

led = machine.Pin(2, machine.Pin.OUT)

for _ in range(5):
    led.on()
    time.sleep(0.5)
    led.off()
    time.sleep(0.5)
