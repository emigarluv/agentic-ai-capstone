import time
import machine

led = machine.Pin(2, machine.Pin.OUT)
for i in range(5):
    print('hello')
    time.sleep(1)
