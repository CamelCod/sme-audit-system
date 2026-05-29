#!/usr/bin/env python3
"""
Health watchdog: checks all services, alerts on failure.
Schedule: Every 5 minutes via crontab.
"""
import subprocess, os, json

SERVICES = [
    ("postgres",  "docker exec sme-postgres pg_isready -U sme_admin -d sme_audit"),
    ("landing",   "curl -sf http://localhost:3100 > /dev/null"),
    ("n8n",       "curl -sf http://localhost:5678/health > /dev/null"),
    ("directus",  "curl -sf http://localhost:3020/health > /dev/null"),
    ("opnform",   "curl -sf http://localhost:3010 > /dev/null"),
    ("relay",     "curl -sf http://localhost:3002/health > /dev/null"),
]
ALERT_WEBHOOK = os.environ.get("ALERT_WEBHOOK", "")

def check_service(name, cmd):
    return subprocess.run(cmd, shell=True, capture_output=True).returncode == 0

def send_alert(msg):
    if not ALERT_WEBHOOK:
        print(f"[WATCHDOG] {msg}")
        return
    subprocess.run(["curl", "-s", "-X", "POST", ALERT_WEBHOOK,
                    "-H", "Content-Type: application/json",
                    "-d", json.dumps({"text": f"[SME Audit Watchdog] {msg}"})])

def main():
    failed = [n for n, c in SERVICES if not check_service(n, c)]
    send_alert(f"Services DOWN: {', '.join(failed)}") if failed else print("[WATCHDOG] All services healthy")

if __name__ == "__main__":
    main()
