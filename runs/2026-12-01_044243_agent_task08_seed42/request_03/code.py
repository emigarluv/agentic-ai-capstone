import ssd1306
import machine
import time

i2c = machine.I2C(scl=machine.Pin(22), sda=machine.Pin(21))
dev = ssd1306.SSD1306_I2C(128, 64, i2c)
dev.fill(0)
dev.text('HELLO', 0, 0)
dev.show()

while True:
    time.sleep(1)