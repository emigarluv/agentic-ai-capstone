import machine
import time

led = machine.Pin(2, machine.Pin.OUT)

def blink(duration):
    led.on()
    time.sleep_ms(duration)
    led.off()
    time.sleep_ms(200)

# Blink SOS in Morse code
blink(200)
blink(600)
blink(200)
blink(200)
blink(600)
blink(200)
blink(200)
blink(600)
blink(200)

led.off()