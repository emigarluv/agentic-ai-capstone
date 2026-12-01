import time
import ssd1306
import machine

# Initialize the I2C bus
i2c = machine.I2C(scl=machine.Pin(22), sda=machine.Pin(21))

# Initialize the OLED display
oled = ssd1306.SSD1306_I2C(128, 64, i2c)

# Clear the display
oled.fill(0)
oled.show()

# Count down from 5 to 0
for i in range(5, -1, -1):
    # Clear the display
    oled.fill(0)
    
    # Display the current number
    oled.text(str(i), 40, 24)
    
    # Update the display
    oled.show()
    
    # Wait for 1 second
    time.sleep(1)
