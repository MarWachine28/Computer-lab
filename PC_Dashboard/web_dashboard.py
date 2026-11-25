import json
import os
import threading
import time
from pathlib import Path
from flask import Flask, jsonify, render_template, request, send_from_directory
import psutil
import serial

import pc_monitor

app = Flask(__name__)

state_lock = threading.Lock()
latest_telemetry = {
    "cpu": 0.0,
    "cpu_ghz": 0.0,
    "ram": 0.0,
    "ram_used_gb": 0.0,
    "ram_total_gb": 0.0,
    "disk_percentage": 0.0,
    "disk_used_gb": 0.0,
    "disk_total_gb": 0.0,
    "disk_read_speed": "0.0B/s",
    "disk_write_speed": "0.0B/s",
    "net_down": "0.0B/s",
    "net_up": "0.0B/s",
    "net_total_rx": "0.0B",
    "net_total_tx": "0.0B",
    "uptime": "0m 0s",
    "top_cpu_name": "N/A",
    "top_cpu_percent": 0.0,
    "top_ram_name": "N/A",
    "top_ram_mb": 0.0,
    "top_ram_pct": 0.0, 
    "health": "LOW",
    "serial_connected": False,
}


def compute_health(cpu: float, ram: float) -> str:
  peak = max(cpu, ram)
  if peak > 70:
    return "HIGH"
  if peak >= 50:
    return "MED"
  return "LOW"


def telemetry_and_serial_worker():
  """Collects PC metrics, bridges two-way serial with ESP32, and updates shared state."""
  pc_monitor.init_db()
  ser = None

  # Prime counters
  psutil.cpu_percent(interval=None)
  prev_net = psutil.net_io_counters()
  last_bytes_sent = prev_net.bytes_sent
  last_bytes_recv = prev_net.bytes_recv

  disk_io = psutil.disk_io_counters()
  last_disk_write = disk_io.write_bytes if disk_io else 0
  last_disk_read = disk_io.read_bytes if disk_io else 0

  last_send_time = 0.0
  last_counter_time = time.time()
  last_proc_time = 0.0
  last_serial_retry = 0.0

  top_proc_data = {
      "top_cpu_name": "N/A",
      "top_cpu_percent": 0.0,
      "top_ram_name": "N/A",
      "top_ram_mb": 0.0,
  }

  while True:
    now = time.time()

    # Auto-connect / reconnect serial bridge without crashing Flask if Wokwi isn't ready yet
    if ser is None and (now - last_serial_retry >= 3.0):
      last_serial_retry = now
      try:
        ser = serial.serial_for_url(
            pc_monitor.SERIAL_PORT, baudrate=115200, timeout=0.05
        )
        pc_monitor.log_event(
            source="SERIAL",
            event_type="connect",
            outcome="SUCCESS",
            details=pc_monitor.SERIAL_PORT,
        )
      except Exception:
        ser = None

    if ser is not None:
      pc_monitor.poll_serial_events(ser)

    if now - last_send_time >= pc_monitor.UPDATE_INTERVAL:
      dt = max(now - last_counter_time, pc_monitor.UPDATE_INTERVAL)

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
        top_proc_data = pc_monitor.get_top_processes()
        last_proc_time = now

      sys_data = pc_monitor.get_system_data(
          disk_write_speed=disk_write_speed, disk_read_speed=disk_read_speed
      )
      health = compute_health(sys_data["cpu"], sys_data["ram"])

      ram_total_gb = sys_data["ram_total_gb"]
      top_ram_pct = (
          round((top_proc_data["top_ram_mb"] / (ram_total_gb * 1024)) * 100, 1)
          if ram_total_gb > 0
          else 0.0 # skips division if total ram is 0 to prevent divide by zero
        )
      

      esp_payload = {
          "cpu": int(sys_data["cpu"]),
          "cpu_ghz": sys_data["cpu_ghz"],
          "ram": int(sys_data["ram"]),
          "ram_used_gb": sys_data["ram_used_gb"],
          "ram_total_gb": ram_total_gb,
          "disk": int(sys_data["disk_percentage"]),
          "disk_r": f"{pc_monitor.format_bytes(disk_read_speed)}/s",
          "disk_w": f"{pc_monitor.format_bytes(disk_write_speed)}/s",
          "net_d": f"{pc_monitor.format_bytes(net_down)}/s",
          "net_u": f"{pc_monitor.format_bytes(net_up)}/s",
          "net_rx": pc_monitor.format_bytes(net.bytes_recv),
          "net_tx": pc_monitor.format_bytes(net.bytes_sent),
          "uptime": pc_monitor.format_time(sys_data["uptime"]),
          "top_cpu": (
              f"{top_proc_data['top_cpu_name'][:8]}:"
              f" {int(top_proc_data['top_cpu_percent'])}%"
          ),
          "top_ram": (
              f"{top_proc_data['top_ram_name'][:8]}:"
              f" {int(top_proc_data['top_ram_mb'])}M"
          ),
          "top_cpu_name": top_proc_data["top_cpu_name"],
          "top_cpu_pct": round(top_proc_data["top_cpu_percent"], 1), 
          "top_ram_name": top_proc_data["top_ram_name"],
          "top_ram_pct": top_ram_pct, 
      }

      if ser is not None:
        try:
          ser.write((json.dumps(esp_payload) + "\n").encode("utf-8"))
        except Exception as e:
          pc_monitor.log_event(
              source="SERIAL",
              event_type="telemetry_send",
              outcome="FAILED",
              details=str(e),
          )
          try:
            ser.close()
          except Exception:
            pass
          ser = None

      with state_lock:
        latest_telemetry.update({
            "cpu": round(sys_data["cpu"], 1),
            "cpu_ghz": sys_data["cpu_ghz"],
            "ram": round(sys_data["ram"], 1),
            "ram_used_gb": sys_data["ram_used_gb"],
            "ram_total_gb": sys_data["ram_total_gb"],
            "disk_percentage": round(sys_data["disk_percentage"], 1),
            "disk_used_gb": sys_data["disk_used_gb"],
            "disk_total_gb": sys_data["disk_total_gb"],
            "disk_read_speed": f"{pc_monitor.format_bytes(disk_read_speed)}/s",
            "disk_write_speed": (
                f"{pc_monitor.format_bytes(disk_write_speed)}/s"
            ),
            "net_down": f"{pc_monitor.format_bytes(net_down)}/s",
            "net_up": f"{pc_monitor.format_bytes(net_up)}/s",
            "net_total_rx": pc_monitor.format_bytes(net.bytes_recv),
            "net_total_tx": pc_monitor.format_bytes(net.bytes_sent),
            "uptime": pc_monitor.format_time(sys_data["uptime"]),
            "top_cpu_name": top_proc_data["top_cpu_name"],
            "top_cpu_percent": round(top_proc_data["top_cpu_percent"], 1),
            "top_ram_name": top_proc_data["top_ram_name"],
            "top_ram_mb": round(top_proc_data["top_ram_mb"], 1),
            "top_ram_pct": top_ram_pct,
            "health": health,
            "serial_connected": ser is not None,
        })

      last_counter_time = now
      last_send_time = now

    time.sleep(0.02)


