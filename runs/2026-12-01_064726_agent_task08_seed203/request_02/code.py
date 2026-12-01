from machine import I2C, Pin
import ssd1306

# Set up I2C
i2c = I2C(0, sda=Pin(21), scl=Pin(22))

# Set up the screen
screen = ssd1306.SSD1306_I2C(128, 64, i2c)

# Clear the screen
screen.fill(0)

# Show 'HELLO' on the screen
screen.text('HELLO', 0, 0)

# Send the picture to the screen
screen.show()