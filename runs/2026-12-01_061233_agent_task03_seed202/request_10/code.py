import machine
import time

led = machine.Pin(2, machine.Pin.OUT)

def blink(duration):
    led.on()
    time.sleep_ms(duration)
    led.off()
    time.sleep_ms(200)

# Blink SOS in Morse code
blink(200)  # S
blink(200)  # S
blink(200)  # S
time.sleep_ms(600)  # Pause between words
blink(200)  # O
blink(600)  # O
blink(600)  # O
time.sleep_ms(600)  # Pause between words
blink(200)  # S
blink(200)  # S
blink(200)  # S

led.off()
