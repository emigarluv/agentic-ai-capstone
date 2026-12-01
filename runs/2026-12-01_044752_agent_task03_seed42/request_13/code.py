import machine
import time

led = machine.Pin(2, machine.Pin.OUT)

def blink(duration):
    led.on()
    time.sleep_ms(duration)
    led.off()

# Blink SOS in Morse code
blink(600)
time.sleep_ms(200)
blink(200)
time.sleep_ms(200)
blink(200)
time.sleep_ms(600)
blink(200)
time.sleep_ms(200)
blink(200)
time.sleep_ms(600)
blink(200)
time.sleep_ms(200)

led.off()
