import machine
import time

led = machine.Pin(2, machine.Pin.OUT)

def blink_sos():
    for _ in range(3):
        led.on()
        time.sleep_ms(600)
        led.off()
        time.sleep_ms(200)
    for _ in range(3):
        led.on()
        time.sleep_ms(200)
        led.off()
        time.sleep_ms(200)
    for _ in range(3):
        led.on()
        time.sleep_ms(600)
        led.off()
        time.sleep_ms(200)

blink_sos()
