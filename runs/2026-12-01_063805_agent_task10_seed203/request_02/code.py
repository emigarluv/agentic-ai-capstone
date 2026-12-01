import time
import ssd1306
from machine import Pin, I2C

i2c = I2C(scl=Pin(22), sda=Pin(21))
display = ssd1306.SSD1306_I2C(128, 64, i2c)

def show_number(num):
    display.fill(0)
    display.text(str(num), 40, 20)
    display.show()

def countdown():
    for num in range(5, -1, -1):
        show_number(num)
        time.sleep(1)

countdown()