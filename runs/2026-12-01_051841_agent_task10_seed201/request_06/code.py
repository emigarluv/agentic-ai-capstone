import time
from ssd1306 import SSD1306_I2C
import machine

i2c = machine.I2C(scl=machine.Pin(22), sda=machine.Pin(21))
oled = SSD1306_I2C(128, 64, i2c)

oled.fill(0)
oled.show()

for i in range(5, -1, -1):
    oled.fill(0)  # Clear the screen
    oled.text(str(i), 40, 20)
    oled.show()
    time.sleep(1)

oled.fill(0)
oled.show()
