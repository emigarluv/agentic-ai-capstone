# Shows HELLO in the middle of the screen, then prints how much memory is free.
import gc
from machine import I2C, Pin
import ssd1306

i2c = I2C(0, sda=Pin(21), scl=Pin(22), freq=400000)
screen = ssd1306.SSD1306_I2C(128, 64, i2c)
screen.fill(0)
screen.text("HELLO", 44, 28)
screen.show()
gc.collect()
print("Free memory:", gc.mem_free())
