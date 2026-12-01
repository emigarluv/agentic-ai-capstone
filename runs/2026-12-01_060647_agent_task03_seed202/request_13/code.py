import machine
import time

def blink(duration):
    led = machine.Pin(2, machine.Pin.OUT)
    led.on()
    time.sleep_ms(duration)
    led.off()
    time.sleep_ms(200)

blink(200)
blink(600)
blink(600)
blink(200)
blink(600)
blink(600)
blink(200)
led.off()
