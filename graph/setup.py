#!/usr/bin/env python3
"""
setup.py — Rafiq First-Time Setup Wizard
Run once. After completion, use 'scripts/run' to launch.
"""
import os
import sys
import json
import subprocess
import shutil
import time
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
from utils.atomic_json import write_json_atomic
CONFIG_PATH = BASE_DIR / "config" / "config.json"
ENV_DIR = BASE_DIR / "config" / "envs"
SERVICES_ENV = ENV_DIR / "services.env"
SETUP_FILE = BASE_DIR / "config" / "SETUP_COMPLETE.json"

# Colors for terminal
G = "\033[32m"  # Green
Y = "\033[33m"  # Yellow
R = "\033[31m"  # Red
B = "\033[34m"  # Blue
C = "\033[36m"  # Cyan
N = "\033[0m"   # Reset

def banner():
    print(f"""{C}
  ██████╗  █████╗ ███████╗██╗ ██████╗ 
  ██╔══██╗██╔══██╗██╔════╝██║██╔═══██╗
  ██████╔╝███████║█████╗  ██║██║   ██║
  ██╔══██╗██╔══██║██╔══╝  ██║██║▄▄ ██║
  ██║  ██║██║  ██║██║     ██║╚██████╔╝
  ╚═╝  ╚═╝╚═╝  ╚═╝╚═╝     ╚═╝ ╚══▀▀═╝ 

  AI Assistant — First-Time Setup
{N}""")

def load_config():
    if CONFIG_PATH.exists():
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"model_config": {}}

def save_config(config):
    """Replace config.json in one step.

    The wizard and the app both read this file, and it holds the model mode,
    the provider and the API key. Writing it in place meant an interrupted
    write left it truncated, and every later start failed to read the app's own
    config.
    """
    write_json_atomic(CONFIG_PATH, config, indent=4)

def save_env(key, value):
    """Write one credential to the env file the app loads.

    Goes through utils.env_store, the one writer that validates the key and
    the value and replaces the file atomically and privately. This wizard used
    to write the file in place with default permissions, so the credentials it
    collected were world-readable and could be truncated by an interrupted
    write.
    """
    from utils.env_store import write_values

    write_values({key: value}, path=SERVICES_ENV)

