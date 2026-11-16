import subprocess
import sys
from pathlib import Path

# Configuration
PORT = "rfc2217://127.0.0.1:4000"

PROJECT_DIR = Path(__file__).resolve().parent

FILES_TO_UPLOAD = [
    "ssd1306.py",
]


def main():

    print("\n" + "=" * 45)
    print("       PC DASHBOARD DEPLOYMENT")
    print("=" * 45)

    # Check required files
    required_files = FILES_TO_UPLOAD + ["main.py"]

    for filename in required_files:
        if not (PROJECT_DIR / filename).is_file():
            print(f"\nERROR: {filename} not found!")
            sys.exit(1)

    # Build mpremote command
    command = [
        sys.executable,
        "-m", "mpremote",
        "connect", f"port:{PORT}",
    ]

    # Upload dependencies
    for filename in FILES_TO_UPLOAD:
        command.extend([
            "fs", "cp", filename, f":{filename}",
            "+"
        ])

    # Execute dashboard
    command.extend([
        "run", "main.py"
    ])

    print("\nConnecting to Wokwi...")
    print("Uploading dependencies...")
    print("Starting dashboard...\n")

    try:

        result = subprocess.run(
            command,
            cwd=PROJECT_DIR,
            check=False
        )

        if result.returncode != 0:
            print("\nDEPLOYMENT FAILED.")
            sys.exit(result.returncode)

        print("\nDashboard stopped.")

    except KeyboardInterrupt:
        print("\nDashboard stopped by user.")

    except Exception as error:
        print(f"\nUnexpected error: {error}")
        sys.exit(1)


if __name__ == "__main__":
    main()