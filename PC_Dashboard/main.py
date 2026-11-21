import json
import sys
import time
import network
import uselect
from machine import I2C, Pin
from ssd1306 import SSD1306_I2C

# --- Wi-Fi Config ---
WIFI_SSID = "Wokwi-GUEST"
WIFI_PASS = ""
WIFI_CHECK_INTERVAL_MS = 5000

# --- Hardware Setup (Matches diagram.json) ---
i2c = I2C(0, scl=Pin(22), sda=Pin(21))
oled = SSD1306_I2C(128, 64, i2c)

# KY-040 Rotary Encoder Pins
clk = Pin(19, Pin.IN, Pin.PULL_UP)
dt = Pin(18, Pin.IN, Pin.PULL_UP)
sw = Pin(5, Pin.IN, Pin.PULL_UP)

# Common-Cathode RGB LED Pins (1 = ON, 0 = OFF)
led_r = Pin(27, Pin.OUT)
led_g = Pin(26, Pin.OUT)
led_b = Pin(25, Pin.OUT)


def set_rgb(r: int, g: int, b: int):
  led_r.value(1 if r else 0)
  led_g.value(1 if g else 0)
  led_b.value(1 if b else 0)


set_rgb(0, 0, 0)

# --- Selectable PC Actions (Volume Up/Down first) ---
ACTIONS = [
    ("VOL_UP", "Vol +"),
    ("VOL_DOWN", "Vol -"),
    ("MUTE", "Mute"),
    ("PLAY_PAUSE", "Play/Pause"),
    ("NEXT", "Next Track"),
    ("PREV", "Prev Track"),
    ("SNAPSHOT", "Screenshot"),
    ("SAVE", "Save (Ctrl+S)"),
    ("LOCK", "Lock PC"),
]

# --- Global State ---
metrics = {"cpu": 0, "ram": 0, "disk": 0, "net": "0 KB"}
action_index = 0
last_clk = clk.value()

# Button debounce state (active-low with PULL_UP)
last_sw_val = sw.value()
last_click_ms = 0
DEBOUNCE_MS = 250

# Non-blocking timers (ms)
last_wifi_check_ms = 0
last_blink_ms = 0
blink_red_on = False
BLINK_INTERVAL_MS = 250

wlan = network.WLAN(network.STA_IF)
wlan.active(True)


def ensure_wifi(force=False):
  """Connects to Wi-Fi and auto-reconnects if disconnected."""
  global last_wifi_check_ms
  now_ms = time.ticks_ms()

  if (
      not force
      and time.ticks_diff(now_ms, last_wifi_check_ms) < WIFI_CHECK_INTERVAL_MS
  ):
    return

  last_wifi_check_ms = now_ms

  if not wlan.isconnected():
    try:
      wlan.connect(WIFI_SSID, WIFI_PASS)
    except Exception:
      pass


def get_health_level():
  """Returns 'LOW', 'MED', or 'HIGH' based on CPU and RAM usage."""
  try:
    cpu_val = float(metrics.get("cpu", 0))
  except Exception:
    cpu_val = 0.0

  try:
    ram_val = float(metrics.get("ram", 0))
  except Exception:
    ram_val = 0.0

  peak_load = max(cpu_val, ram_val)
  if peak_load > 70:
    return "HIGH"
  if peak_load >= 50:
    return "MED"
  return "LOW"


def render_display():
  cmd_key, cmd_label = ACTIONS[action_index]
  cpu_val = metrics.get("cpu", 0)
  ram_val = metrics.get("ram", 0)
  health = get_health_level()
  wifi_tag = "WiFi:OK" if wlan.isconnected() else "WiFi:.."

  oled.fill(0)
  oled.text(f"CPU:{cpu_val}% RAM:{ram_val}%", 0, 0)
  oled.text(f"Net:{metrics.get('net', '0 KB')}", 0, 14)
  oled.text(f"Act [{action_index + 1}/{len(ACTIONS)}]:", 0, 28)
  oled.text(f"> {cmd_label} ({cmd_key})", 0, 40)
  oled.text(f"{health}  {wifi_tag}", 0, 54)
  oled.show()


def update_rgb_health():
  """Updates RGB LED color according to CPU/RAM health level."""
  global last_blink_ms, blink_red_on
  health = get_health_level()

  if health == "HIGH":
    now_ms = time.ticks_ms()
    if time.ticks_diff(now_ms, last_blink_ms) >= BLINK_INTERVAL_MS:
      last_blink_ms = now_ms
      blink_red_on = not blink_red_on
    set_rgb(1 if blink_red_on else 0, 0, 0)
  elif health == "MED":
    blink_red_on = False
    set_rgb(1, 1, 0)
  else:
    blink_red_on = False
    set_rgb(0, 1, 0)


def handle_button_click():
  """Sends the selected command over serial to pc_monitor.py."""
  cmd_key, cmd_label = ACTIONS[action_index]
  payload = {
      "event": "button_click",
      "command": cmd_key,
      "label": cmd_label,
  }
  print(json.dumps(payload))


# Initial Wi-Fi attempt and display render
ensure_wifi(force=True)
render_display()
print("Waiting for PC metrics via Serial...")

spoll = uselect.poll()
spoll.register(sys.stdin, uselect.POLLIN)

# --- Main Loop ---
while True:
  # 1. Keep Wi-Fi connected in the background
  ensure_wifi(force=False)

  # 2. Rotary Encoder Rotation -> Cycle PC Actions
  current_clk = clk.value()
  if current_clk != last_clk and current_clk == 0:
    if dt.value() == 1:
      action_index = (action_index + 1) % len(ACTIONS)
    else:
      action_index = (action_index - 1 + len(ACTIONS)) % len(ACTIONS)
    render_display()
  last_clk = current_clk

  # 3. Rotary Encoder Push Button -> Trigger Selected Command
  sw_val = sw.value()
  now_ms = time.ticks_ms()
  if last_sw_val == 1 and sw_val == 0:
    if time.ticks_diff(now_ms, last_click_ms) >= DEBOUNCE_MS:
      last_click_ms = now_ms
      handle_button_click()
  last_sw_val = sw_val

  # 4. Read Incoming JSON Metrics from pc_monitor.py
  if spoll.poll(20):
    line = sys.stdin.readline()
    if line:
      text = line.strip()
      if text.startswith("{"):
        try:
          incoming = json.loads(text)
          if isinstance(incoming, dict) and (
              "cpu" in incoming or "ram" in incoming
          ):
            metrics.update(incoming)
            render_display()
        except Exception:
          pass

  # 5. Update RGB Health LED
  update_rgb_health()