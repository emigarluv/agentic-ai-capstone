import machine
import ssd1306
import time

i2c = machine.I2C(scl=machine.Pin(22), sda=machine.Pin(21))
display = ssd1306.SSD1306_I2C(128, 64, i2c)
display.fill(0)
display.text('HELLO', 0, 0)
display.show()
time.sleep(5)  # Add a delay to allow the display to be seen before the program ends
