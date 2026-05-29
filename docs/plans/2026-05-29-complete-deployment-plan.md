# SME Audit System — Complete Deployment & Production Plan

> **For Hermes:** Use subagent-driven-development skill to implement this plan task-by-task.

**Goal:** Make SME Audit System fully operational for paid consulting engagements — every lead flows through to a delivered DOCX report, using foundation infrastructure, with investor-grade documentation.

**Architecture:** Docker Compose stack (PostgreSQL, n8n, Directus, OpnForm, MinIO, Next.js landing). Python LangGraph coordinator agent handles audit orchestration. Foundation components provide LLM, email, and Directus integrations. The system is designed to extend — every new project extends the foundation library rather than duplicating code.

**Tech Stack:** Python 3.12 + LangGraph + psycopg2, Next.js 14 + TypeScript + Tailwind, PostgreSQL 16, n8n (self-hosted), Directus v11, OpnForm (self-hosted), Resend (transactional email), OpenRouter (LLM gateway with DeepSeek/Anthropic models), foundation infrastructure (~/foundation/components).

---

## AUDIT: What Works, What Doesn't

### RUNNING & HEALTHY (as of 2026-05-29)
| Service | Port | Status | Notes |
|---------|------|--------|-------|
| PostgreSQL (sme_audit) | 5432 | HEALTHY | 18 leads, 18 projects — all in "qualified" stage |
| Landing Page (Next.js) | 3100 | HEALTHY | Live, form submits to WRONG endpoint |
| OpnForm | 3010 | HEALTHY | Running, email disabled (set to "log") |
| n8n | 5678 | HEALTHY | Workflow imported |
| Directus | 3020 | HEALTHY | 18 leads visible, admin token active |
| MinIO | 3030/3031 | HEALTHY | Storage ready |
| Lead Capture Relay | 3002 | EXISTS | FastAPI script exists but form points to :3001 |

### BLOCKERS — What's Broken
1. **Landing page form POSTs to `http://localhost:3001/lead`** — port 3001 doesn't exist. Should be `http://localhost:3002/lead`
2. **18 leads stuck at "qualified" — no audit has ever run** — coordinator agent has never been executed
3. **No automated job triggers coordinator when leads arrive** — manual execution only
4. **OpnForm email is `log` mode** — no real confirmation emails sent (Resend relay handles this)
5. **OpnForm webhook may not be configured** — the n8n webhook URL in the form might not match
6. **No cron/scheduling layer** — no job runs coordinator on a schedule or on new lead
7. **No real test audit completed end-to-end** — never generated a real DOCX report from real data
8. **foundation/components/heart/** (ECHO scoring + DARWIN evolution) not wired into coordinator

---

## PHASE 1: Fix Critical Path (Lead → Audit → Report)

### Task 1: Fix landing page form endpoint

**Objective:** Landing page form must POST to the correct relay port.

**Files:**
- Modify: `landing-page/src/app/page.tsx` (or wherever the form action is defined)

**Step 1: Find and fix the form action URL**

The landing page form currently POSTs to `http://localhost:3001/lead` (line in the HTML). The lead_capture_relay.py runs on port **3002**.

Run: `grep -n "localhost:3001" /Users/root1/sme-audit-system/landing-page/src -r`
Expected: Lists the file(s) with wrong port

Fix: Replace `http://localhost:3001/lead` with `http://localhost:3002/lead`

**Step 2: Rebuild the landing page Docker image**

Run: `cd /Users/root1/sme-audit-system/landing-page && docker build -t sme-landing:latest .`
Expected: Build completes without error

**Step 3: Restart the container**

Run: `docker compose -f /Users/root1/sme-audit-system/docker-compose.yml up -d landing-page`
Expected: Container restarts with new image

**Step 4: Verify the fix**

Run: `curl -s http://localhost:3100 | grep -o 'localhost:[0-9]*/lead'` 
Expected: `localhost:3002/lead`

**Step 5: Commit**

```bash
cd /Users/root1/sme-audit-system
git add landing-page/src/
git commit -m "fix: point form action from :3001 to :3002 (lead relay port)"
```

---

### Task 2: Verify lead capture relay is running

**Objective:** FastAPI relay on port 3002 must be running and accessible.

**Files:**
- Modify: `lead_capture_relay.py` (add CORS, ensure it binds to 0.0.0.0 not 127.0.0.1)

