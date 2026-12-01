import machine
import time

# Set up the LED on GPIO 2
led = machine.Pin(2, machine.Pin.OUT)

# Morse code for SOS
sos_code = ".... . .-.. .-.. --- / -.. --- -.. / .-.. .-.. ."

# Function to blink the LED
def blink(duration):
    led.on()
    time.sleep_ms(duration)
    led.off()
    time.sleep_ms(200)

# Function to blink the LED for a dot or dash
def morse_blink(char):
    if char == '.':
        blink(200)
    elif char == '-':
        blink(600)

# Blink SOS in Morse code
for char in sos_code:
    if char == ' ':
        time.sleep_ms(600)
    else:
        morse_blink(char)

# Keep the LED off for at least 200 ms
time.sleep_ms(200)
