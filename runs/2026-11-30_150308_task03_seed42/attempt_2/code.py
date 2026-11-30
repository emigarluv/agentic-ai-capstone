import time

def blink_sos():
    led_pin = 2
    led_state = True

    while True:
        led_state = not led_state
        led_pin.value(led_state)
        time.sleep(200 if led_state else 600)

blink_sos()
