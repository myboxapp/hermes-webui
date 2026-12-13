"""Applications manager for server-deployed apps in Hermes Web UI."""
import json
import os
import re
import socket
import subprocess
import time
from pathlib import Path

APPS_CONFIG_PATH = Path(__file__).parent.parent / "apps_config.json"

DEFAULT_APPS = [
    {
        "id": "it-asset-tracker",
        "name": "IT Asset Tracker",
        "description": "IT hardware & asset management inventory system",
        "port": 5050,
        "dir": "/home/hermes/it-asset-tracker",
        "start_cmd": "cd /home/hermes/it-asset-tracker && nohup node server.js > server.log 2>&1 & sleep 1; nohup /home/hermes/.local/bin/cloudflared tunnel --url http://127.0.0.1:5050 > tunnel.log 2>&1 &",
        "stop_cmd": "fuser -k 5050/tcp 2>/dev/null || true; pkill -f 'cloudflared.*5050' 2>/dev/null || true",
        "category": "Productivity"
    },
    {
        "id": "trip-kitty-app",
        "name": "TripKitty",
        "description": "Collaborative trip fund & shared expense pool manager (INR ₹)",
        "port": 8000,
        "dir": "/home/hermes/trip-kitty-app",
        "start_cmd": "cd /home/hermes/trip-kitty-app && nohup python3 -m uvicorn app:app --host 127.0.0.1 --port 8000 > server.log 2>&1 & sleep 1; nohup /home/hermes/.local/bin/cloudflared tunnel --url http://127.0.0.1:8000 > tunnel.log 2>&1 &",
        "stop_cmd": "fuser -k 8000/tcp 2>/dev/null || true; pkill -f 'cloudflared.*8000' 2>/dev/null || true",
        "category": "Finance"
    },
    {
        "id": "rubik-circles-app",
        "name": "Rubik's Circles 3D",
        "description": "3D Rubik's cube synchronized with 9 interlocking gear tracks (Three.js)",
        "port": 8085,
        "dir": "/home/hermes/rubik-circles-app",
        "start_cmd": "cd /home/hermes/rubik-circles-app && nohup python3 -m http.server 8085 > server.log 2>&1 & sleep 1; nohup /home/hermes/.local/bin/cloudflared tunnel --url http://127.0.0.1:8085 > tunnel.log 2>&1 &",
        "stop_cmd": "fuser -k 8085/tcp 2>/dev/null || true; pkill -f 'cloudflared.*8085' 2>/dev/null || true",
        "category": "Gaming"
    },
    {
        "id": "sales-app",
        "name": "SalesApp Backend",
        "description": "Sales system backend service (NestJS)",
        "port": 3000,
        "dir": "/home/github-runner/actions-runner/_work/SalesApp/SalesApp/backend",
        "start_cmd": "cd /home/github-runner/actions-runner/_work/SalesApp/SalesApp/backend && nohup node dist/src/main.js > /tmp/salesapp.log 2>&1 &",
        "stop_cmd": "fuser -k 3000/tcp 2>/dev/null || true",
        "category": "Backend Service"
    }
]

def load_apps_registry():
    if not APPS_CONFIG_PATH.exists():
        save_apps_registry(DEFAULT_APPS)
        return DEFAULT_APPS
    try:
        return json.loads(APPS_CONFIG_PATH.read_text(encoding="utf-8"))
    except Exception:
        return DEFAULT_APPS

def save_apps_registry(apps):
    try:
        APPS_CONFIG_PATH.write_text(json.dumps(apps, indent=2), encoding="utf-8")
    except Exception:
        pass

def is_port_open(port: int) -> bool:
    if not port or port <= 0:
        return False
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.4)
        return s.connect_ex(("127.0.0.1", port)) == 0

def find_tunnel_url(app_entry: dict) -> str | None:
    # Check if app directory has a tunnel.log containing trycloudflare URL
    app_dir = app_entry.get("dir")
    if app_dir:
        log_path = Path(app_dir) / "tunnel.log"
        if log_path.exists():
            try:
                text = log_path.read_text(encoding="utf-8", errors="ignore")
                matches = re.findall(r'https://[a-zA-Z0-9-]+\.trycloudflare\.com', text)
                if matches:
                    return matches[-1]
            except Exception:
                pass
    # Alternatively, check cloudflared.log
    if app_dir:
        log_path = Path(app_dir) / "cloudflared.log"
        if log_path.exists():
            try:
                text = log_path.read_text(encoding="utf-8", errors="ignore")
                matches = re.findall(r'https://[a-zA-Z0-9-]+\.trycloudflare\.com', text)
                if matches:
                    return matches[-1]
            except Exception:
                pass
    return None

def get_app_status(app_entry: dict) -> dict:
    port = app_entry.get("port")
    running = is_port_open(int(port)) if port else False
    tunnel = app_entry.get("url") or (find_tunnel_url(app_entry) if running else None)

    return {
        "id": app_entry.get("id"),
        "name": app_entry.get("name"),
        "description": app_entry.get("description", ""),
        "category": app_entry.get("category", "General"),
        "port": port,
        "dir": app_entry.get("dir", ""),
        "status": "running" if running else "stopped",
        "local_url": f"http://localhost:{port}" if port else None,
        "public_url": tunnel,
        "is_system": app_entry.get("is_system", False)
    }

def get_all_apps_status() -> dict:
    apps = load_apps_registry()
    results = [get_app_status(app) for app in apps]
    return {
        "apps": results,
        "total": len(results),
        "running_count": sum(1 for a in results if a["status"] == "running"),
        "stopped_count": sum(1 for a in results if a["status"] == "stopped")
    }

def start_application(app_id: str) -> dict:
    apps = load_apps_registry()
    app = next((a for a in apps if a.get("id") == app_id), None)
    if not app:
        return {"success": False, "error": f"App '{app_id}' not found"}

    port = app.get("port")
    if port and is_port_open(int(port)):
        return {"success": True, "message": f"{app['name']} is already running", "app": get_app_status(app)}

    start_cmd = app.get("start_cmd")
    if not start_cmd:
        return {"success": False, "error": f"No start command configured for {app['name']}"}

    try:
        subprocess.Popen(str(start_cmd), shell=True, executable="/bin/bash", start_new_session=True)
        time.sleep(2.5)
        return {"success": True, "message": f"Started {app['name']}", "app": get_app_status(app)}
    except Exception as e:
        return {"success": False, "error": str(e)}

def stop_application(app_id: str) -> dict:
    apps = load_apps_registry()
    app = next((a for a in apps if a.get("id") == app_id), None)
    if not app:
        return {"success": False, "error": f"App '{app_id}' not found"}

    stop_cmd = app.get("stop_cmd")
    if not stop_cmd and app.get("port"):
        stop_cmd = f"fuser -k {app['port']}/tcp 2>/dev/null || true"
    if not stop_cmd:
        return {"success": False, "error": f"No stop command configured for {app['name']}"}

    try:
        subprocess.run(str(stop_cmd), shell=True, executable="/bin/bash", check=False)
        time.sleep(1.0)
        return {"success": True, "message": f"Stopped {app['name']}", "app": get_app_status(app)}
    except Exception as e:
        return {"success": False, "error": str(e)}
