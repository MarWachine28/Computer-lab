import ctypes
import json
import os
import sqlite3
import time
from datetime import datetime
from pathlib import Path
import mss
import psutil
import serial

UPDATE_INTERVAL = 0.5  # seconds
FOLDER_PATH = "./my_screenshots"
DB_PATH = "./action_history.db"
_proc_cache = {}  # global cache for process info

# Connect directly to the running Wokwi simulation serial server port
SERIAL_PORT = "rfc2217://localhost:4000"


# ===========================================================
# Windows Virtual-Key Constants
# ===========================================================
VK_VOLUME_UP = 0xAF
VK_VOLUME_DOWN = 0xAE
VK_VOLUME_MUTE = 0xAD
VK_MEDIA_NEXT_TRACK = 0xB0
VK_MEDIA_PREV_TRACK = 0xB1
VK_MEDIA_STOP = 0xB2
VK_MEDIA_PLAY_PAUSE = 0xB3
VK_CONTROL = 0x11

KEYEVENTF_KEYUP = 0x0002

user32 = ctypes.windll.user32


def tap_virtual_keys(vk_code: int):
  """Simulates pressing and releasing a Windows media/volume key."""
  user32.keybd_event(vk_code, 0, 0, 0)
  time.sleep(0.03)
  user32.keybd_event(vk_code, 0, KEYEVENTF_KEYUP, 0)


def send_ctrl_s():
  """Simulates pressing Ctrl+S to save in the active window."""
  user32.keybd_event(VK_CONTROL, 0, 0, 0)
  user32.keybd_event(ord("S"), 0, 0, 0)
  time.sleep(0.03)
  user32.keybd_event(ord("S"), 0, KEYEVENTF_KEYUP, 0)
  user32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)


def take_screenshot(folder_path: str, monitor: int = 1) -> str:
  """Captures a screenshot and saves in folder_path."""
  output_folder = Path(folder_path)
  output_folder.mkdir(parents=True, exist_ok=True)

  timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
  file_path = output_folder / f"screenshot_{timestamp}.png"

  with mss.mss() as sct:
    sct.shot(mon=monitor, output=str(file_path))

  return str(file_path)


COMMANDS = {
    "VOL_UP": lambda: tap_virtual_keys(VK_VOLUME_UP),
    "VOL_DOWN": lambda: tap_virtual_keys(VK_VOLUME_DOWN),
    "MUTE": lambda: tap_virtual_keys(VK_VOLUME_MUTE),
    "NEXT": lambda: tap_virtual_keys(VK_MEDIA_NEXT_TRACK),
    "PREV": lambda: tap_virtual_keys(VK_MEDIA_PREV_TRACK),
    "PLAY_PAUSE": lambda: tap_virtual_keys(VK_MEDIA_PLAY_PAUSE),
    "STOP": lambda: tap_virtual_keys(VK_MEDIA_STOP),
    "SNAPSHOT": lambda: take_screenshot(FOLDER_PATH),
    "SAVE": send_ctrl_s,
    "LOCK": user32.LockWorkStation,
}


def execute_pc_command(command: str) -> bool:
  """Returns True when a command is executed successfully."""
  action = COMMANDS.get(command.upper())
  if not action:
    return False
  try:
    action()
    return True
  except Exception:
    return False


# ===========================================================
# Action History & Event Logging (SQLite)
# ===========================================================
def init_db(db_path: str = DB_PATH):
  """Creates the action_logs table if it does not already exist."""
  conn = sqlite3.connect(db_path)
  try:
    conn.execute("""
            CREATE TABLE IF NOT EXISTS action_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                source TEXT NOT NULL,
                event_type TEXT NOT NULL,
                command TEXT,
                outcome TEXT NOT NULL,
                details TEXT
            )
        """)
    conn.commit()
  finally:
    conn.close()


