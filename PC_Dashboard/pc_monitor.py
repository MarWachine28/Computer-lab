import json
import os
import time
from datetime import datetime 
from pathlib import Path
import ctypes
import mss
import psutil
import serial

UPDATE_INTERVAL = 0.5  # seconds
FOLDER_PATH = "./my_screenshots"
_proc_cache = {}  # global cache for process info

# Connect directly to the running Wokwi simulation serial server port
SERIAL_PORT = "rfc2217://localhost:4000"


# ===========================================================
# Windows Virtual-Key Constants
# ===========================================================
# Microsofts Virtual Key hex codes for simulation
# physical media/volume buttons presses via Windows user32.dll

VK_VOLUME_UP = 0xAF
VK_VOLUME_DOWN = 0xAE
VK_VOLUME_MUTE = 0xAD
VK_MEDIA_NEXT_TRACK = 0xB0
VK_MEDIA_PREV_TRACK = 0xB1
VK_MEDIA_STOP = 0xB2
VK_MEDIA_PLAY_PAUSE = 0xB3

# tells when a key is being released (pushing key is represented by 0 as third arg)
KEYEVENTF_KEYUP = 0x0002 

# loads windows built in user32.dll system library so the script can call native Windows OS functions 
user32 = ctypes.windll.user32 


def tap_virtual_keys(vk_code: int):
  """ Simulates pressing and releasing a windows media/vol key. """
  # press
  user32.keybd_event(vk_code, 0, 0, 0) 

  time.sleep(0.03)
  # release
  user32.keybd_event(vk_code, 0, KEYEVENTF_KEYUP, 0)


def take_screenshot(folder_path: str, monitor: int = 1) -> str:
  """
  Captures a screenshot and saves in ./my_screenshots.

  monitor: index to capture (1 = primary monitor, 0 = all monitors).
  """

  # File Setup 
  output_folder = Path(folder_path)
  # Create the folder if it doesn't exist. Doesn't throw an error if it exists
  output_folder.mkdir(parents=True, exist_ok=True) 

  timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")         
  file_path = output_folder / f"screenshot_{timestamp}.png"

  with mss.mss() as sct:
    sct.shot(mon=monitor, output=str(file_path))

  return str(file_path)


# Map commands directly to actions in a dictionary 
"""
 Wrapping Lambda helps so that when the dictionary is created at startup
 it doesn't just run the actions immediately, rather packages it into a standby function and stored in dict  
 Lock workstation doesn't need lambda since it takes no args, can pass function object without parenthesis 
"""
COMMANDS = {
  "VOL_UP": lambda: tap_virtual_keys(VK_VOLUME_UP),
  "VOL_DOWN": lambda: tap_virtual_keys(VK_VOLUME_DOWN),
  "MUTE": lambda: tap_virtual_keys(VK_VOLUME_MUTE),
  "NEXT": lambda: tap_virtual_keys(VK_MEDIA_NEXT_TRACK),
  "PREV": lambda: tap_virtual_keys(VK_MEDIA_PREV_TRACK),
  "PLAY_PAUSE": lambda: tap_virtual_keys(VK_MEDIA_PLAY_PAUSE),
  "STOP": lambda: tap_virtual_keys(VK_MEDIA_STOP),
  "SNAPSHOT": lambda: take_screenshot("./my_screenshots"),
  "LOCK": user32.LockWorkStation,
}


def execute_pc_command(command: str) -> bool:
  """ Returns true when a command is executed successfully. """
  action = COMMANDS.get(command.upper())

  if not action: 
    return False
  try:
    action()
    return True
  except Exception:
    return False

""" 
# example usage
execute_pc_command("Vol_up")
execute_pc_command("snapshot")
execute_pc_command("Next")
"""       

# ===========================================================
# Unit conversion
# ===========================================================
def format_bytes(size):
  """ converting bytes (size) """

  for unit in ["B", "KB", "MB", "GB", "TB"]:
    if size < 1024.0:
      return f"{size:.2f} {unit}"
    size /= 1024
  return f"{size:.2f} PB"


