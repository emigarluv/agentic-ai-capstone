import machine
import time
from ssd1306 import SSD1306_I2C

# Initialize I2C bus
i2c = machine.I2C(scl=machine.Pin(22), sda=machine.Pin(21))

# Initialize SSD1306 display
oled = SSD1306_I2C(128, 64, i2c)

# Clear the display
oled.fill(0)
oled.show()

# Countdown from 5 to 0
for i in range(5, -1, -1):
    oled.text(str(i), 40, 20)
    oled.show()
    time.sleep(1)

# Clear the display after countdown
oled.fill(0)
oled.show()