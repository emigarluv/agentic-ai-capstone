import machine
def blink(duration):
    led = machine.Pin(2, machine.Pin.OUT)
    led.on()
    time.sleep(duration)
    led.off()
    time.sleep(200 / 1000)

# Blink SOS in Morse code
blink(200 / 1000)  # S
blink(600 / 1000)  # O
blink(200 / 1000)  # S
blink(600 / 1000)  # O
blink(600 / 1000)  # O
blink(200 / 1000)  # S
import time
