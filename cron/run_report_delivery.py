#!/usr/bin/env python3
"""
Cron: Check for completed audits (status=report_drafting) without a delivered report.
Generate DOCX and email to client.
Requires: RESEND_API_KEY in environment.
"""
import os, sys, base64, uuid, subprocess
import psycopg2
from psycopg2.extras import RealDictCursor
from datetime import datetime

def get_database_url():
    return os.environ.get("DATABASE_URL", "postgresql://sme_admin:sme_secure_password_123@localhost:5432/sme_audit")
RESEND_API_KEY = os.environ.get("RESEND_API_KEY", "")
PYTHONPATH = "/Users/root1"
PROJECT_DIR = "/Users/root1/sme-audit-system"

def find_completed_audits():
    conn = psycopg2.connect(get_database_url())
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute("""
        SELECT ap.id as project_id, con.full_name, con.work_email,
               COALESCE(c_direct.name, c_indirect.name) as company_name
        FROM audit_projects ap
        LEFT JOIN companies c_direct ON c_direct.id = ap.company_id
        LEFT JOIN leads l ON l.id = ap.lead_id
        LEFT JOIN contacts con ON con.id = l.contact_id
        LEFT JOIN companies c_indirect ON c_indirect.id = con.company_id
        WHERE ap.status = 'report_drafting'
        AND NOT EXISTS (SELECT 1 FROM reports r WHERE r.project_id = ap.id)
        LIMIT 5
    """)
    result = cur.fetchall()
    conn.close()
    return result

def deliver_report(project_id, to_email, company_name, full_name):
    out_path = f"/tmp/report_{project_id}.docx"
    r = subprocess.run([
        sys.executable, "reports/generate_report.py",
        "--project-id", project_id, "--output", out_path
    ], capture_output=True, text=True, cwd=PROJECT_DIR,
       env={**os.environ, "PYTHONPATH": PYTHONPATH})
    if r.returncode != 0:
        print(f"[report-delivery] FAILED to generate {project_id}: {r.stderr[:200]}")
        return False

    if not RESEND_API_KEY:
        print(f"[report-delivery] No RESEND_API_KEY — report saved to {out_path}")
        return True

    try:
        import resend
        resend.api_key = RESEND_API_KEY
        with open(out_path, "rb") as f:
            file_data = base64.b64encode(f.read()).decode()
        resend.Emails.send({
            "from": "SME AI Audit <onboarding@resend.dev>",
            "to": [to_email],
            "subject": f"Your SME Audit Report — {company_name}",
            "html": f"""<p>Dear {full_name},</p>
<p>Please find attached your SME AI Opportunity Audit Report for <strong>{company_name}</strong>.</p>
<p>This report contains your workflow mapping, bottleneck analysis, cash leakage score, and ranked automation opportunities with ROI estimates.</p>
<p>Reply to schedule a debrief call.</p>""",
            "attachments": [{"filename": f"{company_name}_audit_report.docx", "content": file_data}]
        })
        print(f"[report-delivery] Emailed {to_email}")
        return True
    except Exception as e:
        print(f"[report-delivery] Email failed: {e}")
        return False

def main():
    for audit in find_completed_audits():
        print(f"[report-delivery] Delivering {audit['project_id']} -> {audit['work_email']}")
        if deliver_report(audit["project_id"], audit["work_email"],
                         audit["company_name"], audit["full_name"]):
            conn = psycopg2.connect(get_database_url())
            cur = conn.cursor()
            cur.execute(
                "INSERT INTO reports (id, project_id, delivered_at) VALUES (%s, %s, %s)",
                (str(uuid.uuid4()), audit["project_id"], datetime.now())
            )
            conn.commit()
            conn.close()

if __name__ == "__main__":
    main()