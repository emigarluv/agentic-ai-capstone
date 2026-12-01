# Shows the run's progress on the screen. This runs on the ESP32, not on the Mac.
#
# The harness sends it with the screen driver. Both run from RAM, and nothing is saved
# on the board. It never runs the model's code.

from machine import I2C, Pin


def show_status(driver, lines, sda, scl, speed):
    names = {"__name__": "ssd1306"}
    exec(compile(driver, "ssd1306.py", "exec"), names)
    i2c = I2C(0, sda=Pin(sda), scl=Pin(scl), freq=speed)
    screen = names["SSD1306_I2C"](128, 64, i2c)
    for number, line in enumerate(lines):
        screen.text(line, 0, 12 * number)
    screen.show()
