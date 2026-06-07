import subprocess
import sys
import time
import urllib.request
import json
import re
import os
import shutil
import threading

SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
os.chdir(SCRIPTS_DIR)

def log(msg):
    print(f"[launch] {msg}")
    sys.stdout.flush()

def wait_for_port(port, timeout=20):
    for i in range(timeout):
        try:
            r = urllib.request.urlopen(f'http://127.0.0.1:{port}/health', timeout=2)
            if r.status == 200:
                return True
        except Exception:
            pass
        time.sleep(1)
    return False

def get_localtunnel_url(port=8000):
    for i in range(15):
        try:
            r = urllib.request.urlopen('http://127.0.0.1:4040/api/tunnels', timeout=3)
            data = json.loads(r.read())
            if data.get('tunnels'):
                return data['tunnels'][0]['public_url']
        except Exception:
            pass
        time.sleep(1)
    return None

# 1. Start API
log("Starting API server...")
api = subprocess.Popen(
    [sys.executable, '-m', 'uvicorn', 'miniapp_api.main:app', '--host', '0.0.0.0', '--port', '8000', '--log-level', 'warning'],
    creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
    stdout=subprocess.DEVNULL,
    stderr=subprocess.PIPE,
)

if not wait_for_port(8000):
    log("ERROR: API did not start!")
    api.kill()
    sys.exit(1)
log("API is running on port 8000")

# 2. Start localtunnel
lt_cmd = shutil.which('lt') or shutil.which('lt.cmd')
if not lt_cmd:
    log("ERROR: localtunnel (lt) not found. Install: npm install -g localtunnel")
    api.kill()
    sys.exit(1)
log(f"Found localtunnel: {lt_cmd}")
log("Starting localtunnel...")
lt = subprocess.Popen(
    [lt_cmd, '--port', '8000'],
    creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
    stdout=subprocess.PIPE,
    stderr=subprocess.STDOUT,
)

# Read URL from localtunnel output
tunnel_url = None
assert lt.stdout is not None
start = time.time()
while time.time() - start < 15:
    line = lt.stdout.readline().decode('utf-8', errors='replace').strip()
    if line:
        log(f"lt: {line}")
    m = re.search(r'https?://[^\s]+\.loca\.lt', line)
    if m:
        tunnel_url = m.group(0)
        break

if not tunnel_url:
    log("ERROR: Could not get localtunnel URL")
    lt.kill()
    api.kill()
    sys.exit(1)

log(f"Tunnel URL: {tunnel_url}")

# 3. Update .env
env_path = os.path.join(SCRIPTS_DIR, '.env')
with open(env_path, 'r') as f:
    env = f.read()

old_url = None
for line in env.splitlines():
    if line.startswith('WEBAPP_URL='):
        old_url = line.split('=', 1)[1]
        break

if old_url:
    env = env.replace(f'WEBAPP_URL={old_url}', f'WEBAPP_URL={tunnel_url}')
    with open(env_path, 'w') as f:
        f.write(env)
    log(f".env updated: WEBAPP_URL={tunnel_url}")
else:
    log(f"WARNING: WEBAPP_URL not found in .env, adding it")
    env += f'\nWEBAPP_URL={tunnel_url}\n'
    with open(env_path, 'w') as f:
        f.write(env)

# 4. Start bot (will take ~40s for first import)
log("Starting bot (first import may take ~40s)...")
bot = subprocess.Popen(
    [sys.executable, 'bot.py'],
    creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
    stdout=subprocess.DEVNULL,
    stderr=subprocess.DEVNULL,
)

log("All processes started!")
print(f"\n  Frontend + API: http://localhost:8000")
print(f"  Public URL:     {tunnel_url}")
print(f"  Bot:            @KUIbot_bot")
print(f"\nRunning. Press Ctrl+C to stop all.\n")

def read_stderr(pipe):
    with pipe:
        for line in iter(pipe.readline, b''):
            text = line.decode('utf-8', errors='replace').rstrip()
            if '[auth]' in text:
                print(f"  [API-stderr] {text}")

if api.stderr:
    threading.Thread(target=read_stderr, args=(api.stderr,), daemon=True).start()

try:
    while True:
        time.sleep(1)
except KeyboardInterrupt:
    log("Shutting down...")
    bot.kill()
    lt.kill()
    api.kill()
    log("Done.")
