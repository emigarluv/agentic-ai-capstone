import time
led = machine.Pin(2, machine.Pin.OUT)
for i in range(5):
    print('hello')
    led.on()
    time.sleep(1)
    led.off()
    time.sleep(1)