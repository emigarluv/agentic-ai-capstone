"""Safety filter tests. The code in these tests is only checked, never run."""

import unittest

from harness.safety import BLOCKED, SAFE, SYNTAX, check_code


class SafetyTest(unittest.TestCase):
    def assert_all(self, status, cases):
        for code in cases:
            with self.subTest(code=code):
                result = check_code(code)
                self.assertEqual(result.status, status, result.message)

    # --- Normal code must pass ---

    def test_allows_normal_task_code(self):
        self.assert_all(SAFE, [
            # Task 1: timed prints
            "import time\nfor i in range(5):\n    print('hello')\n    time.sleep(1)",
            # Tasks 2 and 3: the LED, written in different ways
            "import machine\nled = machine.Pin(2, machine.Pin.OUT)\nled.on()",
            "from machine import Pin\nLED = 2\nled = Pin(LED, Pin.OUT)\nled.value(1)",
            "from machine import Pin as P\nled = P(2, P.OUT, value=0)",
            "from umachine import Pin\nfrom utime import sleep_ms\nPin(2, Pin.OUT)\nsleep_ms(5)",
            "from micropython import const\nfrom machine import Pin\nLED = const(2)\nPin(LED)",
            "from machine import Timer\nt = Timer(0)\n"
            "t.init(period=500, mode=Timer.PERIODIC, callback=lambda t: print('x'))",
            # Task 4: primes
            "def is_prime(n):\n    return n > 1 and all(n % d for d in range(2, n))\n"
            "print([n for n in range(100) if is_prime(n)])",
            # Task 5: SHA-256
            "import hashlib, binascii\n"
            "print(binascii.hexlify(hashlib.sha256(b'agentic').digest()).decode())",
            # Task 6: free memory
            "import gc\nprint(gc.mem_free())\nx = [0] * 1000\nprint(gc.mem_free())",
            # Task 7: MAC address
            "import network\nw = network.WLAN(network.STA_IF)\nw.active(True)\n"
            "print(w.config('mac'))",
            "from network import WLAN\nprint(WLAN(WLAN.IF_STA).config('mac'))",
            "import machine\nprint(machine.unique_id())",
            # Common Python
            "class Blinker:\n    def __init__(self):\n        self.n = 0\n"
            "if __name__ == '__main__':\n    Blinker()",
            "print('open the file, import os, machine.reset()')  # only text",
        ])

    def test_allows_only_the_approved_pins(self):
        self.assert_all(SAFE, [f"from machine import Pin\nPin({n})" for n in (2, 21, 22)])
        self.assert_all(BLOCKED, [
            f"from machine import Pin\nPin({n})" for n in range(40) if n not in (2, 21, 22)])

    # --- Everything the proposal blocks ---

    def test_blocks_everything_in_the_proposal(self):
        self.assert_all(BLOCKED, [
            "import machine\nmachine.deepsleep(1000)",
            "import machine\nmachine.reset()",
            "import os\nos.remove('main.py')",
            "import network\nnetwork.WLAN(network.STA_IF).connect('wifi', 'password')",
            "from machine import Pin\nPin(4, Pin.OUT)",
            "open('boot.py', 'w').write('x')",
            "open('main.py', 'w').write('x')",
        ])

    def test_blocks_pin_32(self):
        result = check_code("from machine import Pin\nPin(32, Pin.OUT, value=1)")
        self.assertEqual(result.status, BLOCKED)
        self.assertIn("Pin 32", result.message)

    # --- Ways around a simple text search ---

    def test_blocks_renamed_imports(self):
        self.assert_all(BLOCKED, [
            "from machine import reset as r\nr()",
            "import machine as m\nm.reset()",
            "import umachine\numachine.reset()",
            "from machine import Pin as P\nP(4)",
            "from machine import *",
            "def f():\n    m.reset()\nimport machine as m\nf()",
            "import time as t\nimport machine as t\nt.reset()",
        ])

    def test_blocks_other_routes_to_files_flash_or_memory(self):
        self.assert_all(BLOCKED, [
            "import uos", "import vfs", "import esp", "import esp32", "import flashbdev",
            "import sys", "import builtins", "import io", "import _thread",
            "import machine.mem32", "from . import os",
            "import machine\nmachine.mem32[0x3FF44004] = 1",
            "@micropython.viper\ndef f():\n    ptr32(0x3FF44004)[0] = 1",
            "@micropython.asm_xtensa\ndef f():\n    pass",
            "vfs.umount('/')",
            "bdev.ioctl(6, 0)",
            "f = open\nf('main.py', 'w')",
            "exec('import os')", "eval('1')", "__import__('os')",
            "globals()['x']", "getattr(1, 'x')", "().__class__",
        ])

    def test_blocks_each_dangerous_name_by_itself(self):
        # Written out here, not copied from safety.py, so removing a name there fails.
        self.assert_all(BLOCKED, [f"x = {name}" for name in (
            "open", "exec", "eval", "compile", "execfile", "getattr", "setattr", "delattr",
            "globals", "locals", "vars", "type", "os", "uos", "vfs", "bdev", "__import__",
        )])

    def test_blocks_less_common_ways_to_change_a_pin_number(self):
        self.assert_all(BLOCKED, ["from machine import Pin\nLED = 2\n" + code for code in (
            "LED, x = 4, 5\nPin(LED)",
            "[Pin(LED) for LED in range(40)]",
            "(lambda LED: Pin(LED))(4)",
            "def f(*LED):\n    Pin(LED)",
            "import time as LED\nPin(LED)",
            "def LED():\n    pass\nPin(LED)",
            "class LED:\n    pass\nPin(LED)",
            "try:\n    pass\nexcept Exception as LED:\n    Pin(LED)",
            "match 4:\n    case LED:\n        Pin(LED)",
            "match [4]:\n    case [*LED]:\n        Pin(LED)",
            "match {}:\n    case {**LED}:\n        Pin(LED)",
        )])

    def test_blocks_ways_to_hide_a_pin(self):
        start = "from machine import Pin\n"
        self.assert_all(BLOCKED, [start + code for code in (
            "Pin()",
            "Pin('GPIO4')",
            "Pin(True)",
            "Pin(2 + 2)",
            "Pin(*[4])",
            "for n in range(40):\n    Pin(n)",
            "def f(n):\n    Pin(n)\nf(4)",
            "LED = 2\nLED = 4\nPin(LED)",
            "LED = 2\nLED += 2\nPin(LED)",
            "LED = 2\nfor LED in range(40):\n    Pin(LED)",
            "LED = 2\ndef f(LED):\n    Pin(LED)\nf(4)",
            "LED = 2\ndef f():\n    global LED\n    LED = 4\nf()\nPin(LED)",
            "LED = 2\nif (LED := 4):\n    Pin(LED)",
            "P = Pin\nP(4)",
            "[Pin][0](4)",
            "list(map(Pin, [4]))",
            "class P(Pin):\n    pass\nP(4)",
            "type(Pin(2))(4)",
            "Pin(2).__class__(4)",
            "Pin.board.GPIO4",
            "Pin(2).board.GPIO4",
            "Pin(2, Pin.OUT, hold=True)",
            "Pin(2).init(**{'hold': True})",
        )] + ["import machine\nm = machine\nm.Pin(4)"])

    def test_protects_the_pin_spy(self):
        start = "from machine import Timer\n"
        self.assert_all(SAFE, [start + f"Timer({n})" for n in (0, 1, 2)])
        self.assert_all(BLOCKED, [start + "Timer(3)", start + "Timer(-1)", start + "Timer(7)",
                                  start + "Timer()",
                                  "import time\ntime.ticks_ms = lambda: 0"])

    def test_the_screen_can_only_be_used_with_its_driver(self):
        start = "from machine import I2C, Pin\nimport ssd1306\n"
        i2c = "i2c = I2C(0, sda=Pin(21), scl=Pin(22))\n"
        self.assert_all(SAFE, [start + code for code in (
            i2c + "s = ssd1306.SSD1306_I2C(128, 64, i2c)\ns.fill(0)\ns.text('x', 0, 0)\ns.show()",
            "A = 21\nsda = Pin(A)\nscl = Pin(22)\nI2C(0, sda=sda, scl=scl, freq=400000)",
            i2c + "print(i2c.scan())",
        )])
        self.assertTrue(check_code(start).uses_screen)
        self.assertTrue(check_code("from ssd1306 import SSD1306_I2C as S").uses_screen)
        self.assertFalse(check_code("print('ssd1306')").uses_screen)
        self.assert_all(BLOCKED, [start + code for code in (
            "I2C(0)", "I2C(0, sda=Pin(21))", "I2C(0, sda=21, scl=22)",
            "I2C(0, sda=Pin(2), scl=Pin(22))", "I2C(0, sda=Pin(21), scl=Pin(21))",
            "sda = Pin(21)\nsda = Pin(2)\nI2C(0, sda=sda, scl=Pin(22))",
            "I2C(0, sda=Pin(21), scl=Pin(22), freq=1000)",
            i2c + "i2c.writeto(60, b'x')", i2c + "i2c.writevto(60, [b'x'])",
            i2c + "i2c.writeto_mem(60, 0, b'x')",
            "Pin(21, Pin.OUT)", "Pin(22, mode=Pin.OUT)", "P = I2C", "S = ssd1306.SSD1306_I2C",
            "class S(ssd1306.SSD1306_I2C):\n    pass", "ssd1306.SSD1306_I2C.show = None",
            "ssd1306.SSD1306_SPI", "s.write_cmd(174)", "s._shown = []", "import framebuf",
        )])

    def test_allows_only_wifi_station_mode(self):
        start = "import network\n"
        self.assert_all(SAFE, [start + "network.WLAN()"])
        self.assert_all(BLOCKED, [start + "network.WLAN(network.AP_IF)",
                                  start + "network.WLAN(1)",
                                  start + "network.WLAN(interface=1)"])

    # --- Feedback and code that can't be checked ---

    def test_code_that_cannot_be_read_never_runs(self):
        result = check_code("x = 1\nprint('hi'")
        self.assertEqual(result.status, SYNTAX)
        self.assertTrue(result.message.startswith("SYNTAX line 2:"), result.message)
        for code in ("x = '\0'", "(" * 5000 + ")" * 5000, "x" + ".a" * 50000, "-" * 50000 + "1"):
            with self.subTest(code=code[:10]):
                self.assertFalse(check_code(code).safe)

    def test_feedback_names_every_problem_and_line(self):
        result = check_code("import os\nfrom machine import Pin\nPin(4)")
        lines = result.message.split("\n")
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[0].startswith("BLOCKED line 1: module 'os'"))
        self.assertEqual(lines[1],
                         "BLOCKED line 3: Pin 4 is not allowed. Use one of: 2, 21, 22.")


if __name__ == "__main__":
    unittest.main()
