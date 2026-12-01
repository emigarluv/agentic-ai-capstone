import machine
import time

led = machine.Pin(2, machine.Pin.OUT)

def blink(duration):
    led.on()
    time.sleep_ms(duration)
    led.off()

# Blink SOS in Morse code
blink(200)  # S
time.sleep_ms(200)  # Space between parts of the same letter
blink(600)  # O
time.sleep_ms(200)  # Space between parts of the same letter
blink(200)  # S
time.sleep_ms(200)  # Space between parts of the same letter
blink(600)  # O
time.sleep_ms(200)  # Space between parts of the same letter
blink(600)  # O

led.off()
