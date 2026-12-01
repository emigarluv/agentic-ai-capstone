import machine
import time

led = machine.Pin(2, machine.Pin.OUT)

def blink(duration):
    led.on()
    time.sleep_ms(duration)
    led.off()
    time.sleep_ms(200)

def sos():
    blink(200)
    blink(200)
    blink(200)
    time.sleep_ms(600)
    blink(200)
    blink(200)
    blink(200)
    time.sleep_ms(600)
    blink(200)
    blink(200)
    blink(200)

sos()