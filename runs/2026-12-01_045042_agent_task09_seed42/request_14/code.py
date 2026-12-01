import machine
import time

def blink_led(times):
    led = machine.Pin(2, machine.Pin.OUT)
    for _ in range(times):
        led.on()
        time.sleep_ms(100)
        led.off()
        time.sleep_ms(100)

for i in range(1, 11):
    print(i)
    blink_led(1)
    time.sleep(1)  # Use time.sleep(1) for a 1-second delay
