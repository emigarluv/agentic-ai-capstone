import time

led = 2  # GPIO 2
duration_short = 200
duration_long = 600
gap = 200

def blink_morse():
    # Short blink (200ms)
    time.sleep(duration_short / 1000)
    led = 1
    time.sleep(duration_short / 1000)
    led = 0
    time.sleep(gap / 1000)

    # Long blink (600ms)
    time.sleep(duration_long / 1000)
    led = 1
    time.sleep(duration_long / 1000)
    led = 0
    time.sleep(gap / 1000)

    # SOS sequence: . --- . --- . ---
    # Short, Long, Short, Long, Short, Long, Short, Long, Short, Long, Short, Long
    # Wait 200ms between each long blink
    time.sleep(duration_short / 1000)
    led = 1
    time.sleep(duration_long / 1000)
    led = 0
    time.sleep(duration_short / 1000)
    led = 1
    time.sleep(duration_long / 1000)
    led = 0
    time.sleep(duration_short / 1000)
    led = 1
    time.sleep(duration_long / 1000)
    led = 0
    time.sleep(duration_short / 1000)
    led = 1
    time.sleep(duration_long / 1000)
    led = 0
    time.sleep(duration_short / 1000)
    led = 1
    time.sleep(duration_long / 1000)
    led = 0
    time.sleep(duration_short / 1000)
    led = 1
    time.sleep(duration_long / 1000)
    led = 0
    time.sleep(duration_short / 1000)
    led = 1
    time.sleep(duration_long / 1000)
    led = 0
    time.sleep(gap / 1000)

if __name__ == "__main__":
    blink_morse()
