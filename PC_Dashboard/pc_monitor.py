import psutil
import time
import os


UPDATE_INTERVAL = 0.5  # seconds
_proc_cache = {} # global cache for process info


def format_bytes(size):
    for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
        if size < 1024.0:
            return f"{size:.2f} {unit}"
        size /= 1024
    return f"{size:.2f} PB"

def format_time(seconds):
    for unit in ['seconds', 'minutes', 'hours', 'days']:
        if seconds < 60.0:
            return f"{seconds:.2f} {unit}"
        seconds /= 60
    return f"{seconds:.2f} weeks"


# Get system data
def get_system_data(disk_write_speed=0.0, disk_read_speed=0.0):
 
    # CPU / RAM
    cpu = psutil.cpu_percent(interval=None)
    ram = psutil.virtual_memory()
    uptime = time.time() - psutil.boot_time()

    path = 'C:\\' if os.name == 'nt' else '/'
    try:
        disk = psutil.disk_usage(path)
        disk_pct = disk.percent
        disk_total = round(disk.total / (1024 ** 3), 2)
        disk_used = round(disk.used / (1024 ** 3), 2)
    except Exception:
        disk_pct, disk_total, disk_used = 0.0, 0.0, 0.0


    return {
        "cpu": cpu,
        "ram": ram.percent,
        "ram_total_gb": round(ram.total / (1024 ** 3), 2),
        "ram_used_gb": round(ram.used / (1024 ** 3), 2),
        "disk_percentage": disk_pct,
        "disk_total_gb": disk_total,
        "disk_used_gb": disk_used,
        "uptime": uptime,
        "disk_write_speed": disk_write_speed,
        "disk_read_speed": disk_read_speed
    }



def get_top_processes():
    global _proc_cache

    top_cpu_name = "N/A"
    top_cpu_percent = 0.0
    top_ram_name = "N/A"
    top_ram_mb= 0.0

    cpu_count = psutil.cpu_count(logical=True) or 1  # Avoid division by zero

    current_pids = set()

    for proc in psutil.process_iter(
        ["name", "memory_info"]
    ):
        pid = proc.pid
        current_pids.add(pid)

        if pid in _proc_cache:
            proc_obj = _proc_cache[pid]
        else:
            proc.cpu_percent(interval=None)  # baseline reading
            _proc_cache[pid] = proc
            continue 
        
        try: 
            # psutil process.cpu_percent() can exceed 100% on multi-core systems.
            # Need to divide by num of logical CPU count for task manager like behavior.
            raw_cpu = proc_obj.cpu_percent(interval=None)
            cpu= raw_cpu / cpu_count

            mem_info = proc.info.get("memory_info")

            ram_mb = (
                mem_info.rss / (1024 * 1024) 
                if mem_info else 0.0
            )

            name = proc.info.get("name") or "N/A"

            if cpu > top_cpu_percent:
                top_cpu_percent = cpu
                top_cpu_name = name

            if ram_mb > top_ram_mb:
                top_ram_mb = ram_mb
                top_ram_name = name

        except (
            psutil.NoSuchProcess,
            psutil.AccessDenied,
            psutil.ZombieProcess
        ):
            continue

    for dead_pid in set(_proc_cache.keys()) - current_pids:
        _proc_cache.pop(dead_pid, None)
    return {
        "top_cpu_name": top_cpu_name,
        "top_cpu_percent": top_cpu_percent,
        "top_ram_name": top_ram_name,
        "top_ram_mb": top_ram_mb
    }


def clear_screen():
    print("\033[2J\033[H", end="")

def main():

    print("========================================================")
    print("                 PC Dashboard + Control                 ")
    print("========================================================")
    print("Loading system monitor... Press Ctrl+C to exit.")

    # Prime Initial readings (since CPU and RAM readings are calculated over time)
    psutil.cpu_percent(interval=None)

    # Prime network readings
    prev_net = psutil.net_io_counters()
    last_bytes_sent = prev_net.bytes_sent
    last_bytes_recv = prev_net.bytes_recv

    # Prime disk readings
    disk = psutil.disk_io_counters()
    last_disk_write = disk.write_bytes if disk else 0
    last_disk_read = disk.read_bytes if disk else 0

    # Timing baseline
    last_send_time = 0.0
    last_counter_time = time.time()
    last_proc_time = 0 

    top_proc_data = {
        "top_cpu_name": "N/A",
        "top_cpu_percent": 0.0,
        "top_ram_name": "N/A",
        "top_ram_mb": 0.0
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
                    disk_read_spead = (curr_disk.read_bytes - last_disk_read) / dt
                    disk_write_speed = (curr_disk.write_bytes - last_disk_write) / dt
                    last_disk_read = curr_disk.read_bytes
                    last_disk_write = curr_disk.write_bytes
                else:
                    disk_read_spead = 0.0
                    disk_write_speed = 0.0

                # Get process info
                if now - last_proc_time >= 2.0:
                    top_proc_data = get_top_processes()
                    last_proc_time = now

                # Get system info
                system_data = get_system_data(
                    disk_write_speed = disk_write_speed, 
                    disk_read_speed = disk_read_spead
                )

                # Display results
                clear_screen()

                print(f"\n==================== SYSTEM MONITOR ====================")
                print(f"CPU : {system_data['cpu']:5.1f}%")
                print(f"RAM : {system_data['ram']:5.1f}% ({system_data['ram_used_gb']} GB / {system_data['ram_total_gb']}) GB")
                print("-" * 56)
                print(f"Network Down: {format_bytes(net_down)} /s")
                print(f"Network Up: {format_bytes(net_up)} /s")
                print(f"Disk Usage: {system_data['disk_used_gb']} GB / {system_data['disk_total_gb']} GB ({system_data['disk_percentage']} %)")
                print(f"Disk Read: {format_bytes(disk_read_spead)} /s")
                print(f"Disk Write: {format_bytes(disk_write_speed)} /s")
                print("-" * 56)
                print(f"Uptime: {format_time(system_data['uptime'])}")
                print(f"Top CPU Proc: {top_proc_data['top_cpu_name'][:18]:<18} ({top_proc_data['top_cpu_percent']:5.1f}%)")
                print(f"Top RAM Proc: {top_proc_data['top_ram_name'][:18]:<18} ({top_proc_data['top_ram_mb']:5.1f} MB)")
                print("========================================================")
                print("Press Ctrl+C to exit.")

                # reset interval timers 
                last_counter_time = now 
                last_send_time = now

            # Fast control polling without burning the cpu
            time.sleep(0.02)

    except KeyboardInterrupt:
        print("\nExiting...")


if __name__ == "__main__":
    main()



        

# USE THIS MONITOR TO SEND DATA TO ESP32 !!!!



# CPU || RAM || NETWORK || TOP CPU SYS Idle Pr 