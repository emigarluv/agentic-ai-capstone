import machine
time.sleep_ms(5000)
led = machine.Pin(2, machine.Pin.OUT)
for _ in range(5):
    led.on()
    time.sleep_ms(500)
    led.off()
    time.sleep_ms(500)