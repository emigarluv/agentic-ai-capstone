import machine
def blink_led(times):
    led = machine.Pin(2, machine.Pin.OUT)
    for _ in range(times):
        led.on()
        time.sleep(0.1)
        led.off()
        time.sleep(0.1)

for i in range(1, 11):
    print(i)
    blink_led(i)
    time.sleep(1)