---
name: oled-display
description: How to show text and shapes on the screen.
---

# Use the screen

1. Import `I2C` and `Pin` from `machine`, and import `ssd1306`.
2. Set up I2C once. Give `sda=` and `scl=` the board's screen pins:
   `i2c = I2C(0, sda=Pin(SDA), scl=Pin(SCL))`. Use the pin numbers for `SDA` and `SCL`.
3. Set up the screen once: `screen = ssd1306.SSD1306_I2C(width, height, i2c)`.
4. Drawing only changes a picture in memory. Call `screen.show()` to send the picture
   to the screen. Call it again after each change.
5. New drawings go on top of old ones. Use `screen.fill(0)` to erase the old picture.
6. `screen.text(text, x, y)` needs text, so change numbers with `str(number)`.
7. `x` starts at the left, and `y` starts at the top. Each character is 8 pixels wide and
   8 pixels tall. Keep all the text inside the screen.
8. The screen keeps its picture until the next `show()`. If people need time to read it,
   wait after `show()`.
