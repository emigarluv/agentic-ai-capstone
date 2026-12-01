import machine
import ssd1306
import time

# Initialize I2C
i2c = machine.I2C(scl=machine.Pin(22), sda=machine.Pin(21))

# Initialize OLED display
oled = ssd1306.SSD1306_I2C(128, 64, i2c)

# Clear the display
oled.fill(0)

# Draw "HELLO" on the display
oled.text("HELLO", 30, 25)

# Show the display
oled.show()

# Keep the display on
time.sleep(1000)
