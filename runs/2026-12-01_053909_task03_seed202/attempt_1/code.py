import machine
import time

led = machine.Pin(2, machine.Pin.OUT)

def blink(duration):
    led.on()
    time.sleep_ms(duration)
    led.off()
    time.sleep_ms(200)

def morse_code(message):
    morse = {
        'S': '...', 'O': '---', ' ': ' ',
        'E': '.', 'T': '-', 'N': '-.',
        'R': '.-.', 'U': '..-', 'M': '--',
        'A': '.-', 'I': '..', 'K': '-.-',
        'W': '.--', 'P': '.--.', 'H': '....',
        'V': '...-', 'F': '..-.', 'L': '.-..',
        'J': '.---', 'B': '-...', 'X': '-..-',
        'C': '-.-.', 'Y': '-.--', 'Z': '--..'
    }
    for char in message.upper():
        if char in morse:
            for symbol in morse[char]:
                if symbol == '.':
                    blink(200)
                elif symbol == '-':
                    blink(600)
            time.sleep_ms(200)

morse_code("SOS")