def log_event(
    source: str,
    event_type: str,
    outcome: str,
    command: str = None,
    details: str = None,
    db_path: str = DB_PATH,
) -> dict:
  """Records an event in SQLite and returns the saved entry."""
  entry = {
      "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
      "source": source,
      "event_type": event_type,
      "command": command or "",
      "outcome": outcome,
      "details": details or "",
  }
  conn = sqlite3.connect(db_path)
  try:
    conn.execute(
        """
            INSERT INTO action_logs (timestamp, source, event_type, command, outcome, details)
            VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            entry["timestamp"],
            entry["source"],
            entry["event_type"],
            entry["command"],
            entry["outcome"],
            entry["details"],
        ),
    )
    conn.commit()
  finally:
    conn.close()
  return entry


def get_action_stats(db_path: str = DB_PATH) -> dict:
  """Returns total, successful, and failed action counts."""
  conn = sqlite3.connect(db_path)
  try:
    cur = conn.cursor()
    total = cur.execute("SELECT COUNT(*) FROM action_logs").fetchone()[0]
    success = cur.execute(
        "SELECT COUNT(*) FROM action_logs WHERE outcome = 'SUCCESS'"
    ).fetchone()[0]
    failed = cur.execute(
        "SELECT COUNT(*) FROM action_logs WHERE outcome = 'FAILED'"
    ).fetchone()[0]
  finally:
    conn.close()
  return {"total": total, "success": success, "failed": failed}


def get_recent_actions(limit: int = 5, db_path: str = DB_PATH) -> list:
  """Returns the most recent logged events."""
  conn = sqlite3.connect(db_path)
  try:
    cur = conn.cursor()
    rows = cur.execute(
        """
            SELECT timestamp, source, event_type, command, outcome, details
            FROM action_logs
            ORDER BY id DESC
            LIMIT ?
        """,
        (limit,),
    ).fetchall()
  finally:
    conn.close()

  return [
      {
          "timestamp": r[0],
          "source": r[1],
          "event_type": r[2],
          "command": r[3],
          "outcome": r[4],
          "details": r[5],
      }
      for r in rows
  ]


# ===========================================================
# Incoming Serial Event Listener
# ===========================================================
def handle_esp32_message(payload: dict):
  """Processes a decoded JSON event sent from the ESP32."""
  event_type = str(payload.get("event", "esp32_event"))
  command = payload.get("command")
  direction = payload.get("direction")

  if command:
    ok = execute_pc_command(str(command))
    outcome = "SUCCESS" if ok else "FAILED"
    detail = f"cmd={command}" if ok else f"unknown_or_failed_cmd={command}"
    log_event(
        source="ESP32",
        event_type=event_type,
        command=str(command).upper(),
        outcome=outcome,
        details=detail,
    )
  else:
    detail = f"direction={direction}" if direction else json.dumps(payload)
    log_event(
        source="ESP32",
        event_type=event_type,
        command="",
        outcome="SUCCESS",
        details=detail,
    )


def poll_serial_events(ser):
  """Reads any complete JSON lines waiting on the serial port without blocking."""
  try:
    waiting = getattr(ser, "in_waiting", 0)
  except Exception:
    waiting = 1

  if not waiting:
    return

  try:
    raw_line = ser.readline()
  except Exception as e:
    log_event(
        source="SERIAL",
        event_type="serial_read",
        outcome="FAILED",
        details=str(e),
    )
    return

  if not raw_line:
    return

  text = raw_line.decode("utf-8", errors="ignore").strip()
  if not text or not text.startswith("{"):
    return

  try:
    data = json.loads(text)
    if isinstance(data, dict) and ("event" in data or "command" in data):
      handle_esp32_message(data)
  except json.JSONDecodeError as e:
    log_event(
        source="ESP32",
        event_type="malformed_json",
        outcome="FAILED",
        details=f"{e} | raw={text[:80]}",
    )


# ===========================================================
# Unit conversion
# ===========================================================
def format_bytes(size):
  for unit in ["B", "KB", "MB", "GB", "TB"]:
    if size < 1024.0:
      return f"{size:.1f}{unit}"
    size /= 1024
  return f"{size:.1f}PB"


def format_time(seconds):
  seconds = int(max(0, seconds))
  days, rem = divmod(seconds, 86400)
  hours, rem = divmod(rem, 3600)
  minutes, secs = divmod(rem, 60)
  if days > 0:
    return f"{days}d {hours}h"
  if hours > 0:
    return f"{hours}h {minutes}m"
  return f"{minutes}m {secs}s"


# ===========================================================
# System data helpers
# ===========================================================
def get_system_data(disk_write_speed=0.0, disk_read_speed=0.0):
  cpu = psutil.cpu_percent(interval=None)
  ram = psutil.virtual_memory()
  uptime = time.time() - psutil.boot_time()

  try:
    freq = psutil.cpu_freq()
    cpu_ghz = round(freq.current / 1000.0, 2) if freq and freq.current else 0.0
  except Exception:
    cpu_ghz = 0.0

  path = "C:\\" if os.name == "nt" else "/"
  try:
    disk = psutil.disk_usage(path)
    disk_pct = disk.percent
    disk_total = round(disk.total / (1024**3), 2)
    disk_used = round(disk.used / (1024**3), 2)
  except Exception:
    disk_pct, disk_total, disk_used = 0.0, 0.0, 0.0

  return {
      "cpu": cpu,
      "cpu_ghz": cpu_ghz,
      "ram": ram.percent,
      "ram_total_gb": round(ram.total / (1024**3), 2),
      "ram_used_gb": round(ram.used / (1024**3), 2),
      "disk_percentage": disk_pct,
      "disk_total_gb": disk_total,
      "disk_used_gb": disk_used,
      "uptime": uptime,
      "disk_write_speed": disk_write_speed,
      "disk_read_speed": disk_read_speed,
  }


def get_top_processes():
  global _proc_cache

  top_cpu_name = "N/A"
  top_cpu_percent = 0.0
  top_ram_name = "N/A"
  top_ram_mb = 0.0

  cpu_count = psutil.cpu_count(logical=True) or 1
  current_pids = set()

  for proc in psutil.process_iter(["name", "memory_info"]):
    pid = proc.pid
    current_pids.add(pid)

    if pid in _proc_cache:
      proc_obj = _proc_cache[pid]
    else:
      try:
        proc.cpu_percent(interval=None)
        _proc_cache[pid] = proc
      except Exception:
        pass
      continue

    try:
      raw_cpu = proc_obj.cpu_percent(interval=None)
      cpu = raw_cpu / cpu_count

      mem_info = proc.info.get("memory_info")
      ram_mb = (mem_info.rss / (1024 * 1024)) if mem_info else 0.0
      name = proc.info.get("name") or "N/A"

      if cpu > top_cpu_percent:
        top_cpu_percent = cpu
        top_cpu_name = name

      if ram_mb > top_ram_mb:
        top_ram_mb = ram_mb
        top_ram_name = name

    except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
      continue

  for dead_pid in set(_proc_cache.keys()) - current_pids:
    _proc_cache.pop(dead_pid, None)

  return {
      "top_cpu_name": top_cpu_name,
      "top_cpu_percent": top_cpu_percent,
      "top_ram_name": top_ram_name,
      "top_ram_mb": top_ram_mb,
  }


def clear_screen():
  print("\033[2J\033[H", end="")


def main():
  init_db()
  print("========================================================")
  print("                 PC Dashboard + Control                 ")
  print("========================================================")
  print(f"Connecting to Wokwi simulation at {SERIAL_PORT}...")

  try:
    ser = serial.serial_for_url(SERIAL_PORT, baudrate=115200, timeout=0.05)
    print("Connected to ESP32 Serial Stream successfully!")
    log_event(
        source="SERIAL",
        event_type="connect",
        outcome="SUCCESS",
        details=SERIAL_PORT,
    )
  except Exception as e:
    print(
        f"Failed to connect to serial port: {e}. Make sure Wokwi is running."
    )
    log_event(
        source="SERIAL",
        event_type="connect",
        outcome="FAILED",
        details=str(e),
    )
    return

  # Prime readings
  psutil.cpu_percent(interval=None)
  prev_net = psutil.net_io_counters()
  last_bytes_sent = prev_net.bytes_sent
  last_bytes_recv = prev_net.bytes_recv

  disk = psutil.disk_io_counters()
  last_disk_write = disk.write_bytes if disk else 0
  last_disk_read = disk.read_bytes if disk else 0

  last_send_time = 0.0
  last_counter_time = time.time()
  last_proc_time = 0

  top_proc_data = {
      "top_cpu_name": "N/A",
      "top_cpu_percent": 0.0,
      "top_ram_name": "N/A",
      "top_ram_mb": 0.0,
  }

  try:
    while True:
      now = time.time()

      poll_serial_events(ser)

      if now - last_send_time >= UPDATE_INTERVAL:
        dt = now - last_counter_time
        if dt <= 0:
          dt = UPDATE_INTERVAL

        net = psutil.net_io_counters()
        net_down = (net.bytes_recv - last_bytes_recv) / dt
        net_up = (net.bytes_sent - last_bytes_sent) / dt
        last_bytes_recv = net.bytes_recv
        last_bytes_sent = net.bytes_sent

        curr_disk = psutil.disk_io_counters()
        if curr_disk:
          disk_read_speed = (curr_disk.read_bytes - last_disk_read) / dt
          disk_write_speed = (curr_disk.write_bytes - last_disk_write) / dt
          last_disk_read = curr_disk.read_bytes
          last_disk_write = curr_disk.write_bytes
        else:
          disk_read_speed = 0.0
          disk_write_speed = 0.0

        if now - last_proc_time >= 2.0:
          top_proc_data = get_top_processes()
          last_proc_time = now

        system_data = get_system_data(
            disk_write_speed=disk_write_speed, disk_read_speed=disk_read_speed
        )

        payload = {
            "cpu": int(system_data["cpu"]),
            "cpu_ghz": system_data["cpu_ghz"],
            "ram": int(system_data["ram"]),
            "ram_used_gb": (system_data["ram_used_gb"]),
            "ram_total_gb": (system_data["ram_total_gb"]),
            "disk": int(system_data["disk_percentage"]),
            "disk_r": f"{format_bytes(disk_read_speed)}/s",
            "disk_w": f"{format_bytes(disk_write_speed)}/s",
            "net_d": f"{format_bytes(net_down)}/s",
            "net_u": f"{format_bytes(net_up)}/s",
            "net_rx": format_bytes(net.bytes_recv),
            "net_tx": format_bytes(net.bytes_sent),
            "uptime": format_time(system_data["uptime"]),
            "top_cpu_name": top_proc_data["top_cpu_name"],
            "top_cpu_pct": round(top_proc_data["top_cpu_percent"], 1),
            "top_ram_name": top_proc_data["top_ram_name"],
            "top_cpu": (
                f"{top_proc_data['top_cpu_name'][:8]}:"
                f" {int(top_proc_data['top_cpu_percent'])}%"
            ),
            "top_ram": (
                f"{top_proc_data['top_ram_name'][:8]}:"
                f" {int(top_proc_data['top_ram_mb'])}M"
            ),
            "top_ram_pct": round(
                (
                    top_proc_data["top_ram_mb"]
                    / (system_data["ram_total_gb"] * 1024)
                )
                * 100
                if system_data["ram_total_gb"] > 0
                else 0.0,
                1,
            ),
        }

        try:
          data_line = json.dumps(payload) + "\n"
          ser.write(data_line.encode("utf-8"))
        except Exception as e:
          log_event(
              source="SERIAL",
              event_type="telemetry_send",
              outcome="FAILED",
              details=str(e),
          )

        stats = get_action_stats()
        recent = get_recent_actions(limit=3)

        clear_screen()
        """
        print(f"\n==================== SYSTEM MONITOR ====================")
        print(
            f"CPU : {system_data['cpu']:5.1f}% ({system_data['cpu_ghz']} GHz)"
        )
        print(
            f"RAM : {system_data['ram']:5.1f}%"
            f" ({system_data['ram_used_gb']} GB /"
            f" {system_data['ram_total_gb']} GB)"
        )
        print("-" * 56)
        print(
            f"Network Down: {format_bytes(net_down)}/s | Total RX:"
            f" {format_bytes(net.bytes_recv)}"
        )
        print(
            f"Network Up:   {format_bytes(net_up)}/s | Total TX:"
            f" {format_bytes(net.bytes_sent)}"
        )
        print(
            f"Disk Usage: {system_data['disk_used_gb']} GB /"
            f" {system_data['disk_total_gb']} GB"
            f" ({system_data['disk_percentage']} %)"
        )
        print(
            f"Disk Read: {format_bytes(disk_read_speed)}/s | Disk Write:"
            f" {format_bytes(disk_write_speed)}/s"
        )
        print("-" * 56)
        print(f"Uptime: {format_time(system_data['uptime'])}")
        print(
            "Top CPU Proc:"
            f" {top_proc_data['top_cpu_name'][:18]:<18}"
            f" ({top_proc_data['top_cpu_percent']:5.1f}%)"
        )
        print(
            "Top RAM Proc:"
            f" {top_proc_data['top_ram_name'][:18]:<18}"
            f" ({top_proc_data['top_ram_mb']:5.1f} MB)"
        )
        print("-" * 56)
        """
        print(
            f"Action Log -> Total: {stats['total']} | OK: {stats['success']} |"
            f" Fail: {stats['failed']}"
        )
        for item in recent:
          cmd_part = f" [{item['command']}]" if item["command"] else ""
          print(
              f"  [{item['timestamp']}] {item['source']}/{item['event_type']}"
              f"{cmd_part} -> {item['outcome']}"
          )
        print("========================================================")
        print("Press Ctrl+C to exit.")

        last_counter_time = now
        last_send_time = now

      time.sleep(0.02)

  except KeyboardInterrupt:
    print("\nExiting...")


if __name__ == "__main__":
  main()