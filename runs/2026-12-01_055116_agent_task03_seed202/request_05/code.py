import machine
import time

# Set up the LED on GPIO 2
led = machine.Pin(2, machine.Pin.OUT)

# Morse code dictionary
MORSE_CODE_DICT = {
    'S': '...', 'O': '---', ' ': ' ',
    'A': '.-', 'B': '-...', 'C': '-.-.', 'D': '-..', 'E': '.', 'F': '..-.', 'G': '--.', 'H': '....', 'I': '..', 'J': '.---', 'K': '-.-', 'L': '.-..', 'M': '--', 'N': '-.', 'O': '---', 'P': '.--.', 'Q': '--.-', 'R': '.-.', 'S': '...', 'T': '-', 'U': '..-', 'V': '...-', 'W': '.--', 'X': '-..-', 'Y': '-.--', 'Z': '--..'
}

# Function to blink the LED
def blink_led(duration):
    led.on()
    time.sleep(duration)
    led.off()
    time.sleep(200 / 1000)  # Keep the LED off for at least 200 ms

# Function to blink a Morse code character
def blink_morse_char(char):
    for symbol in MORSE_CODE_DICT[char]:
        if symbol == '.':
            blink_led(200 / 1000)
        elif symbol == '-':
            blink_led(600 / 1000)

# Blink SOS in Morse code
for char in 'SOS':
    blink_morse_char(char)
    blink_led(600 / 1000)  # Space between characters
