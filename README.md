# 🖥️📡 ESP32 Wireless PC Dashboard

A real-time wireless PC performance monitor built for our Computer and Media Lab course. This project connects an ESP32 microcontroller to your local PC via Wi-Fi to display system metrics on an OLED screen, navigate multi-page views with a rotary encoder, trigger remote PC screenshots, and provide hardware visual alerts.

---

## ✨ features

* **Multi-Page Dashboard Navigation:** Rotate a rotary encoder left or right to seamlessly flip between different stat pages on the OLED screen.
* **Comprehensive System Metrics:**
  * CPU & RAM usage percentages (with total/used GB stats)
  * Network upload and download speeds
  * System Uptime
  * Top CPU and RAM consuming processes
  * C: Drive disk usage percentage and total/used space
  * Disk read and write speeds
* **Wireless PC-to-ESP32 Sync:** Real-time data polling sent wirelessly over local Wi-Fi.
* **Remote Screenshot Trigger:** Pressing the rotary encoder knob in sends a signal back to the PC to instantly capture and save a screenshot.
* **Visual CPU Alert:** An external LED blinks red whenever host CPU usage exceeds 70%.

---

##  Team Task Allocation



### **Person 1: Host Python Script, PC Controls & OLED UI Expansion**
- **Focus:** Host system telemetry, Windows PC controls, simulation wiring, OLED UI pages, and payload updates.
- **Tasks:**
  - Build `pc_monitor.py` using `psutil` and `mss` to collect CPU, RAM, disk/network speeds, uptime, and top CPU/RAM processes, and wire up the initial Wokwi simulation circuit.
  - Implement Windows PC control commands using `Windows Virtual-key codes` (volume, media playback, screenshot capture, and workstation lock) triggered from the ESP32 and web dashboard.
  - Refine the PC controls OLED menu screens and add Pages 5 and 6 (`Top CPU` and `Top RAM`) to the telemetry display.
  - Update telemetry payloads across the host, web bridge, and ESP32 so process names, percentages, and memory figures stay aligned.

### **Person 2: ESP32 Firmware, Deployment, Web Dashboard & Logging**
- **Focus:** Microcontroller firmware, Wokwi deployment automation, rotary/RGB hardware behavior, Flask web dashboard, and SQLite event logging.
- **Tasks:**
  - Set up initial Wokwi deployment and firmware files (`deploy.py`, `main.py`, `ssd1306.py`, and `wokwi.toml`) using `mpremote`.
  - Implement Wi-Fi connection/auto-reconnect handling, rotary encoder rotation/press/hold controls, RGB health indicators, and command/event communication with the host.
  - Build and update the Flask web dashboard (`web_dashboard.py` and `index.html`) along with hold-to-open PC controls and SQLite action history logging.

### **Person 3: OLED UI Layout & Multi-Page Navigation**
* **focus:** User interface design, screen layout, and page-flipping logic.
* **Tasks:**
  * Design the state machine for page switching (e.g., Page 1: CPU/RAM, Page 2: Network/Uptime, Page 3: Disk/Top Processes) driven by the rotary encoder input.
  * Format clean, readable text layouts on the SSD1306 OLED display without overlapping.
  * Map incoming JSON/query parameters dynamically to the active display page.

---

## 🛠️ Tech Stack
* **Host PC:** Python (`psutil`, `requests`, `pyautogui`)
* **Microcontroller:** ESP32
* **Firmware:** MicroPython
* **Simulation:** Wokwi Simulator (VS Code extension)
* **Peripherals:** SSD1306 OLED Display, Rotary Encoder, Red LED

---

### Detailed summary
Created deploy, main and ssd130d. main.py is the main application file that runs on the ESP32. ssd1306.py is the supporting driver that allows the ESP32 to communicate with the OLED display, got it from the wokwi docs. deploy.py is basically for automating the deployment of the PC dashboard to the ESP32 sim; it checks that the required files (ssd1306.py and main.py) exist, connects to the ESP32 through Wokwi using mpremote instead of entering the prompts each time on bash or cmd, uploads ssd1306.py to the ESP32 and executes main.py to start the dashboard. the micropython.bin is the same one we use in class, also the wokwi.toml, didn't push those.

### How to run the sim
After all has been setup, do the following:
* start the Wokwi ESP32 simulation.
* Wait for the ESP32 to finish booting
* Click inside the Wokwi REPL/serial console.
* press Ctrl+A and confirm you see: raw REPL; CTRL-B to exit >
* leave the simulator running
* run deploy.py and then pc_monitor.py

---
Implemented two-way serial controls, RGB health status, and SQLite event logging. Added the rotary encoder action menu and SAVE (Ctrl+S) command support in pc_monitor.py and main.py: Log ESP32/serial events and command outcomes to SQLite and update diagram.json and firmware with RGB LED health indicators and Wi-Fi auto-reconnect



## Web Dashboard & Controls Update

- **6-Page OLED Telemetry & Hold-to-Open PC Controls:** Rotating the KY-040 encoder cycles through six OLED views (`1: Overview`, `2: Performance`, `3: Network`, `4: System Health`, `5: Top CPU`, `Top RAM`)[cite: 1]. Holding the knob down enters/exits PC controls, where scrolling adjusts volume (`VOL_UP` / `VOL_DOWN`), clicking in the volume menu triggers `MUTE`, and clicking other items triggers media, screenshot (`SNAPSHOT`), or lock (`LOCK`) commands[cite: 1].
- **Flask Web Dashboard (`web_dashboard.py` & `templates/index.html`):** Serves live system telemetry (CPU/RAM, CPU frequency, C: drive usage and read/write speeds, network down/up speeds and total RX/TX, uptime, and top CPU/RAM processes), remote PC control buttons, recent screenshots from `./my_screenshots`, and action statistics/history from `action_history.db`.
- **Running with the Web Dashboard:** Start Wokwi, enter raw REPL (`Ctrl+A`), run `python deploy.py`, and then run `python web_dashboard.py` (no separate `pc_monitor.py` process needed) and open `http://127.0.0.1:5001`.
