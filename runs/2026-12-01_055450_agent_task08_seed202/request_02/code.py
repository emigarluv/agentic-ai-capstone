import ssd1306
import machine
def show_message(message):
    i2c = machine.I2C(scl=machine.Pin(22), sda=machine.Pin(21))
    display = ssd1306.SSD1306_I2C(128, 64, i2c)
    display.fill(0)
    display.text(message, 0, 0)
    display.show()

show_message('HELLO')
