import time

led = 2  # Built-in LED on GPIO 2

for i in range(5):
    time.sleep(1)
    led = not led  # Toggle state
    # Ensure the pin is set to HIGH before toggling to guarantee a blink
    led = 1
