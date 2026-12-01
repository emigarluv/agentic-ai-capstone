from machine import Pin
import time

led = Pin(2, Pin.OUT)

# Function to blink the LED
def blink_led(duration):
    led.on()
    time.sleep_ms(duration)
    led.off()
    time.sleep_ms(200)

# Blink SOS in Morse code
blink_led(600)  # S
blink_led(200)  # O
blink_led(600)  # S
blink_led(200)  # O
blink_led(200)  # O
blink_led(600)  # S

led.off()