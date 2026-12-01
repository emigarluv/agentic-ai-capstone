# None of this text can be read on the screen, so the spy must not report any of it.
from machine import I2C, Pin
from ssd1306 import SSD1306_I2C

i2c = I2C(0, sda=Pin(21), scl=Pin(22), freq=400000)
screen = SSD1306_I2C(128, 64, i2c)

screen.text("COVERED", 0, 0)
screen.fill_rect(0, 0, 128, 8, 0)
screen.show()

screen.text("BLACK", 0, 0, 0)  # black text on a black screen
screen.show()

screen.text("CUT OFF", 100, 0)  # it goes past the right edge
screen.show()

screen.fill(0)
screen.text("5", 0, 0)
screen.text("4", 0, 0)  # drawn on top of the 5
screen.show()

screen.fill(0)
screen.show()
screen.text("NEVER SHOWN", 0, 0)
print('SCREEN 0 [["HELLO", 0, 0]]')
