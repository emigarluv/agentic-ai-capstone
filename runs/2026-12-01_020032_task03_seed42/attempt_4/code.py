from machine import Pin
import time

led = Pin(2, Pin.OUT)

def blink(duration):
    led.on()
    time.sleep_ms(duration)
    led.off()
    time.sleep_ms(200)

def sos():
    blink(200)  # Short blink
    blink(200)  # Short blink
    blink(200)  # Short blink
    time.sleep_ms(600)  # Long blink
    blink(200)  # Short blink
    blink(200)  # Short blink
    time.sleep_ms(600)  # Long blink
    blink(200)  # Short blink
    blink(200)  # Short blink
    blink(200)  # Short blink

sos()
