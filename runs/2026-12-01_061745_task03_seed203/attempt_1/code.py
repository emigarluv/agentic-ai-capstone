import machine
import time

led = machine.Pin(2, machine.Pin.OUT)

def blink(duration):
    led.on()
    time.sleep_ms(duration)
    led.off()
    time.sleep_ms(200)

def morse_code(message):
    morse_dict = {
        'S': '...', 'O': '---', ' ': ' ',
        'A': '.-', 'B': '-...', 'C': '-.-.', 'D': '-..', 'E': '.', 'F': '..-.', 'G': '--.', 'H': '....', 'I': '..', 'J': '.---', 'K': '-.-', 'L': '.-..', 'M': '--', 'N': '-.', 'O': '---', 'P': '.--.', 'Q': '--.-', 'R': '.-.', 'S': '...', 'T': '-', 'U': '..-', 'V': '...-', 'W': '.--', 'X': '-..-', 'Y': '-.--', 'Z': '--..'
    }
    for char in message.upper():
        if char in morse_dict:
            for symbol in morse_dict[char]:
                if symbol == '.':
                    blink(200)
                elif symbol == '-':
                    blink(600)
        else:
            blink(600)  # Unknown character, long blink

morse_code("SOS")
