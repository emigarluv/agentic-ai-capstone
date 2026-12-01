from machine import Pin
import time

led = Pin(2, Pin.OUT)

for _ in range(5):
    print("hello")
    time.sleep(1)
