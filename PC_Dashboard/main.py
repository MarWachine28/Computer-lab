import json
import sys
import time
from machine import I2C, Pin
from ssd1306 import SSD1306_I2C

# --- Hardware Setup ---
i2c = I2C(0, scl=Pin(22), sda=Pin(21))
oled = SSD1306_I2C(128, 64, i2c)

# KY-040 Rotary Encoder Pins
clk = Pin(19, Pin.IN, Pin.PULL_UP)
dt = Pin(18, Pin.IN, Pin.PULL_UP)
sw = Pin(5, Pin.IN, Pin.PULL_UP)

# Status LED
led = Pin(23, Pin.OUT)

# --- Global State ---
metrics = {"cpu": 0, "ram": 0, "disk": 0, "net": "0 KB"}
current_page = 0
total_pages = 2
last_clk = clk.value()


def render_display():
  oled.fill(0)
  if current_page == 0:
    oled.text("PC Dashboard [1/2]", 0, 0)
    oled.text(f"CPU: {metrics.get('cpu', 0)}%", 0, 16)
    oled.text(f"RAM: {metrics.get('ram', 0)}%", 0, 32)
  elif current_page == 1:
    oled.text("PC Dashboard [2/2]", 0, 0)
    oled.text(f"Disk: {metrics.get('disk', 0)}%", 0, 16)
    oled.text(f"Net: {metrics.get('net', '0 KB')}", 0, 32)
  oled.show()


render_display()
print("Waiting for PC metrics via Serial...")

# Configure stdin for non-blocking or line-based reading
import uselect

spoll = uselect.poll()
spoll.register(sys.stdin, uselect.POLLIN)

# --- Main Loop ---
while True:
  # 1. Read Rotary Encoder Rotation
  current_clk = clk.value()
  if current_clk != last_clk and current_clk == 0:
    if dt.value() == 1:
      current_page = (current_page + 1) % total_pages
    else:
      current_page = (current_page - 1 + total_pages) % total_pages
    render_display()
  last_clk = current_kg = current_clk  # noqa

  # 2. Check for incoming JSON data from pc_monitor.py over Serial
  if spoll.poll(50):  # 50ms timeout
    line = sys.stdin.readline()
    if line:
      try:
        metrics = json.loads(line.strip())
        led.value(1)  # Flash LED on data receipt
        time.sleep(0.05)
        led.value(0)
        render_display()
      except Exception:
        pass