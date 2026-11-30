# Never finishes and ignores Ctrl-C, like model code with a bare "except:".
from machine import Pin
import time
Pin(2, Pin.OUT).value(1)
print("ignoring Ctrl-C")
while True:
    try:
        while True:
            time.sleep(0.1)
    except:
        pass
