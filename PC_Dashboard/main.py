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

# --- Modes & Menus ---
# mode: "TELEMETRY" (4 pages) or "CONTROLS" (hold SW to toggle)
TOTAL_PAGES = 4
CONTROL_ITEMS = [
    ("VOL_ADJ", "Volume (Knob/Mute)"),
    ("PLAY_PAUSE", "Media: Play/Pause"),
    ("STOP", "Media: Stop"),
    ("NEXT", "Media: Next"),
    ("PREV", "Media: Prev"),
    ("SNAPSHOT", "Screenshot"),
    ("SAVE", "Save (Ctrl+S)"),
    ("LOCK", "Lock PC"),
]

# --- Global State ---
metrics = {
    "cpu": 0,
    "cpu_ghz": 0.0,
    "ram": 0,
    "disk": 0,
    "disk_r": "0B/s",
    "disk_w": "0B/s",
    "net_d": "0B/s",
    "net_u": "0B/s",
    "net_rx": "0B",
    "net_tx": "0B",
    "uptime": "0m 0s",
    "top_cpu": "N/A",
    "top_ram": "N/A",
}

mode = "TELEMETRY"
page_index = 0
ctrl_index = 0
last_action_msg = ""
last_clk = clk.value()

# Button press / hold tracking (active-low with PULL_UP)
sw_pressed_at_ms = None
hold_triggered = False
HOLD_THRESHOLD_MS = 600
DEBOUNCE_MS = 200
last_release_ms = 0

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


def send_command(cmd_key: str, extra: dict = None):
  payload = {"event": "button_click", "command": cmd_key}
  if extra:
    payload.update(extra)
  print(json.dumps(payload))


def render_display():
  health = get_health_level()
  oled.fill(0)

  if mode == "CONTROLS":
    cmd_key, cmd_label = CONTROL_ITEMS[ctrl_index]
    oled.text("PC CONTROLS", 0, 0)
    oled.text(f"[{ctrl_index + 1}/{len(CONTROL_ITEMS)}] {cmd_label[:14]}", 0, 14)
    if cmd_key == "VOL_ADJ":
      oled.text("Turn: Vol +/-", 0, 28)
      oled.text("Click: Mute", 0, 38)
    else:
      oled.text("Click: Trigger", 0, 28)
      oled.text("Hold: Exit Menu", 0, 38)
    footer = last_action_msg[:16] if last_action_msg else "Hold=Back"
    oled.text(footer, 0, 54)
  elif page_index == 0:
    # Page 1 of 4: Homepage (Overview)
    oled.text("1:Overview [1/4]", 0, 0)
    oled.text(
        f"CPU:{metrics.get('cpu', 0)}% RAM:{metrics.get('ram', 0)}%", 0, 12
    )
    oled.text(f"D:{metrics.get('disk_d', '0B/s')}", 0, 23)
    oled.text(f"U:{metrics.get('net_u', '0B/s')}", 0, 34)
    oled.text(f"Up:{metrics.get('uptime', '0m')}", 0, 45)
    oled.text("Hold=PC Ctrls", 0, 55)
  elif page_index == 1:
    # Page 2 of 4: Performance
    oled.text("2:Perf     [2/4]", 0, 0)
    oled.text(
        f"CPU:{metrics.get('cpu', 0)}% {metrics.get('cpu_ghz', 0)}GHz", 0, 14
    )
    oled.text(f"Disk R:{metrics.get('disk_r', '0B/s')}", 0, 27)
    oled.text(f"Disk W:{metrics.get('disk_w', '0B/s')}", 0, 40)
    oled.text(f"Health:{health}", 0, 54)
  elif page_index == 2:
    # Page 3 of 4: Network
    oled.text("3:Network  [3/4]", 0, 0)
    oled.text(f"Dn:{metrics.get('net_d', '0B/s')}", 0, 14)
    oled.text(f"Up:{metrics.get('net_u', '0B/s')}", 0, 27)
    oled.text(f"RX:{metrics.get('net_rx', '0B')}", 0, 40)
    oled.text(f"TX:{metrics.get('net_tx', '0B')}", 0, 53)
  else:
    # Page 4 of 4: System Health
    oled.text("4:Health   [4/4]", 0, 0)
    oled.text(f"CPU:{metrics.get('top_cpu', 'N/A')[:15]}", 0, 14)
    oled.text(f"RAM:{metrics.get('top_ram', 'N/A')[:15]}", 0, 28)
    oled.text(f"Level:{health}", 0, 42)
    oled.text(
        "WiFi:OK" if wlan.isconnected() else "WiFi:..",
        0,
        54,
    )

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


# Initial Wi-Fi attempt and display render
ensure_wifi(force=True)
render_display()
print("Waiting for PC metrics via Serial...")

spoll = uselect.poll()
spoll.register(sys.stdin, uselect.POLLIN)

# --- Main Loop ---
while True:
  now_ms = time.ticks_ms()

  # 1. Keep Wi-Fi connected in the background
  ensure_wifi(force=False)

  # 2. Rotary Encoder Rotation
  current_clk = clk.value()
  if current_clk != last_clk and current_clk == 0:
    clockwise = dt.value() == 1
    if mode == "TELEMETRY":
      if clockwise:
        page_index = (page_index + 1) % TOTAL_PAGES
      else:
        page_index = (page_index - 1 + TOTAL_PAGES) % TOTAL_PAGES
      render_display()
    else:
      cmd_key, _ = CONTROL_ITEMS[ctrl_index]
      if cmd_key == "VOL_ADJ":
        vol_cmd = "VOL_UP" if clockwise else "VOL_DOWN"
        send_command(vol_cmd)
        last_action_msg = f"Sent {vol_cmd}"
        render_display()
      else:
        if clockwise:
          ctrl_index = (ctrl_index + 1) % len(CONTROL_ITEMS)
        else:
          ctrl_index = (ctrl_index - 1 + len(CONTROL_ITEMS)) % len(CONTROL_ITEMS)
        last_action_msg = ""
        render_display()
  last_clk = current_clk

  # 3. Rotary Encoder Push Button (Short click = trigger, Hold = toggle PC Controls)
  sw_val = sw.value()
  if sw_val == 0 and sw_pressed_at_ms is None:
    if time.ticks_diff(now_ms, last_release_ms) >= DEBOUNCE_MS:
      sw_pressed_at_ms = now_ms
      hold_triggered = False
  elif sw_val == 0 and sw_pressed_at_ms is not None and not hold_triggered:
    if time.ticks_diff(now_ms, sw_pressed_at_ms) >= HOLD_THRESHOLD_MS:
      hold_triggered = True
      mode = "CONTROLS" if mode == "TELEMETRY" else "TELEMETRY"
      last_action_msg = "Menu Open" if mode == "CONTROLS" else ""
      render_display()
  elif sw_val == 1 and sw_pressed_at_ms is not None:
    if not hold_triggered and time.ticks_diff(now_ms, sw_pressed_at_ms) >= 30:
      if mode == "CONTROLS":
        cmd_key, _ = CONTROL_ITEMS[ctrl_index]
        actual_cmd = "MUTE" if cmd_key == "VOL_ADJ" else cmd_key
        send_command(actual_cmd)
        last_action_msg = f"Sent {actual_cmd}"
        render_display()
    sw_pressed_at_ms = None
    hold_triggered = False
    last_release_ms = now_ms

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
            if mode == "TELEMETRY":
              render_display()
        except Exception:
          pass

  # 5. Update RGB Health LED
  update_rgb_health()