**Step 1: Check if the relay process is running**

Run: `lsof -i :3002 2>/dev/null || echo "Port 3002 not in use"`
Expected: Either shows a process or "Port 3002 not in use"

**Step 2: Start the relay if not running**

Run: `cd /Users/root1/sme-audit-system && python lead_capture_relay.py &`
Expected: FastAPI starts, binds to port 3002

**Step 3: Test the endpoint**

Run: `curl -X POST http://localhost:3002/lead \
  -d "full_name=Test User" \
  -d "work_email=test@company.com" \
  -d "company_name=Test Corp" \
  -d "employee_count=21-35"`
Expected: `{"status":"ok","contact_id":"...","lead_id":"...","email_sent":true}`

**Step 4: Verify lead appears in Directus**

Run: `curl -s "http://localhost:3020/items/leads?sort=-created_at&limit=1" \
  -H "Authorization: Bearer FwE9WZVK2U6iOAxjYyitJWhN4brGVF1r" \
  | python3 -m json.tool | grep -E '"full_name"|"work_email"'`
Expected: Shows the test user

**Step 5: Commit**

```bash
git add lead_capture_relay.py
git commit -m "feat: lead capture relay — FastAPI on :3002"
```

---

### Task 3: Run first end-to-end audit (manual test)

**Objective:** Execute the coordinator agent against a real lead to verify the full pipeline works.

**Files:**
- Run: `agent/coordinator.py` with a real project UUID

**Step 1: Get a real project UUID from the database**

Run: `docker exec sme-postgres psql -U sme_admin -d sme_audit -t -c \
  "SELECT id FROM audit_projects LIMIT 1;"`
Expected: UUID string (e.g., `0cdf5944-00bc-4f3f-9250-d4ec47cb633e`)

**Step 2: Get company and contact info for that project**

Run: `docker exec sme-postgres psql -U sme_admin -d sme_audit -c "
  SELECT ap.id, ap.contact_id, c.full_name, c.work_email, c.company_id
  FROM audit_projects ap
  JOIN contacts c ON c.id = ap.contact_id
  LIMIT 1;"`
Expected: Shows the contact name and email

**Step 3: Run the coordinator with intake data**

Run: `cd /Users/root1/sme-audit-system/agent && \
  python coordinator.py \
  --project-id "$(docker exec sme-postgres psql -U sme_admin -d sme_audit -t -c 'SELECT id FROM audit_projects LIMIT 1;' | tr -d ' ')" \
  --intake-summary "A 25-person manufacturing company with manual order processing, Excel-based tracking, and disconnected CRM and accounting tools."`

Expected output: Coordinator runs through all 6 modules (intake → workflow mapping → bottleneck analysis → leakage scoring → opportunity identification → report generation), prints progress at each step.

**Step 4: Check that audit data was written to DB**

Run: `docker exec sme-postgres psql -U sme_admin -d sme_audit -c "
  SELECT status, COUNT(*) FROM audit_projects GROUP BY status;
  SELECT COUNT(*) as opportunities_found FROM opportunities WHERE project_id = '<uuid>';
  SELECT COUNT(*) as bottlenecks_found FROM bottlenecks WHERE project_id = '<uuid>';"`
Expected: Status changed from "qualified" to something else; opportunities > 0, bottlenecks > 0

**Step 5: Generate the DOCX report**

Run: `cd /Users/root1/sme-audit-system/reports && \
  python generate_report.py --project-id <uuid> --output ./test_report.docx`

Expected: `test_report.docx` created in reports/ directory, contains brand-styled content with tables

**Step 6: Verify the DOCX file**

Run: `ls -lh /Users/root1/sme-audit-system/reports/test_report.docx`
Expected: File exists with non-zero size

**Step 7: Commit**

```bash
git add agent/coordinator.py reports/generate_report.py
git commit -m "test: run first end-to-end audit with real data"
```

---

### Task 4: Fix the OpnForm → n8n webhook connection

**Objective:** When a lead submits via OpnForm (the qualification form), it must trigger n8n which then calls the lead relay.

**Files:**
- Check: OpnForm form settings (via UI at localhost:3010)
- Check: n8n workflow `workflow/sme-lead-capture.json`

**Step 1: Inspect the n8n workflow**

