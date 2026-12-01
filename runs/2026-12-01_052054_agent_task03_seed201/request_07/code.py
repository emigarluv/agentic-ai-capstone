import machine
import time

led = machine.Pin(2, machine.Pin.OUT)

def blink(duration):
    led.on()
    time.sleep_ms(duration)
    led.off()
    time.sleep_ms(200)  # Delay between blinks

def sos():
    blink(200)  # dot
    blink(200)  # dot
    blink(600)  # dash
    blink(200)  # dot
    blink(200)  # dot
    blink(600)  # dash
    blink(600)  # dash

sos()
