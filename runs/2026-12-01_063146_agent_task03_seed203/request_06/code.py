import time
import machine

# Morse code for SOS
SOS = '.-- --- ... -.. --- -.. --.'

# LED pin
LED_PIN = 2

# Blink durations
SHORT_BLINK = 200
LONG_BLINK = 600
INTER_BLINK = 200

# Initialize LED
led = machine.Pin(LED_PIN, machine.Pin.OUT)

# Function to blink the LED
def blink(duration):
    led.on()
    time.sleep_ms(duration)
    led.off()

# Blink SOS
for char in SOS:
    if char == '.':
        blink(SHORT_BLINK)
    elif char == '-':
        blink(LONG_BLINK)
    # Add inter-character delay
    time.sleep_ms(INTER_BLINK)

# Turn off LED
led.off()