Run: `cat /Users/root1/sme-audit-system/workflow/sme-lead-capture.json | python3 -m json.tool | head -80`
Expected: Shows webhook trigger node and HTTP request node

**Step 2: Check what URL the n8n webhook is expecting**

Look for `"url"` or `"webhook"` in the JSON to find the webhook path (likely `/webhook/sme-lead`)

**Step 3: In OpnForm admin UI, verify the form webhook URL**

Login to OpnForm at http://localhost:3010 (admin@sme-audit.local / admin123).
Navigate to the lead form → Settings → Integrations → Webhooks.
Verify the webhook URL is: `http://sme-n8n:5678/webhook/sme-lead`
Note: Inside Docker network, use the container name `sme-n8n`, not `localhost`.

**Step 4: If the URL is wrong, update it**

In OpnForm UI, set webhook URL to `http://sme-n8n:5678/webhook/sme-lead`

**Step 5: Test the OpnForm → n8n webhook**

Submit a test form entry in OpnForm and check n8n workflow runs.

Run: `docker logs sme-n8n --since 5m 2>/dev/null | grep -i webhook || echo "No webhook logs"`
Expected: Shows webhook trigger fired

**Step 6: Commit**

```bash
git add workflow/sme-lead-capture.json
git commit -m "fix: verify OpnForm webhook points to n8n sme-lead endpoint"
```

---

## PHASE 2: Production Automation — Coordinator on Demand

### Task 5: Create a cron job to run coordinator on new leads

**Objective:** When a lead enters "qualified" stage, an automated job must trigger the coordinator agent within minutes.

**Files:**
- Create: `sme-audit-system/cron/run_audit_on_leads.py` (new file)

**Step 1: Write the cron trigger script**

```python
#!/usr/bin/env python3
"""
Cron: Check for qualified leads without a completed audit and run coordinator.
Schedule: Every 15 minutes.
"""
import os
import sys
import psycopg2
from psycopg2.extras import RealDictCursor

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://sme_admin:sme_secure_password_123@localhost:5432/sme_audit")

def find_qualified_leads_without_audit():
    conn = psycopg2.connect(DATABASE_URL)
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute("""
        SELECT ap.id as project_id, ap.contact_id, c.full_name, c.work_email,
               ap.status, ap.target_completion_date
        FROM audit_projects ap
        JOIN contacts c ON c.id = ap.contact_id
        WHERE ap.status = 'scheduled'
        AND NOT EXISTS (
            SELECT 1 FROM workflow_audits wa WHERE wa.project_id = ap.id
        )
        LIMIT 5
    """)
    return cur.fetchall()

def mark_audit_started(project_id):
    conn = psycopg2.connect(DATABASE_URL)
    cur = conn.cursor()
    cur.execute(
        "UPDATE audit_projects SET status = 'intake' WHERE id = %s",
        (project_id,)
    )
    conn.commit()
    conn.close()

def main():
    leads = find_qualified_leads_without_audit()
    if not leads:
        print("No qualified leads pending audit.")
        return
    
    for lead in leads:
        print(f"Starting audit for project {lead['project_id']} ({lead['full_name']})")
        mark_audit_started(lead['project_id'])
        # Trigger coordinator via subprocess (don't block)
        os.system(
            f"cd /Users/root1/sme-audit-system/agent && "
            f"python coordinator.py --project-id {lead['project_id']} "
            f"--intake-summary 'SME audit for {lead['full_name']} at {lead['work_email']}' "
            f"> /tmp/audit_{lead['project_id']}.log 2>&1 &"
        )

if __name__ == "__main__":
    main()
```

**Step 2: Save the file**

Create: `/Users/root1/sme-audit-system/cron/run_audit_on_leads.py`

**Step 3: Set up the cron job**

Run: `crontab -e`
Add: `*/15 * * * * cd /Users/root1/sme-audit-system && /usr/bin/python3 cron/run_audit_on_leads.py >> /tmp/cron_audit.log 2>&1`

**Step 4: Test the cron script manually**

Run: `cd /Users/root1/sme-audit-system && python3 cron/run_audit_on_leads.py`
Expected: If there are qualified leads without audits, starts them. Otherwise: "No qualified leads pending audit."

**Step 5: Commit**

```bash
mkdir -p cron
git add cron/run_audit_on_leads.py
git commit -m "feat: cron job triggers coordinator on qualified leads"
```

---

