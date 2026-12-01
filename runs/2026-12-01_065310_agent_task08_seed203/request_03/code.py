from machine import I2C, Pin
import ssd1306

SDA = 21
SCL = 22
width = 128
height = 64

i2c = I2C(0, sda=Pin(SDA), scl=Pin(SCL))
screen = ssd1306.SSD1306_I2C(width, height, i2c)

screen.fill(0)
screen.text('HELLO', 0, 0)
screen.show()