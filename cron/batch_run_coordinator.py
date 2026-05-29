#!/usr/bin/env python3
"""Batch run coordinator on all scheduled projects with valid company paths."""
import os, sys, subprocess
DATABASE_URL = os.environ["DATABASE_URL"]
PYTHONPATH = "/Users/root1"
PROJECT_DIR = "/Users/root1/sme-audit-system"

import psycopg2
from psycopg2.extras import RealDictCursor

def get_projects():
    conn = psycopg2.connect(DATABASE_URL)
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute("""
        SELECT DISTINCT ap.id, ap.status,
               COALESCE(c_direct.name, c_indirect.name) as company_name
        FROM audit_projects ap
        LEFT JOIN companies c_direct ON c_direct.id = ap.company_id
        LEFT JOIN leads l ON l.id = ap.lead_id
        LEFT JOIN contacts con ON con.id = l.contact_id
        LEFT JOIN companies c_indirect ON c_indirect.id = con.company_id
        WHERE ap.status = 'scheduled'
        AND (c_direct.id IS NOT NULL OR c_indirect.id IS NOT NULL)
        LIMIT 10
    """)
    result = cur.fetchall()
    conn.close()
    return result

def run_coordinator(project_id, company_name):
    log_file = f"/tmp/audit_{project_id[:8]}.log"
    print(f"Running coordinator on {project_id} ({company_name})")
    subprocess.run([
        sys.executable, "agent/coordinator.py",
        "--project-id", project_id,
        "--intake-summary", f"Operational audit for {company_name}"
    ], cwd=PROJECT_DIR,
       env={**os.environ, "PYTHONPATH": PYTHONPATH},
       stdout=open(log_file, "w"),
       stderr=subprocess.STDOUT,
       timeout=300)
    print(f"  -> log: {log_file}")


def main():
    for proj in get_projects():
        run_coordinator(proj["id"], proj["company_name"])
        import time; time.sleep(3)

if __name__ == "__main__":
    main()
