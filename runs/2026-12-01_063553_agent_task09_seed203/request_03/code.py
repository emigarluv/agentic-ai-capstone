import machine
time = machine.time()
led = machine.Pin(2, machine.Pin.OUT)

for i in range(1, 11):
    print(i)
    led.on()
    time.sleep(1)
    led.off()
    time.sleep(1)

print('Done')