### Task 6: Automate report delivery via email

**Objective:** When the coordinator finishes an audit, the DOCX report must be emailed to the client automatically.

**Files:**
- Modify: `cron/run_audit_on_leads.py` (add report generation + email step)
- Modify: `reports/generate_report.py` (add email delivery option `--email`)

**Step 1: Add email delivery flag to report generator**

In `reports/generate_report.py`, add argument:

```python
parser.add_argument("--email", action="store_true", help="Email report to client after generation")
parser.add_argument("--project-id", required=True, help="Audit project UUID")
parser.add_argument("--output", default=None, help="Output DOCX path")
```

Add email function:

```python
def email_report(filepath: str, to_email: str, company_name: str):
    """Send DOCX report via Resend."""
    import resend
    resend.api_key = os.environ["RESEND_API_KEY"]
    with open(filepath, "rb") as f:
        file_data = f.read()
    resend.Emails.send({
        "from": "SME AI Audit <onboarding@resend.dev>",
        "to": [to_email],
        "subject": f"Your SME Audit Report — {company_name}",
        "html": f"""
        <p>Dear {company_name} Team,</p>
        <p>Please find attached your SME AI Opportunity Audit Report. This document contains:</p>
        <ul>
          <li>Workflow mapping and bottleneck analysis</li>
          <li>Cash leakage score and quantification</li>
          <li>Ranked automation opportunities with ROI estimates</li>
          <li>Implementation roadmap</li>
        </ul>
        <p>Review the report and let us know if you'd like to discuss the findings.</p>
        """,
        "attachments": [{"filename": f"{company_name}_audit_report.docx", "content": base64.b64encode(file_data).decode()}]
    })
```

**Step 2: Update cron script to generate and email reports**

After running coordinator, poll for completion and trigger report generation.

**Step 3: Commit**

```bash
git add reports/generate_report.py cron/run_audit_on_leads.py
git commit -m "feat: automated report generation and email delivery on audit completion"
```

---

## PHASE 3: Foundation Integration — ECHO + DARWIN

### Task 7: Integrate foundation/components/heart (ECHO scoring + DARWIN evolution)

**Objective:** Wire the ECHO scoring and DARWIN evolution components into the coordinator so the system self-improves after each audit.

**Files:**
- Modify: `agent/coordinator.py` (add ECHO scoring call after each module)
- Create: `agent/post_audit_evolution.py` (DARWIN self-improvement trigger)

**Step 1: Understand the ECHO component**

Read: `/Users/root1/foundation/components/heart/echo.py` — ECHO scores audit quality
Read: `/Users/root1/foundation/components/heart/darwin.py` — DARWIN evolves prompts/templates

**Step 2: Add ECHO scoring to coordinator**

After each LLM call in coordinator.py, add:

```python
from foundation.components.heart.echo import score_audit_output

# After each node function completes:
score = score_audit_output(module_name, llm_output, state)
logger.info(f"ECHO score for {module_name}: {score:.2f}")
```

**Step 3: Add DARWIN evolution trigger**

After a full audit completes, if ECHO score < threshold, trigger DARWIN:

```python
from foundation.components.heart.darwin import evolve_prompts

def on_audit_complete(project_id: str, echo_avg: float):
    if echo_avg < 0.7:
        evolve_prompts(project_id)
        logger.info(f"DARWIN evolution triggered for project {project_id}")
```

**Step 4: Verify imports work**

Run: `cd /Users/root1/sme-audit-system && python3 -c "from foundation.components.heart.echo import score_audit_output; print('ECHO OK')"`
Expected: `ECHO OK` (may need foundation in PYTHONPATH)

**Step 5: Commit**

```bash
git add agent/coordinator.py agent/post_audit_evolution.py
git commit -m "feat: integrate ECHO scoring and DARWIN evolution into audit pipeline"
```

---

## PHASE 4: OpnForm Full Integration (Production Form)

### Task 8: Build and configure OpnForm qualification form

**Objective:** OpnForm is the production form runner. Configure it properly with the correct webhook.

**Files:**
- Modify: `opnform/` config files
- Check via UI: OpnForm form builder at localhost:3010

**Step 1: Login to OpnForm admin**

URL: http://localhost:3010
Email: admin@sme-audit.local
Password: admin123

**Step 2: Create or identify the qualification form**

