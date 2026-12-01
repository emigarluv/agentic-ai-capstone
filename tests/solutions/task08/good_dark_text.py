from machine import I2C, Pin
import ssd1306
import time

i2c = I2C(0, sda=Pin(21), scl=Pin(22))
screen = ssd1306.SSD1306_I2C(128, 64, i2c)
screen.fill(1)
screen.text("HELLO", 40, 30, 0)
screen.show()
time.sleep(1)
