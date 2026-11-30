import machine
import time

led = machine.Pin(2, machine.Pin.OUT)
led.value(1)  # Turn on the LED

try:
    while True:
        led.value(0)  # Turn off the LED
        time.sleep(0.5)  # Wait for half a second
        led.value(1)  # Turn on the LED
        time.sleep(0.5)  # Wait for half a second
except KeyboardInterrupt:
    led.value(0)  # Turn off the LED
    print("Blinking stopped.")
