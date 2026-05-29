#!/usr/bin/env python3
"""
Cron: Check for scheduled audit_projects and run coordinator.
Schedule: Every 15 minutes via crontab.
"""
import os, sys, subprocess, time
import psycopg2
from psycopg2.extras import RealDictCursor

def get_database_url():
    return os.environ.get("DATABASE_URL", "postgresql://sme_admin:sme_secure_password_123@localhost:5432/sme_audit")
PYTHONPATH = "/Users/root1"
PROJECT_DIR = "/Users/root1/sme-audit-system"

def get_pending_projects():
    conn = psycopg2.connect(get_database_url())
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute("""
        SELECT DISTINCT ap.id,
               COALESCE(c_direct.name, c_indirect.name) as company_name
        FROM audit_projects ap
        LEFT JOIN companies c_direct ON c_direct.id = ap.company_id
        LEFT JOIN leads l ON l.id = ap.lead_id
        LEFT JOIN contacts con ON con.id = l.contact_id
        LEFT JOIN companies c_indirect ON c_indirect.id = con.company_id
        WHERE ap.status = 'scheduled'
        AND (c_direct.id IS NOT NULL OR c_indirect.id IS NOT NULL)
        LIMIT 5
    """)
    result = cur.fetchall()
    conn.close()
    return result

def main():
    for proj in get_pending_projects():
        pid = proj["id"]
        log = f"/tmp/audit_{pid[:8]}.log"
        print(f"[cron-audit] Starting: {pid} ({proj['company_name']})")
        subprocess.Popen([
            sys.executable, "agent/coordinator.py",
            "--project-id", pid,
            "--intake-summary", f"Automated audit for {proj['company_name']}"
        ], cwd=PROJECT_DIR,
           env={**os.environ, "PYTHONPATH": PYTHONPATH},
           stdout=open(log, "w"),
           stderr=subprocess.STDOUT)
        time.sleep(5)

if __name__ == "__main__":
    main()