import machine
import time

led = machine.Pin(2, machine.Pin.OUT)

for _ in range(3):
    led.on()
    time.sleep(2)
    led.off()
    time.sleep(2)

print('done')
