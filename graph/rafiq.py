#!/usr/bin/env python3
"""
rafiq.py — Rafiq Management Tool
Usage:
    python rafiq.py start       Start Rafiq in background
    python rafiq.py stop        Stop Rafiq
    python rafiq.py restart     Restart Rafiq
    python rafiq.py status      Show status
    python rafiq.py logs        Show recent logs
    python rafiq.py setup       Run setup wizard
"""
import os
import sys
import json
import signal
import subprocess
import time
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
PID_FILE = BASE_DIR / "rafiq.pid"
LOG_FILE = BASE_DIR / "logs" / "rafiq.log"
CONFIG_PATH = BASE_DIR / "config" / "config.json"
SETUP_FILE = BASE_DIR / "config" / "SETUP_COMPLETE.json"

# Colors
G = '\033[0;32m'  # Green
B = '\033[0;34m'  # Blue
Y = '\033[1;33m'  # Yellow
R = '\033[0;31m'  # Red
C = '\033[0;36m'  # Cyan
N = '\033[0m'     # Reset


def get_pid():
    """Read PID from file and check if process is alive."""
    if not PID_FILE.exists():
        return None
    pid = int(PID_FILE.read_text(encoding="utf-8").strip())
    try:
        os.kill(pid, 0)  # Check if process exists
        return pid
    except (OSError, ProcessLookupError):
        PID_FILE.unlink(missing_ok=True)
        return None


def cmd_start():
    pid = get_pid()
    if pid:
        print(f"{Y}Rafiq is already running (PID {pid}).{N}")
        return

    # Check if setup was done
    if not SETUP_FILE.exists():
        print(f"{Y}First-time setup required. Running setup wizard...{N}\n")
        subprocess.run([sys.executable, str(BASE_DIR / "graph" / "setup.py")])
        if not SETUP_FILE.exists():
            print(f"{R}Setup was not completed. Aborting.{N}")
            return

    print(f"{B}Starting Rafiq in background...{N}")
    (BASE_DIR / "logs").mkdir(exist_ok=True)

    # Start main.py as a background daemon
    log_out = open(LOG_FILE, "a", encoding="utf-8")
    proc = subprocess.Popen(
        [sys.executable, str(BASE_DIR / "graph" / "main.py")],
        cwd=str(BASE_DIR),
        stdout=log_out,
        stderr=log_out,
        start_new_session=True  # Detach from terminal
    )

    time.sleep(2)
    if proc.poll() is None:
        print(f"{G}✓ Rafiq started successfully (PID {proc.pid}){N}")
        print(f"  Logs: {Y}tail -f logs/rafiq.log{N}")
    else:
        print(f"{R}✗ Rafiq failed to start. Check logs/rafiq.log{N}")


def cmd_stop():
    pid = get_pid()
    if not pid:
        print(f"{Y}Rafiq is not running.{N}")
        return

    print(f"{R}Stopping Rafiq (PID {pid})...{N}")
    try:
        os.kill(pid, signal.SIGTERM)
        # Wait for clean shutdown
        for _ in range(10):
            try:
                os.kill(pid, 0)
                time.sleep(0.5)
            except (OSError, ProcessLookupError):
                break
        PID_FILE.unlink(missing_ok=True)
        print(f"{G}✓ Rafiq stopped.{N}")
    except Exception as e:
        print(f"{R}Error stopping: {e}{N}")


def cmd_restart():
    cmd_stop()
    time.sleep(1)
    cmd_start()


def cmd_status():
    pid = get_pid()

    print(f"\n{B}{'='*50}{N}")
    print(f"   {C}Rafiq Status{N}")
    print(f"{B}{'='*50}{N}\n")

    # Service
    if pid:
        print(f"  Service:     {G}● Running{N} (PID {pid})")
    else:
        print(f"  Service:     {R}● Stopped{N}")

    # Config
    if CONFIG_PATH.exists():
        with open(CONFIG_PATH, encoding="utf-8") as f:
            config = json.load(f)
        model = config.get("model_config", {}).get("local_model", "Unknown")
        mode = config.get("model_config", {}).get("mode", "local_only")
        print(f"  Model:       {Y}{model}{N}")
        print(f"  Mode:        {Y}{mode}{N}")

        # Channels
        channels = config.get("channels", {})
        print(f"\n  Channels:")
        for ch, enabled in channels.items():
            icon = f"{G}✓{N}" if enabled else f"{R}✗{N}"
            print(f"    {icon} {ch.capitalize()}")

    # Memory stats
    try:
        from agents.memory_agent.agent import get_memory_manager
        mgr = get_memory_manager()
        stats = mgr.get_memory_stats()
        total = sum(s["count"] for s in stats.values())
        print(f"\n  Memory:      {C}{total} items stored{N}")
    except Exception:
        pass

    # Setup status
    if SETUP_FILE.exists():
        print(f"\n  Setup:       {G}✓ Complete{N}")
    else:
        print(f"\n  Setup:       {R}✗ Not done{N}")

    print(f"\n{B}{'='*50}{N}\n")


def cmd_logs(n=50):
    if not LOG_FILE.exists():
        print(f"{Y}No logs found.{N}")
        return
    try:
        lines = max(1, int(n))
    except (TypeError, ValueError):
        print(f"{R}Line count must be a number.{N}")
        return
    # No shell: the count is an int and the path is passed as its own argument.
    subprocess.run(["tail", "-n", str(lines), str(LOG_FILE)])


def cmd_setup():
    subprocess.run([sys.executable, str(BASE_DIR / "graph" / "setup.py")])


def main():
    if len(sys.argv) < 2:
        print(f"""
{B}Rafiq AI Assistant — Management Tool{N}

  Usage: python rafiq.py <command>

  {G}start{N}      Start Rafiq in background
  {R}stop{N}       Stop Rafiq
  {Y}restart{N}    Restart Rafiq
  {C}status{N}     Show current status
  {C}logs{N}       Show recent logs
  {C}setup{N}      Run setup wizard
""")
        return

    cmd = sys.argv[1]
    actions = {
        "start": cmd_start,
        "stop": cmd_stop,
        "restart": cmd_restart,
        "status": cmd_status,
        "logs": cmd_logs,
        "setup": cmd_setup,
    }

    if cmd in actions:
        actions[cmd]()
    else:
        print(f"{R}Unknown command: {cmd}{N}")


if __name__ == "__main__":
    main()