def format_time(seconds):
  """ converting seconds """

  for unit in ["seconds", "minutes", "hours", "days"]:
    if seconds < 60.0:
      return f"{seconds:.2f} {unit}"
    seconds /= 60
  return f"{seconds:.2f} weeks"

# ===========================================================
# System data helpers
# ===========================================================
def get_system_data(disk_write_speed=0.0, disk_read_speed=0.0):
  """ Collects system data """

  cpu = psutil.cpu_percent(interval=None)
  ram = psutil.virtual_memory()
  uptime = time.time() - psutil.boot_time()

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
  print("========================================================")
  print("                 PC Dashboard + Control                 ")
  print("========================================================")
  print(f"Connecting to Wokwi simulation at {SERIAL_PORT}...")

  try:
    ser = serial.serial_for_url(SERIAL_PORT, baudrate=115200, timeout=1)
    print("Connected to ESP32 Serial Stream successfully!")
  except Exception as e:
    print(
        f"Failed to connect to serial port: {e}. Make sure Wokwi is running."
    )
    return

# ===========================================================
# Prime readings
# ===========================================================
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

      if now - last_send_time >= UPDATE_INTERVAL:
        dt = now - last_counter_time
        if dt <= 0:
          dt = UPDATE_INTERVAL

        # Compute network speeds
        net = psutil.net_io_counters()
        net_down = (net.bytes_recv - last_bytes_recv) / dt
        net_up = (net.bytes_sent - last_bytes_sent) / dt
        last_bytes_recv = net.bytes_recv
        last_bytes_sent = net.bytes_sent

        # Compute disk speeds
        curr_disk = psutil.disk_io_counters()
        if curr_disk:
          disk_read_speed = (curr_disk.read_bytes - last_disk_read) / dt
          disk_write_speed = (curr_disk.write_bytes - last_disk_write) / dt
          last_disk_read = curr_disk.read_bytes
          last_disk_write = curr_disk.write_bytes
        else:
          disk_read_speed = 0.0
          disk_write_speed = 0.0

        # Get process info
        if now - last_proc_time >= 2.0:
          top_proc_data = get_top_processes()
          last_proc_time = now

        # Get system info
        system_data = get_system_data(
            disk_write_speed=disk_write_speed, disk_read_speed=disk_read_speed
        )

        # Build payload matching main.py keys
        payload = {
            "cpu": int(system_data["cpu"]),
            "ram": int(system_data["ram"]),
            "disk": int(system_data["disk_percentage"]),
            "net": format_bytes(net_down),
        }

        # Stream data over serial to ESP32
        try:
          data_line = json.dumps(payload) + "\n"
          ser.write(data_line.encode("utf-8"))
        except Exception:
          pass

        # Terminal UI
        clear_screen()
        print(f"\n==================== SYSTEM MONITOR ====================")
        print(f"CPU : {system_data['cpu']:5.1f}%")
        print(
            f"RAM : {system_data['ram']:5.1f}%"
            f" ({system_data['ram_used_gb']} GB /"
            f" {system_data['ram_total_gb']} GB)"
        )
        print("-" * 56)
        print(f"Network Down: {format_bytes(net_down)} /s")
        print(f"Network Up: {format_bytes(net_up)} /s")
        print(
            f"Disk Usage: {system_data['disk_used_gb']} GB /"
            f" {system_data['disk_total_gb']} GB"
            f" ({system_data['disk_percentage']} %)"
        )
        print(f"Disk Read: {format_bytes(disk_read_speed)} /s")
        print(f"Disk Write: {format_bytes(disk_write_speed)} /s")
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
        print("========================================================")
        print("Press Ctrl+C to exit.")

        last_counter_time = now
        last_send_time = now

      time.sleep(0.02)

  except KeyboardInterrupt:
    print("\nExiting...")


if __name__ == "__main__":
  main()