@app.route("/")
def index():
  return render_template("index.html")


@app.route("/api/status")
def api_status():
  with state_lock:
    metrics_copy = dict(latest_telemetry)
  stats = pc_monitor.get_action_stats()
  recent = pc_monitor.get_recent_actions(limit=15)
  return jsonify({
      "metrics": metrics_copy,
      "stats": stats,
      "recent_actions": recent,
  })


@app.route("/api/command", methods=["POST"])
def api_command():
  data = request.get_json(silent=True) or {}
  command = str(data.get("command", "")).strip().upper()
  if not command:
    return jsonify({"ok": False, "error": "Missing command"}), 400

  ok = pc_monitor.execute_pc_command(command)
  outcome = "SUCCESS" if ok else "FAILED"
  detail = f"cmd={command}" if ok else f"unknown_or_failed_cmd={command}"

  entry = pc_monitor.log_event(
      source="WEB",
      event_type="web_click",
      command=command,
      outcome=outcome,
      details=detail,
  )
  return jsonify({"ok": ok, "entry": entry}), (200 if ok else 400)


@app.route("/api/screenshots")
def api_screenshots():
  folder = Path(pc_monitor.FOLDER_PATH)
  if not folder.exists():
    return jsonify({"files": []})
  files = sorted(
      [f.name for f in folder.glob("*.png")],
      key=lambda name: (folder / name).stat().st_mtime,
      reverse=True,
  )
  return jsonify({"files": files[:8]})


@app.route("/screenshots/<path:filename>")
def serve_screenshot(filename):
  return send_from_directory(os.path.abspath(pc_monitor.FOLDER_PATH), filename)


if __name__ == "__main__":
  worker = threading.Thread(target=telemetry_and_serial_worker, daemon=True)
  worker.start()
  print("Web Dashboard running at http://127.0.0.1:5001")
  app.run(host="127.0.0.1", port=5001, debug=False)
# Port 5001: avoids whatever is sitting on 5000.
# host="127.0.0.1": only your own PC can open the dashboard