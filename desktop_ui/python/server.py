import asyncio
import websockets
import json
import sys
import os
import socket
import subprocess
import platform
import random
import time
import logging
from datetime import datetime
from pathlib import Path
from aiohttp import web

if sys.platform == 'win32':
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

log_dir = Path(__file__).parent.parent / 'logs'
log_dir.mkdir(exist_ok=True)
log_file = log_dir / f"server_{datetime.now().strftime('%Y%m%d')}.log"

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(log_file, encoding='utf-8')
    ]
)
logger = logging.getLogger(__name__)
logging.getLogger('websockets.server').setLevel(logging.CRITICAL)
logging.getLogger('websockets').setLevel(logging.CRITICAL)

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from monitor import SystemMonitor

import warnings
warnings.filterwarnings('ignore', category=FutureWarning)

def load_env():
    env_vars = {}
    project_env = Path(__file__).parent.parent / '.env'
    if project_env.exists():
        try:
            with open(project_env, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith('#') and '=' in line:
                        key, value = line.split('=', 1)
                        env_vars[key.strip()] = value.strip()
            logger.info(f"[ENV] Loaded: {project_env}")
        except Exception as e:
            logger.error(f"[ENV] Error: {e}")
    return env_vars

ENV = load_env()

class WebSocketServer:
    def __init__(self, host='localhost', port=None):
        self.host = host
        self.port = port if port is not None else int(ENV.get('DEFAULT_PORT', 8765))
        self.http_port = 8766
        self.monitor = SystemMonitor()
        self.clients = set()
        
    async def handle_http_command(self, request):
        try:
            data = await request.json()
            if not data:
                return web.json_response({"status": "error", "message": "Empty body"}, status=400)
            
            # Broadcast the command to all connected websocket clients
            disconnected = set()
            for ws in self.clients:
                try:
                    await ws.send(json.dumps(data))
                except Exception:
                    disconnected.add(ws)
            
            self.clients -= disconnected
            return web.json_response({"status": "success", "message": f"Broadcasted to {len(self.clients)} clients"})
        except Exception as e:
            logger.error(f"[HTTP] Error processing command: {e}")
            return web.json_response({"status": "error", "message": str(e)}, status=500)

    def is_port_in_use(self, port):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            return s.connect_ex(('localhost', port)) == 0

    def kill_process_on_port(self, port):
        """Event，Event"""
        system = platform.system()
        killed_pids = []
        max_wait_seconds = 15

        try:
            if system == "Windows":
                result = subprocess.run(
                    f'netstat -ano | findstr :{port}',
                    shell=True,
                    capture_output=True,
                    text=True,
                    encoding='utf-8',
                    errors='replace',
                    timeout=10
                )

                if result.stdout:
                    logger.info(f"[Port {port}] Found processes:")
                    for line in result.stdout.strip().split('\n'):
                        if line and (':'+str(port)) in line:
                            parts = line.split()
                            if len(parts) >= 5:
                                pid = parts[-1]
                                if pid.isdigit() and pid not in killed_pids and pid != '0':
                                    logger.info(f"[Port {port}] Killing PID {pid}...")
                                    kill_result = subprocess.run(
                                        f'taskkill /F /PID {pid}',
                                        shell=True,
                                        capture_output=True,
                                        text=True,
                                        timeout=10
                                    )

                                    if kill_result.returncode == 0:
                                        logger.info(f"[Port {port}] ✅ Killed PID {pid}")
                                        killed_pids.append(pid)
                                    else:
                                        logger.warning(f"[Port {port}] ❌ Failed to kill PID {pid}: {kill_result.stderr}")

                if killed_pids:
                    logger.info(f"[Port {port}] Waiting for port to release ({max_wait_seconds}s max)...")
                    wait_count = 0
                    while wait_count < max_wait_seconds:
                        time.sleep(1.0)
                        wait_count += 1
                        if not self.is_port_in_use(port):
                            logger.info(f"[Port {port}] ✅ Port released after {wait_count}s!")
                            return True
                        if wait_count % 3 == 0:
                            logger.info(f"[Port {port}] ⏳ Still waiting... ({wait_count}/{max_wait_seconds}s)")

                    logger.warning(f"[Port {port}] ⚠️ Port still in use after {max_wait_seconds}s")
                    return False

        except Exception as e:
            logger.error(f"[Port {port}] Error killing process: {e}")

        return len(killed_pids) > 0

    def find_available_port(self, start_port=8765, max_attempts=10):
        for port in range(start_port, start_port + max_attempts):
            if not self.is_port_in_use(port):
                return port
        return None

    async def generate_topic_with_llm(self, context='casual'):
        """Event，Event OpenClaw Gateway API"""
        logger.warning("[WS] Topic generation requested, but LLM is disabled (use frontend API)")
        return None

    async def handler(self, websocket):
        self.clients.add(websocket)
        logger.info(f"[WS] Connected: {websocket.remote_address}")

        try:
            await websocket.send(json.dumps({
                "type": "init",
                "message": "Hajixia server started",
                "version": "0.1.0"
            }))

            last_status_time = 0
            status_interval = 1.0

            while True:
                current_time = time.time()

                try:
                    message = await asyncio.wait_for(websocket.recv(), timeout=0.1)
                    data = json.loads(message)
                    self.last_interaction_time = time.time()

                    if data.get('type') == 'ping':
                        await websocket.send(json.dumps({"type": "pong"}))

                    system_data = self.monitor.get_all_data()
                    await websocket.send(json.dumps({
                        "type": "system_status",
                        **system_data
                    }))
                    last_status_time = current_time

                except asyncio.TimeoutError:
                    if current_time - last_status_time >= status_interval:
                        system_data = self.monitor.get_all_data()

                        await websocket.send(json.dumps({
                            "type": "system_status",
                            **system_data
                        }))

                        last_status_time = current_time
                    continue
                except (EOFError, websockets.exceptions.InvalidMessage, websockets.exceptions.InvalidHandshake):
                    continue
                except json.JSONDecodeError:
                    continue

        except websockets.exceptions.ConnectionClosed:
            logger.info(f"[WS] Disconnected")
        except websockets.exceptions.InvalidMessage:
            pass
        finally:
            self.clients.discard(websocket)

    async def start(self):
        logger.info("[Hajixia] Starting...")

        if self.is_port_in_use(self.port):
            logger.warning(f"[Pre-Cleanup] Port {self.port} in use, cleaning up...")
            self.kill_process_on_port(self.port)
            await asyncio.sleep(2)

        # Step 1: Try to kill existing process on default port (max 3 attempts)
        max_attempts = 3
        for attempt in range(max_attempts):
            if self.is_port_in_use(self.port):
                logger.warning(f"[Attempt {attempt+1}/{max_attempts}] Port {self.port} in use!")

                if self.kill_process_on_port(self.port):
                    logger.info("[OK] Process killed, waiting for port to release...")
                    await asyncio.sleep(2)

                    # Verify port is actually free
                    if not self.is_port_in_use(self.port):
                        logger.info(f"[OK] Port {self.port} is now free!")
                        break
                    else:
                        logger.warning(f"[WARN] Port {self.port} still in use after killing")
                else:
                    logger.warning(f"[WARN] No process killed on port {self.port}")
            else:
                logger.info(f"[OK] Port {self.port} is available")
                break

        # Step 2: If port still in use, find alternative port
        if self.is_port_in_use(self.port):
            logger.warning(f"[WARN] Port {self.port} still busy after {max_attempts} attempts, finding alternative...")
            new_port = self.find_available_port(self.port + 1, max_attempts=20)

            if new_port:
                logger.info(f"[OK] Using alternative port: {new_port}")
                self.port = new_port
            else:
                logger.error(f"[ERROR] No available port found in range {self.port}-{self.port + 20}")
                raise OSError(f"No available port in range {self.port}-{self.port + 20}")

        logger.info(f"[WS] Listening: ws://{self.host}:{self.port}")
        
        app = web.Application()
        app.router.add_post('/command', self.handle_http_command)
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, self.host, self.http_port)
        await site.start()
        logger.info(f"[HTTP API] Listening: http://{self.host}:{self.http_port}/command")

        async with websockets.serve(
            self.handler, 
            self.host, 
            self.port,
            ping_interval=30,
            ping_timeout=10,
            close_timeout=5,
        ):
            await asyncio.Future()

def main():
    server = WebSocketServer(host='127.0.0.1')
    try:
        asyncio.run(server.start())
    except KeyboardInterrupt:
        logger.info("\nShutdown")
    except Exception as e:
        logger.error(f"[ERROR] {type(e).__name__}: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
