# The spy must report each change, including dark text and turning the screen off.
from machine import I2C, Pin
import ssd1306
import time

i2c = I2C(0, sda=Pin(21), scl=Pin(22), freq=400000)
screen = ssd1306.SSD1306_I2C(128, 64, i2c)

screen.text("ONE", 0, 0)
screen.text("TWO", 0, 16)
screen.show()
time.sleep(1)

screen.fill(1)
screen.text("DARK", 8, 8, 0)
screen.show()
screen.poweroff()
screen.poweron()
