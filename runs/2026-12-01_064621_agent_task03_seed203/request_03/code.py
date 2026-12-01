import machine
import time

led = machine.Pin(2, machine.Pin.OUT)

def blink(duration):
    led.on()
    time.sleep_ms(duration)
    led.off()
    time.sleep_ms(200)

# SOS in Morse code
# S: ... / O: --- / S: ...
blink(200)
blink(200)
blink(200)
time.sleep_ms(600)
blink(600)
blink(600)
blink(600)
time.sleep_ms(600)
blink(200)
blink(200)
blink(200)

led.off()