import machine
import time
import ssd1306

# Initialize I2C
i2c = machine.I2C(scl=machine.Pin(22), sda=machine.Pin(21))

# Initialize OLED display
oled = ssd1306.SSD1306_I2C(128, 64, i2c)

# Clear the display
oled.fill(0)
oled.show()

# Countdown from 5 to 0
for num in range(5, -1, -1):
    oled.fill(0)
    oled.text(str(num), 40, 25)
    oled.show()
    time.sleep(1)