# ─── Step 1: Requirements ────────────────────────────────────────
def step_1():
    print(f"\n{Y}[Step 1/5] Checking requirements...{N}\n")
    
    print("  Installing Python packages... ", end="", flush=True)
    subprocess.run([sys.executable, "-m", "pip", "install", "-r", str(BASE_DIR / "requirements/base.txt")], 
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(f"{G}✓ Done{N}")

    print("  Checking Node.js... ", end="", flush=True)
    node = shutil.which("node")
    if node:
        print(f"{G}✓ Found{N}")
        print("  Installing WhatsApp Node dependencies... ", end="", flush=True)
        subprocess.run(["npm", "install"], cwd=str(BASE_DIR / "integrations" / "whatsapp"),
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print(f"{G}✓ Done{N}")
    else:
        print(f"{R}✗ Not found. Please install Node.js.{N}")

    print(f"\n  {G}✓ Requirements check complete{N}")

# ─── Step 2: Channel Selection ───────────────────────────────────
def step_2(config):
    print(f"\n{Y}[Step 2/5] Select communication channels{N}\n")
    print("  [1] Telegram  — Recommended, fast, full features")
    print("  [2] WhatsApp  — Requires QR scan")
    print("  [3] Email     — Gmail / Outlook")
    print("  [4] Spotify   — Music control")
    print("  [5] AI Wallet — Crypto management")
    print("  [6] MCP       — Universal tools (Drive, Slack, etc)")
    print("  [7] All")
    print("  [0] Skip      — Web UI only\n")
    
    choice = input("  Your choice (e.g. 1 or 1,3): ").strip()
    channels = {"telegram": False, "whatsapp": False, "email": False, "spotify": False, "wallet": False, "mcp": False}
    if '7' in choice:
        channels = {k: True for k in channels}
    else:
        if '1' in choice: channels["telegram"] = True
        if '2' in choice: channels["whatsapp"] = True
        if '3' in choice: channels["email"] = True
        if '4' in choice: channels["spotify"] = True
        if '5' in choice: channels["wallet"] = True
        if '6' in choice: channels["mcp"] = True
    
    return channels

# ─── Step 3: Configure Channels ──────────────────────────────────
def step_3(channels, config):
    if channels.get("telegram"):
        step_3_telegram()
    if channels.get("whatsapp"):
        print(f"\n{Y}[Step 3] WhatsApp Setup{N}\n")
        print(f"  {B}Starting WhatsApp bridge for linking...{N}")
        
        wa_script = BASE_DIR / "integrations" / "whatsapp" / "server.js"
        if wa_script.exists():
            try:
                import pty, select, signal
                print(f"  {C}Scan the QR code with your phone when it appears.{N}")
                print(f"  {G}Setup will continue automatically once connected.{N}\n")
                
                master, slave = pty.openpty()
                process = subprocess.Popen(["node", str(wa_script)], cwd=str(wa_script.parent), stdout=slave, stderr=slave)
                os.close(slave)
                
                linked = False
                old_handler = signal.signal(signal.SIGINT, signal.SIG_IGN)
                try:
                    buf = ""
                    while True:
                        if select.select([master], [], [], 1.0)[0]:
                            try:
                                data = os.read(master, 4096).decode('utf-8', errors='replace')
                            except OSError: break
                            print(data, end="", flush=True)
                            buf += data
                            if "WhatsApp Client is ready!" in buf:
                                linked = True
                                print(f"\n  {G}✓ WhatsApp Linked Successfully!{N}")
                                break
                        if process.poll() is not None: break
                finally:
                    signal.signal(signal.SIGINT, old_handler)
                    os.close(master)
                    process.terminate()
                
                if not linked: print(f"  {Y}WhatsApp bridge exited before linking.{N}")
            except Exception as e: print(f"  {R}Failed to start WhatsApp bridge: {e}{N}")
        else: print(f"  {R}WhatsApp bridge script not found.{N}")

    if channels.get("email"):
        print(f"\n{Y}[Step 3] Email Setup (Legacy/SMTP){N}\n")
        print(f"  {C}Note: We recommend linking Gmail via the Web Dashboard later for better security.{N}")
        email_user = input("  Email Address (Enter to skip): ").strip()
        if email_user:
            email_pass = input("  App Password / Password: ").strip()
            config["model_config"]["email"] = {"user": email_user, "pass": email_pass}
            save_config(config)
            print(f"{G}✓ Email credentials saved.{N}")
    
    if channels.get("spotify"):
        print(f"\n{Y}[Step 3] Spotify Setup{N}\n")
        print(f"  {C}Get your Access Token from developer.spotify.com{N}")
        token = input("  Paste Spotify Access Token (Enter to skip): ").strip()
        if token: save_env("SPOTIFY_ACCESS_TOKEN", token)

    if channels.get("mcp"):
        print(f"\n{Y}[Step 3] MCP & Notion Setup{N}\n")
        print(f"  {C}Modern Notion integration is now part of the MCP Gateway.{N}")
        notion_key = input(f"  Paste Notion API Key ({C}Enter to skip{N}): ").strip()
        if notion_key: save_env("NOTION_API_KEY", notion_key)
        print(f"  {G}✓ MCP/Notion configuration ready.{N}")

    if channels.get("github"):
        print(f"\n{Y}[Step 3] GitHub (Optional){N}\n")
        token = input("  GitHub PAT for private repos (Enter to skip): ").strip()
        if token: save_env("GITHUB_TOKEN", token)

def step_3_telegram():
    print(f"\n{Y}[Step 3] Telegram Setup{N}\n")
    print("  1. Open Telegram → @BotFather → /newbot")
    token = input(f"  Paste TOKEN here ({C}Enter to skip{N}): ").strip()
    if not token: return
    
    try:
        import urllib.request, ssl
        ctx = ssl.create_default_context()
        url = f"https://api.telegram.org/bot{token}/getMe"
        with urllib.request.urlopen(url, context=ctx, timeout=10) as r:
            data = json.load(r)
            if data.get("ok"):
                save_env("TELEGRAM_BOT_TOKEN", token)
                print(f"  {G}✓ Bot Connected: {data['result']['first_name']}{N}")
    except Exception as e:
        print(f"  {R}Verification failed: {e}{N}")
        if input(f"  {Y}Try again? [Y/n]: {N}").lower() != 'n': step_3_telegram()

# ─── Step 4: Model Setup ─────────────────────────────────────────
def step_4(config):
    print(f"\n{Y}[Step 4/5] Model Setup (Ollama){N}\n")
    try:
        import requests
        resp = requests.get("http://localhost:11434/api/tags", timeout=2)
        models = [m["name"] for m in resp.json().get("models", [])]
        if models:
            for i, name in enumerate(models): print(f"    {i+1}) {name}")
            print(f"    {C}0) Skip / Configure Later{N}")
            choice = input(f"\n  Select model [1]: ").strip() or "1"
            if choice == "0": return
            idx = int(choice) - 1
            config["model_config"]["local_model"] = models[idx] if 0 <= idx < len(models) else models[0]
            save_config(config)
    except Exception:
        print(f"    {R}Ollama not running. Skipping local model setup.{N}")

# ─── Step 5: Finalize ────────────────────────────────────────────
def step_5():
    # The web app reads this marker to decide whether onboarding is done, and a
    # truncated marker reads as "not done". Replace it in one step, and only
    # print the completion banner once the file is on disk.
    write_json_atomic(
        SETUP_FILE,
        {"status": "complete", "date": time.strftime("%Y-%m-%d %H:%M:%S")},
        indent=None,
    )
    
    print(f"""
{G}{'='*50}
  ✓ Rafiq Setup Complete!

  Note: To link Google Calendar, use the 'Login with Google'
  button on the Web Dashboard after starting the app.

  To start: python graph/main.py
{'='*50}{N}
""")

# ─── Connection Manager Logic ────────────────────────────────────
def check_status():
    if SERVICES_ENV.exists():
        with open(SERVICES_ENV, "r", encoding="utf-8") as f:
            for line in f:
                if "=" in line:
                    p = line.strip().split("=", 1)
                    if len(p) == 2: os.environ[p[0]] = p[1]
    config = load_config()
    return {
        "telegram": os.environ.get("TELEGRAM_BOT_TOKEN") is not None and len(os.environ.get("TELEGRAM_BOT_TOKEN")) > 10,
        "whatsapp": (BASE_DIR / "integrations" / "whatsapp" / ".wwebjs_auth").exists(),
        "notion": os.environ.get("NOTION_API_KEY") is not None and len(os.environ.get("NOTION_API_KEY")) > 10,
        "email": "email" in config.get("model_config", {}),
        "github": os.environ.get("GITHUB_TOKEN") is not None and len(os.environ.get("GITHUB_TOKEN")) > 10
    }

def management_menu():
    while True:
        status = check_status()
        svcs = [("Telegram", "telegram"), ("WhatsApp", "whatsapp"), ("Notion", "notion"), ("Email", "email"), ("GitHub", "github")]
        print(f"\n{Y}[Connection Manager]{N}\n")
        for i, (n, k) in enumerate(svcs):
            print(f"  {i+1}) {n:10} [{'Connected' if status[k] else 'Disconnected'}]")
        print(f"  0) Exit")
        c = input("\n  Select service: ").strip()
        if c == "0" or not c: break
        try:
            n, k = svcs[int(c)-1]
            opt = input(f"  1) Reconnect 2) Reset: ").strip()
            if opt == "1": step_3({k: True}, load_config())
            elif opt == "2":
                if k == "whatsapp": shutil.rmtree(BASE_DIR/"integrations"/"whatsapp"/".wwebjs_auth", ignore_errors=True)
                elif k == "email": 
                    conf = load_config()
                    if "email" in conf["model_config"]: del conf["model_config"]["email"]; save_config(conf)
                else: save_env(k.upper() + "_API_KEY" if k=="notion" else k.upper() + "_BOT_TOKEN" if k=="telegram" else k.upper() + "_TOKEN", "")
                print(f"  {G}✓ Reset.{N}")
        except Exception: pass

def link_missing():
    while True:
        status = check_status()
        missing = [(n, k) for n, k in [("Telegram", "telegram"), ("WhatsApp", "whatsapp"), ("Notion", "notion"), ("Email", "email"), ("GitHub", "github")] if not status[k]]
        if not missing:
            print(f"\n  {G}✨ All services are connected!{N}")
            break
        print(f"\n{Y}[Link Disconnected Services]{N}")
        for i, (n, k) in enumerate(missing): print(f"  {i+1}) Link {n}")
        print(f"  0) Back")
        c = input(f"\n  Select: ").strip()
        if c == "0" or not c: break
        try: step_3({missing[int(c)-1][1]: True}, load_config())
        except Exception: pass

def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--manage", action="store_true")
    parser.add_argument("--missing", action="store_true")
    args = parser.parse_args()
    banner()
    if args.manage: management_menu(); return
    if args.missing: link_missing(); return
    if SETUP_FILE.exists():
        if input(f"  Already setup. Reset? [y/N]: ").lower() != 'y': return
    step_1()
    channels = step_2(load_config())
    step_3(channels, load_config())
    step_4(load_config())
    step_5()

if __name__ == "__main__":
    main()
