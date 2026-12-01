from machine import I2C, Pin
import ssd1306
time.sleep(1)

SDA = 21
SCL = 22
width = 128
height = 64

i2c = I2C(0, sda=Pin(SDA), scl=Pin(SCL))
screen = ssd1306.SSD1306_I2C(width, height, i2c)

for number in range(5, -1, -1):
    screen.fill(0)
    screen.text(str(number), 50, 24)
    screen.show()
    time.sleep(1)