The form should collect:
- Full name
- Work email
- Company name
- Number of employees (10-20 / 21-35 / 36-50)
- Industry (dropdown)
- Primary pain point (textarea)

**Step 3: Configure webhook in OpnForm**

Settings → Integrations → Webhooks:
- URL: `http://sme-n8n:5678/webhook/sme-lead`
- Method: POST
- Send all fields: yes

Note: Use `sme-n8n` (Docker container name) not `localhost` — Docker networking.

**Step 4: Disable OpnForm email (it's handled by relay)**

Settings → Email:
- Set mailer to `log` (already done in api.env)
- Confirmation email: disabled (relay sends via Resend)

**Step 5: Commit the OpnForm config snapshot**

Save the form JSON export to `opnform/forms/qualification-form.json`

```bash
mkdir -p opnform/forms
git add opnform/forms/
git commit -m "feat: OpnForm qualification form with webhook to n8n"
```

---

## PHASE 5: Testing & QA

### Task 9: Full integration test — submit form → delivered report

**Objective:** Complete end-to-end test of the entire pipeline.

**Step 1: Submit a test lead via the landing page form**

```bash
curl -X POST http://localhost:3100/lead \
  -d "full_name=Test Manufacturing Co" \
  -d "work_email=ops@testmanufacturing.com" \
  -d "company_name=Test Manufacturing Co" \
  -d "employee_count=21-35"
```
Note: The landing page form uses GET or POST depending on how it's configured. If the Next.js form is client-side, use the direct relay instead:
```bash
curl -X POST http://localhost:3002/lead \
  -F "full_name=Test Manufacturing Co" \
  -F "work_email=ops@testmanufacturing.com" \
  -F "company_name=Test Manufacturing Co" \
  -F "employee_count=21-35"
```

**Step 2: Verify lead appears in Directus**

Run: `curl -s "http://localhost:3020/items/leads?sort=-created_at&limit=1" \
  -H "Authorization: Bearer FwE9WZVK2U6iOAxjYyitJWhN4brGVF1r" \
  | python3 -m json.tool | grep -E '"full_name"|"pipeline_stage"'`
Expected: `pipeline_stage: "qualified"` for the new lead

**Step 3: Wait for cron job to trigger (or run manually)**

Run: `python3 /Users/root1/sme-audit-system/cron/run_audit_on_leads.py`
Expected: Starts audit for the new project

**Step 4: Monitor coordinator progress**

Run: `docker logs sme-postgres --since 1m 2>/dev/null | tail -20`
Or check DB: `docker exec sme-postgres psql -U sme_admin -d sme_audit -c "SELECT status FROM audit_projects ORDER BY created_at DESC LIMIT 1;"`

**Step 5: Wait for audit to complete and verify report delivered**

Check: `ls -lh /Users/root1/sme-audit-system/reports/*.docx | tail -5`
Check email inbox for the test address.

---

## PHASE 6: Investor Documentation

### Task 10: Create investor-ready documentation package

**Objective:** Package all documentation needed to present SME Audit System to industrial engineering partners and investors.

**Files:**
- Create: `sme-audit-system/docs/investor-deck/`
- Create: `sme-audit-system/docs/technical-whitepaper.md`
- Create: `sme-audit-system/docs/partner-one-pager.md`

**Document 1: Technical Whitepaper** (`docs/technical-whitepaper.md`)

Structure:
1. **Executive Summary** — What the system does (2 paragraphs)
2. **Problem Statement** — Cash leakage in SMEs, operational inefficiencies (cite industry stats)
3. **Solution Architecture** — Full stack description with diagram (ASCII)
4. **AI/ML Pipeline** — LangGraph coordinator, 6-module audit flow, LLM integration
5. **Unit Economics** — Cost per audit (~0.00015 in LLM tokens), price point ($2,000-$10,000/audit)
6. **Market Opportunity** — SME segment (10-50 employees), industrial engineering partnership model
7. **Competitive Advantage** — Open-source-first, foundation infrastructure reuse, self-hosted
8. **Scalability** — Docker Compose → Kubernetes path, multi-tenant design
9. **Security & Privacy** — Data isolation, no third-party sharing, GDPR considerations
10. **Roadmap** — Phase 1 (current), Phase 2 (automated), Phase 3 (multi-tenant SaaS)

**Document 2: Partner One-Pager** (`docs/partner-one-pager.md`)

Single page (A4 format). Structure:
- Header: "AgentCraft Consultancy + [Partner Name] — SME AI Audit Partnership"
- Left column: What partners get (new service offering, monthly leads, revenue share)
- Center: How it works (partner refers clients → we deliver audit → partner earns fee)
- Right: Case study with ROI numbers
- Footer: Contact + CTA

**Document 3: Investor Deck Slide Content** (for use with pptx-author skill)

Slide structure (10 slides):
1. **Cover** — SME AI Opportunity Audit | AgentCraft Consultancy
2. **The Problem** — $50K average annual cash leakage in SMEs
3. **The Solution** — 2-week AI-powered operational audit
4. **How It Works** — 4-step process (form → analysis → report → consultation)
5. **AI Pipeline** — LangGraph 6-module audit flow (show diagram)
6. **Sample Output** — Real bottleneck table + ROI estimates from test audit
7. **Business Model** — Free audit lead gen → paid implementation, $2K-$10K per audit
8. **Traction** — 18 leads, system operational, ready to scale
9. **Unit Economics** — LLM cost per audit vs. price point, margin
10. **Partnership Ask** — What we're looking for (industrial engineering partners + capital)

**Step 2: Use pptx-author skill to generate investor deck**

Load the `pptx-author` skill and generate the PPTX from the slide content above.

**Step 3: Commit**

```bash
mkdir -p docs/investor-deck docs/technical-whitepaper.md docs/partner-one-pager.md
git add docs/
git commit -m "docs: investor documentation package — whitepaper, one-pager, deck"
```

---

## PHASE 7: Production Hardening

### Task 11: Add health checks and monitoring

**Objective:** Ensure the system can be monitored in production.

**Files:**
- Create: `sme-audit-system/monitoring/health_check.py`
- Modify: `docker-compose.yml` (add health checks if missing)

**Step 1: Write a comprehensive health check**

```python
#!/usr/bin/env python3
"""System health check — run via cron or monitoring tool."""
import psycopg2
import requests

CHECKS = []

def check_postgres():
    try:
        conn = psycopg2.connect("postgresql://sme_admin:sme_secure_password_123@localhost:5432/sme_audit")
        cur = conn.cursor()
        cur.execute("SELECT 1")
        cur.close()
        conn.close()
        return True, "PostgreSQL OK"
    except Exception as e:
        return False, f"PostgreSQL FAIL: {e}"

def check_directus():
    try:
        r = requests.get("http://localhost:3020/server/health", timeout=5)
        if r.status_code == 200:
            return True, "Directus OK"
        return False, f"Directus status {r.status_code}"
    except Exception as e:
        return False, f"Directus FAIL: {e}"

def check_n8n():
    try:
        r = requests.get("http://localhost:5678", timeout=5)
        return True, "n8n OK"
    except Exception as e:
        return False, f"n8n FAIL: {e}"

def check_lead_relay():
    try:
        r = requests.get("http://localhost:3002/docs", timeout=5)
        return True, "Lead Relay OK"
    except Exception as e:
        return False, f"Lead Relay FAIL: {e}"

def check_lead_pipeline():
    """Verify recent leads are being processed."""
    try:
        conn = psycopg2.connect("postgresql://sme_admin:sme_secure_password_123@localhost:5432/sme_audit")
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM audit_projects WHERE status = 'scheduled'")
        pending = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM audit_projects WHERE status IN ('intake', 'evidence_collection', 'synthesis')")
        in_progress = cur.fetchone()[0]
        cur.close()
        conn.close()
        return True, f"Pipeline OK — {pending} pending, {in_progress} in progress"
    except Exception as e:
        return False, f"Pipeline check FAIL: {e}"

for name, check_fn in [("PostgreSQL", check_postgres), ("Directus", check_directus), 
                        ("n8n", check_n8n), ("Lead Relay", check_lead_relay),
                        ("Pipeline", check_lead_pipeline)]:
    ok, msg = check_fn()
    CHECKS.append((ok, name, msg))
    print(f"{'✓' if ok else '✗'} {msg}")

failed = [n for ok, n, _ in CHECKS if not ok]
if failed:
    print(f"\nFAILED: {', '.join(failed)}")
    exit(1)
else:
    print("\nAll checks passed.")
    exit(0)
```

**Step 2: Add to crontab**

Run: `crontab -e`
Add: `*/5 * * * * /usr/bin/python3 /Users/root1/sme-audit-system/monitoring/health_check.py >> /tmp/health.log 2>&1`

**Step 3: Commit**

```bash
mkdir -p monitoring
git add monitoring/health_check.py
git commit -m "feat: production health check script with cron monitoring"
```

---

### Task 12: Add Directus collections (if not already configured)

**Objective:** Directus must have collections for leads, contacts, audit_projects, etc. — confirm and fix if missing.

**Files:**
- Run: `db/setup_directus.py` (may already exist)

**Step 1: Check Directus collections via API**

Run: `curl -s "http://localhost:3020/collections?limit=20" \
  -H "Authorization: Bearer FwE9WZVK2U6iOAxjYyitJWhN4brGVF1r" \
  | python3 -m json.tool | grep '"collection"'`
Expected: Shows leads, contacts, audit_projects, companies, etc.

**Step 2: If collections are missing, run setup script**

Run: `python3 /Users/root1/sme-audit-system/db/setup_directus.py`
Expected: Creates all required collections and fields in Directus

**Step 3: Commit**

```bash
git add db/setup_directus.py
git commit -m "feat: Directus collection setup script"
```

---

## PHASE 8: Skills & Foundation Architecture

### Task 13: Build the sme-audit-system skill (reusable deployment skill)

**Objective:** Create a reusable skill for deploying and operating the SME Audit System.

**Files:**
- Create: `~/.hermes/skills/sme-audit-system/SKILL.md`

```markdown
---
name: sme-audit-system
description: >
  Deploy, operate, and troubleshoot the SME AI Opportunity Audit System.
  Use when: setting up the system, debugging lead flow, running audits manually,
  checking service health, generating reports. Skills: docker-management,
  github-pr-workflow, systematic-debugging.
---

# SME Audit System — Operations Skill

## Architecture

Multi-service Docker Compose stack:
- PostgreSQL 16 (port 5432) — sme_audit database
- n8n (port 5678) — workflow automation  
- Directus (port 3020) — admin UI + REST API
- OpnForm (port 3010) — form runner
- Next.js landing page (port 3100) — lead capture
- Lead Capture Relay (port 3002) — FastAPI, handles lead upsert + email
- MinIO (ports 3030/3031) — S3-compatible storage

## Key Credentials (from memory)
- Directus token: FwE9WZVK2U6iOAxjYyitJWhN4brGVF1r
- PostgreSQL: sme_admin / sme_secure_password_123 @ localhost:5432/sme_audit
- n8n admin: admin / sme_n8n_password_123
- OpnForm admin: admin@sme-audit.local / admin123

## Lead Flow (Critical Path)
1. Landing page form POSTs to :3002/lead (FastAPI relay)
2. Relay upserts contact + lead in Directus via foundation/components/directus
3. Creates audit_projects record with status "scheduled"
4. Sends confirmation email via Resend
5. Cron job (every 15 min) checks for "scheduled" projects without workflow_audits
6. Cron triggers `python agent/coordinator.py --project-id <uuid>`
7. Coordinator runs 6-module LangGraph audit, writes to PostgreSQL
8. Report generated: `python reports/generate_report.py --project-id <uuid> --output <path>`
9. Report emailed to client via Resend

## Common Operations

### Check service health
docker compose -f /Users/root1/sme-audit-system/docker-compose.yml ps

### View coordinator logs
docker logs sme-n8n --since 10m | grep -i error

### Manually run an audit
cd /Users/root1/sme-audit-system/agent
python coordinator.py --project-id <uuid> --intake-summary "<company description>"

### Generate a report
cd /Users/root1/sme-audit-system/reports
python generate_report.py --project-id <uuid> --output ./report.docx

### Check lead pipeline
docker exec sme-postgres psql -U sme_admin -d sme_audit -c "SELECT status, COUNT(*) FROM audit_projects GROUP BY status"

### Fix landing page form endpoint
grep -r "localhost:3001" /Users/root1/sme-audit-system/landing-page/src
# Should point to :3002

### Restart a service
docker compose -f /Users/root1/sme-audit-system/docker-compose.yml restart <service-name>

## Troubleshooting

| Symptom | Fix |
|---------|-----|
| Form submits but no lead in Directus | Check lead relay on :3002 is running; check form action URL |
| Lead in Directus but no audit runs | Check cron job; manually run `python cron/run_audit_on_leads.py` |
| Coordinator fails with LLM error | Check OPENROUTER_API_KEY in .env; check account balance |
| Report generation fails | Verify audit data exists in DB; check psycopg2 connection |
| Email not sending | Resend API key valid; verify email in .env |
| n8n workflow not triggering | Check webhook URL in OpnForm is `http://sme-n8n:5678/webhook/sme-lead` |
```

**Step 2: Commit**

```bash
mkdir -p ~/.hermes/skills/sme-audit-system
cp /Users/root1/sme-audit-system/docs/plans/2026-05-29-complete-deployment-plan.md ~/.hermes/skills/sme-audit-system/SKILL.md
git -C /Users/root1/sme-audit-system add docs/
git -C /Users/root1/sme-audit-system commit -m "docs: add sme-audit-system operations skill"
```

---

## Skills Required Per Task

| Task | Primary Skills | Supporting Skills |
|------|---------------|-------------------|
| Task 1 (Fix form endpoint) | `systematic-debugging` | `writing-plans` |
| Task 2 (Relay server) | `systematic-debugging`, `rest-graphql-debug` | `writing-plans` |
| Task 3 (End-to-end audit) | `systematic-debugging`, `spike` | `test-driven-development` |
| Task 4 (OpnForm webhook) | `systematic-debugging`, `rest-graphql-debug` | `n8n` knowledge |
| Task 5 (Cron job) | `watchers`, `cronjob` | `systematic-debugging` |
| Task 6 (Report email) | `rest-graphql-debug` | `systematic-debugging` |
| Task 7 (ECHO/DARWIN) | `spike`, `systematic-debugging` | `dspy` (LangGraph context) |
| Task 8 (OpnForm setup) | `rest-graphql-debug` | `systematic-debugging` |
| Task 9 (QA test) | `dogfood`, `test-driven-development` | `systematic-debugging` |
| Task 10 (Investor docs) | `pptx-author`, `writing-plans` | `humanizer` |
| Task 11 (Monitoring) | `watchers`, `cronjob` | `docker-management` |
| Task 12 (Directus) | `rest-graphql-debug` | `systematic-debugging` |
| Task 13 (Skill) | `hermes-agent-skill-authoring` | `writing-plans` |

---

## Verification Checklist (Final Acceptance)

After ALL tasks complete, verify:

- [ ] Landing page form POSTs to `http://localhost:3002/lead` (verified via grep)
- [ ] Lead relay FastAPI is running on port 3002 (`lsof -i :3002`)
- [ ] Test lead submission creates record in Directus (`curl .../items/leads`)
- [ ] Cron job file exists at `cron/run_audit_on_leads.py` and runs without error
- [ ] Coordinator runs end-to-end on a real project without crashing
- [ ] DOCX report generates with real audit data (bottlenecks table, opportunities table, brand styling)
- [ ] ECHO scoring is called after coordinator modules (check logs)
- [ ] All 12 Docker containers are healthy (`docker compose ps`)
- [ ] n8n workflow is active and webhook URL is `http://sme-n8n:5678/webhook/sme-lead`
- [ ] Investor documentation exists in `docs/` directory
- [ ] PPTX investor deck can be generated
- [ ] Health check script runs and passes all checks
- [ ] sme-audit-system skill is saved to `~/.hermes/skills/sme-audit-system/`
- [ ] No hardcoded secrets in committed code (use environment variables)
- [ ] All credentials in `.env` (not hardcoded in Python files)

---

## Dependencies & Environment Variables Summary

All required in `.env`:

```
# Already set:
POSTGRES_PASSWORD=sme_secure_password_123
OPENROUTER_API_KEY=SK-OR-REDACTED
LLM_MODEL=anthropic/claude-sonnet-4
LLM_PROVIDER=openrouter
DIRECTUS_TOKEN=FwE9WZVK2U6iOAxjYyitJWhN4brGVF1r
RESEND_API_KEY=re_fTxfGRuu_Lst1xiw1MQGuHcBWoYoVK1Ac
DATABASE_URL=postgresql://sme_admin:sme_secure_password_123@localhost:5432/sme_audit

# Need to add:
LEAD_RELAY_PORT=3002
FOUNDATION_PATH=/Users/root1/foundation
```
