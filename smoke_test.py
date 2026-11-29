import json, re, subprocess, urllib.request

PORT = "/dev/cu.usbserial-0001"
TASK = "Blink the LED on GPIO 2 three times, 2 seconds on and 2 seconds off. Print 'done' at the end."

messages = [
    {"role": "system", "content": "You write MicroPython code for an ESP32. "
                                  "Reply with exactly one ```python code block and nothing else."},
    {"role": "user", "content": TASK},
]

# 1. Ask the model for code
req = urllib.request.Request(
    "http://localhost:8080/v1/chat/completions",
    data=json.dumps({"messages": messages, "temperature": 0.2}).encode(),
    headers={"Content-Type": "application/json"},
)
reply = json.load(urllib.request.urlopen(req))["choices"][0]["message"]["content"]
print("=== MODEL REPLY ===\n" + reply)

# 2. Extract the code block
match = re.search(r"```(?:python)?\n(.*?)```", reply, re.DOTALL)
code = match.group(1) if match else reply
open("attempt.py", "w").write(code)

# 3. Run it on the board, with a timeout
try:
    result = subprocess.run(
        ["mpremote", "connect", PORT, "run", "attempt.py"],
        capture_output=True, text=True, timeout=15,
    )
    print("=== BOARD OUTPUT ===\n" + result.stdout + result.stderr)
except subprocess.TimeoutExpired:
    print("=== TIMEOUT: no result after 15 seconds ===")