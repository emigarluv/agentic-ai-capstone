import time

def blink_sos():
    for _ in range(3):
        for _ in range(3):
            time.sleep(0.2)  # Short blink
        time.sleep(0.4)  # Long blink
        time.sleep(0.2)  # Short blink
        time.sleep(0.4)  # Long blink
        time.sleep(0.2)  # Short blink
        time.sleep(0.4)  # Long blink

# Call the function to blink SOS
blink_sos()
