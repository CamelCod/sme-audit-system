# SME Audit System — Complete Production Deployment Plan

> **For Hermes:** Use subagent-driven-development skill to implement this plan task-by-task via `delegate_task` subagents.

**Goal:** Production-ready SME Audit System — fully automated lead → audit → report → delivery pipeline that industrial engineering firms will pay for. Partners at agentcraftconsultency.com present this as proof-of-concept to get engineering firm partnerships who then offer AI opportunity audits to their own SME clients, generating recurring revenue.

**Architecture:** Docker Compose stack (PostgreSQL, n8n, Directus, OpnForm, MinIO, Next.js landing). Python LangGraph coordinator runs 6-module audit orchestration. Foundation components (ECHO scoring, DARWIN evolution, LLM factory, Directus client, email) provide self-improvement. Every new project extends foundation.

**Tech Stack:** Python 3.12 + LangGraph + psycopg2, Next.js 14 + TypeScript + Tailwind, PostgreSQL 16, n8n (self-hosted), Directus v11, OpnForm (self-hosted), Resend (transactional email), OpenRouter (LLM gateway: DeepSeek + Claude), foundation (~/foundation/components).

**Business Context for Investor Docs (for Hermes):**
- agentcraftconsultency.com is the consulting firm
- Target partners: industrial engineering firms with existing SME clients (manufacturing, logistics, distribution)
- Value prop to partners: offer AI opportunity audits to their clients, generate recurring value, reduce client churn
- Value prop to end-client SMEs: we find the bottlenecks their systems create and quantify exactly how much money they're leaving on the table
- Pricing model: $2,500-$7,500 per audit (productized), upsells to implementation retainer
- Core thesis: "Operational diagnostics and quantified bottlenecks must precede automation" — not AI sales, real operational consulting

---

## AUDIT: What Works, What Doesn't

### ✅ RUNNING & HEALTHY (as of 2026-05-30)

| Service | Port | Status | Notes |
|---------|------|--------|-------|
| PostgreSQL (sme_audit) | 5432 | HEALTHY | 24 contacts, 10 companies, 19 audit_projects (1 report_drafting, 18 scheduled) |
| Landing Page (Next.js) | 3100 | HEALTHY | Form POSTs to :3002 relay |
| OpnForm | 3010 | HEALTHY | Email set to log (webhook to n8n not verified) |
| n8n | 5678 | HEALTHY | sme-lead-capture workflow imported |
| Directus | 3020 | HEALTHY | Collections exist, admin panel accessible |
| MinIO | 3030/3031 | HEALTHY | Storage ready |
| Lead Capture Relay (:3002) | 3002 | HEALTHY | Foundation components loaded |

### ❌ BROKEN / NOT STARTED

1. **18/19 audit_projects stuck at "scheduled" — coordinator never triggered automatically** — cron job doesn't exist
2. **No automated DOCX report generation** — `reports/generate_report.py` exists but never tested with real data, not wired into pipeline
3. **No email delivery** — confirmation email uses foundation email component but RESEND_API_KEY may not be set
4. **ECHO + DARWIN not wired into coordinator** — self-improvement loop doesn't run
5. **OpnForm → n8n webhook unverified** — may not be pointing at correct URL
6. **No investor documentation** — no PPTX deck, whitepaper, architecture diagram, one-pager for agentcraft pitch
7. **No health watchdog** — no monitoring for service failures
8. **Directus API 403 on custom collections** — Directus token gets 403 on sme-audit collections despite admin role (uses psycopg2 workaround)
9. **Coordinator ran on 1 project manually** — never automated batch run on the 19 existing projects

### 🔑 CRITICAL PATH DEPENDENCY

```
Landing Page Form → :3002/lead → Directus API (company + contact + lead + project)
                                         ↓
                              Cron (every 15 min) — picks up "scheduled" projects
                                         ↓
                              agent/coordinator.py — runs 6-module LangGraph audit
                                         ↓
                              PostgreSQL (writes: workflows, bottlenecks, opportunities)
                                         ↓
                              reports/generate_report.py — produces DOCX
                                         ↓
                              Email (Resend) → client inbox (confirmation + report delivery)
```

The system is only revenue-generating if every link works. Currently only form → relay → Directus (first link) is verified.

---

## PHASE 1: Complete the Lead → Audit → Report Pipeline

### Task 1: Run coordinator on all 19 existing projects (batch verify)

**Objective:** Confirm coordinator works on all projects end-to-end before automating.

**Files:**
- Run: `agent/coordinator.py`
- Read: `db/init.sql` for schema

**Step 1: Get all project UUIDs with company data**

```bash
docker exec sme-postgres psql -U sme_admin -d sme_audit -t -c \
  "SELECT ap.id, c.name FROM audit_projects ap JOIN companies c ON c.id = ap.company_id WHERE ap.status = 'scheduled' LIMIT 5;"
```

**Step 2: Run coordinator on a test project**

```bash
cd /Users/root1/sme-audit-system
PYTHONPATH=/Users/root1 python3 agent/coordinator.py \
  --project-id "<uuid>" \
  --intake-summary "Manufacturing company, 25 employees, manual order processing, Excel-based tracking"
```

Expected: Project status changes to `report_drafting`, data in `workflow_audits`, `bottlenecks`, `opportunities`.

**Step 3: Check results**

```bash
docker exec sme-postgres psql -U sme_admin -d sme_audit -c \
  "SELECT status, COUNT(*) FROM audit_projects GROUP BY status;"
```

**Step 4: Commit after confirming at least 2 projects complete**

```bash
git add agent/coordinator.py && git commit -m "test: batch run coordinator on existing projects"
```

---

### Task 2: Add ECHO + DARWIN self-improvement loop to coordinator

**Objective:** Every module's LLM output is scored by ECHO. Below-threshold scores trigger DARWIN prompt evolution. This is what makes the system improve itself over time.

**Files:**
- Modify: `agent/coordinator.py` (inject ECHO calls after each node)
- Check: `/Users/root1/foundation/components/heart/echo.py`
- Check: `/Users/root1/foundation/components/heart/darwin.py`

**Step 1: Verify foundation heart components exist and are importable**

```bash
PYTHONPATH=/Users/root1 python3 -c "
from foundation.components.heart.echo import score_audit_output
from foundation.components.heart.darwin import evolve_prompts
print('ECHO OK:', score_audit_output('intake', {'summary': 'test'}, {}))
print('DARWIN OK')
"
```

**Step 2: Add ECHO scoring after each node function**

In `coordinator.py`, after each node function completes and before returning:

```python
from foundation.components.heart.echo import score_audit_output

# After node_intake:
echo_score = score_audit_output('intake', {'summary': result.get('summary', '')}, state)
state['confidence_score'] = min(state.get('confidence_score', 50), echo_score)
if echo_score < 0.6:
    logger.warning(f"ECHO score {echo_score:.2f} below threshold — flagging for DARWIN review")
```

**Step 3: Add DARWIN trigger on audit completion**

After `node_report_generation` completes, in main():

```python
def on_audit_complete(project_id: str, avg_echo: float):
    if avg_echo < 0.7:
        evolve_prompts(project_id)
        logger.info(f"DARWIN triggered for {project_id} (avg ECHO: {avg_echo:.2f})")
```

**Step 4: Test import**

```bash
cd /Users/root1/sme-audit-system && PYTHONPATH=/Users/root1 python3 -c \
  "from agent.coordinator import build_audit_graph; print('Import OK')"
```

**Step 5: Commit**

```bash
git add agent/coordinator.py && git commit -m "feat: ECHO scoring and DARWIN evolution trigger wired into coordinator"
```

---

### Task 3: Create cron job to run coordinator on "scheduled" projects

**Objective:** Every 15 minutes, pick up new "scheduled" projects and fire the coordinator. This closes the automation loop.

**Files:**
- Create: `cron/run_audit_on_leads.py`
- Create: `cron/run_report_delivery.py`

**Step 1: Write the audit trigger cron**

```python
#!/usr/bin/env python3
"""
Cron: Check for scheduled audit_projects and run coordinator.
Schedule: Every 15 minutes via crontab.
"""
import os, sys, psycopg2, subprocess
from psycopg2.extras import RealDictCursor

DATABASE_URL = os.environ["DATABASE_URL"]
PYTHONPATH = "/Users/root1"

def find_pending_projects():
    conn = psycopg2.connect(DATABASE_URL)
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute("""
        SELECT ap.id as project_id, c.full_name, c.work_email, co.name as company_name, ap.status
        FROM audit_projects ap
        JOIN contacts c ON c.id = ap.contact_id
        JOIN companies co ON co.id = c.company_id
        WHERE ap.status = 'scheduled'
        AND ap.company_id IS NOT NULL
        LIMIT 5
    """)
    result = cur.fetchall()
    conn.close()
    return result

def main():
    pending = find_pending_projects()
    if not pending:
        print("No pending audits.")
        return
    for proj in pending:
        print(f"Audit starting: {proj['project_id']} ({proj['company_name']})")
        # Fire and forget — coordinator runs async
        subprocess.Popen([
            sys.executable, "agent/coordinator.py",
            "--project-id", proj["project_id"],
            "--intake-summary", f"Audit for {proj['company_name']}"
        ], cwd="/Users/root1/sme-audit-system",
           env={**os.environ, "PYTHONPATH": PYTHONPATH},
           stdout=open(f"/tmp/audit_{proj['project_id'][:8]}.log", "w"),
           stderr=subprocess.STDOUT)
        # Small stagger to avoid DB overload
        import time; time.sleep(5)

if __name__ == "__main__":
    main()
```

**Step 2: Write the report delivery cron**

```python
#!/usr/bin/env python3
"""
Cron: Check for completed audits (status=report_drafting) without a delivered report.
Generate DOCX and email to client via Resend.
"""
import os, sys, base64, psycopg2, subprocess
from psycopg2.extras import RealDictCursor
from datetime import datetime

DATABASE_URL = os.environ["DATABASE_URL"]
RESEND_API_KEY = os.environ.get("RESEND_API_KEY", "")
PYTHONPATH = "/Users/root1"

def find_completed_audits():
    conn = psycopg2.connect(DATABASE_URL)
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute("""
        SELECT ap.id as project_id, c.full_name, c.work_email, co.name as company_name
        FROM audit_projects ap
        JOIN contacts c ON c.id = ap.contact_id
        JOIN companies co ON co.id = c.company_id
        WHERE ap.status = 'report_drafting'
        AND NOT EXISTS (SELECT 1 FROM reports r WHERE r.project_id = ap.id)
        LIMIT 5
    """)
    if cur.rowcount == 0:
        conn.close()
        return []
    result = cur.fetchall()
    conn.close()
    return result

def generate_and_email(project_id, to_email, company_name, full_name):
    out_path = f"/tmp/report_{project_id}.docx"
    result = subprocess.run([
        sys.executable, "reports/generate_report.py",
        "--project-id", project_id, "--output", out_path
    ], capture_output=True, text=True, cwd="/Users/root1/sme-audit-system",
       env={**os.environ, "PYTHONPATH": PYTHONPATH})
    if result.returncode != 0:
        print(f"Report failed for {project_id}: {result.stderr[:200]}")
        return False

    if not RESEND_API_KEY:
        print(f"No RESEND_API_KEY — skipping email to {to_email}, report at {out_path}")
        return False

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
<p>This document contains your workflow mapping, bottleneck analysis, cash leakage score, and ranked automation opportunities with ROI estimates.</p>
<p>Reply to schedule a debrief call.</p>""",
        "attachments": [{"filename": f"{company_name}_audit_report.docx", "content": file_data}]
    })
    return True

def main():
    for audit in find_completed_audits():
        print(f"Delivering report for {audit['project_id']} -> {audit['work_email']}")
        ok = generate_and_email(audit['project_id'], audit['work_email'],
                                audit['company_name'], audit['full_name'])
        if ok:
            conn = psycopg2.connect(DATABASE_URL)
            cur = conn.cursor()
            cur.execute(
                "INSERT INTO reports (id, project_id, delivered_at) VALUES (%s, %s, %s)",
                (str(uuid.uuid4()), audit['project_id'], datetime.now())
            )
            conn.commit()
            conn.close()

if __name__ == "__main__":
    main()
```

**Step 3: Create cron directory and set permissions**

```bash
mkdir -p /Users/root1/sme-audit-system/cron
chmod +x /Users/root1/sme-audit-system/cron/run_audit_on_leads.py
chmod +x /Users/root1/sme-audit-system/cron/run_report_delivery.py
```

**Step 4: Test manually**

```bash
cd /Users/root1/sme-audit-system && PYTHONPATH=/Users/root1 python3 cron/run_audit_on_leads.py
```

**Step 5: Add to crontab**

```bash
crontab -e
# Add:
*/15 * * * * cd /Users/root1/sme-audit-system && PYTHONPATH=/Users/root1 /usr/bin/python3 cron/run_audit_on_leads.py >> /tmp/cron_audit.log 2>&1
*/15 * * * * cd /Users/root1/sme-audit-system && PYTHONPATH=/Users/root1 /usr/bin/python3 cron/run_report_delivery.py >> /tmp/cron_report.log 2>&1
```

**Step 6: Commit**

```bash
git add cron/ && git commit -m "feat: add audit cron and report delivery cron"
```

---

### Task 4: Wire DOCX report generation end-to-end

**Objective:** Verify `reports/generate_report.py` generates real DOCX from project data with brand styling.

**Files:**
- Inspect: `reports/generate_report.py`
- Test: One completed project

**Step 1: Check generate_report.py interface**

```bash
cd /Users/root1/sme-audit-system/reports && PYTHONPATH=/Users/root1 python3 generate_report.py --help
```

**Step 2: Find a project with data**

```bash
docker exec sme-postgres psql -U sme_admin -d sme_audit -t -c \
  "SELECT ap.id FROM audit_projects ap WHERE ap.status = 'report_drafting' LIMIT 1;"
```

**Step 3: Generate report**

```bash
cd /Users/root1/sme-audit-system
PYTHONPATH=/Users/root1 python3 reports/generate_report.py \
  --project-id "<report_drafting_uuid>" \
  --output /tmp/test_report.docx
ls -lh /tmp/test_report.docx
```

**Step 4: Verify file is valid DOCX**

```bash
unzip -l /tmp/test_report.docx | head -20
# Should show word/document.xml and word/styles.xml
```

**Step 5: Fix any errors and commit**

```bash
git add reports/generate_report.py && git commit -m "fix: verify DOCX generation on real project data"
```

---

### Task 5: Fix and verify OpnForm → n8n webhook

**Objective:** Ensure OpnForm form submissions can trigger n8n as a backup relay path.

**Files:**
- Check: `workflow/sme-lead-capture.json`
- Check: OpnForm at localhost:3010

**Step 1: Get the webhook URL from the n8n workflow**

```bash
cat /Users/root1/sme-audit-system/workflow/sme-lead-capture.json | \
  python3 -c "import sys,json; w=json.load(sys.stdin); print([n for n in w['nodes'] if 'Webhook' in n.get('name','')])"
```

**Step 2: Login to OpnForm**

URL: http://localhost:3010
Email: admin@sme-audit.local
Password: admin123

Navigate: Form → Settings → Integrations → Webhooks
Verify URL is: `http://sme-n8n:5678/webhook/sme-lead` (container name not localhost)

**Step 3: Submit test**

```bash
docker logs sme-n8n --since 2m 2>/dev/null | grep -i webhook
```

**Step 4: If wrong, fix in OpnForm UI**

**Step 5: Commit**

```bash
git add workflow/sme-lead-capture.json && git commit -m "fix: OpnForm webhook URL verified"
```

---

### Task 6: Health watchdog for all services

**Objective:** Alert when any service fails. Recover by restarting containers.

**Files:**
- Create: `cron/health_watchdog.py`

**Step 1: Write watchdog**

```python
#!/usr/bin/env python3
"""
Health watchdog: checks all services, alerts on failure.
Schedule: Every 5 minutes.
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

def send_alert(message):
    if not ALERT_WEBHOOK:
        print(f"[WATCHDOG] {message}")
        return
    subprocess.run(["curl", "-s", "-X", "POST", ALERT_WEBHOOK,
                    "-H", "Content-Type: application/json",
                    "-d", json.dumps({"text": f"[SME Audit Watchdog] {message}"})])

def main():
    failed = [name for name, cmd in SERVICES if not check_service(name, cmd)]
    if failed:
        send_alert(f"Services DOWN: {', '.join(failed)}")
    else:
        print("[WATCHDOG] All services healthy")

if __name__ == "__main__":
    main()
```

**Step 2: Make executable and test**

```bash
chmod +x /Users/root1/sme-audit-system/cron/health_watchdog.py
python3 /Users/root1/sme-audit-system/cron/health_watchdog.py
```

Expected: "All services healthy"

**Step 3: Add to crontab**

```bash
crontab -e
# Add:
*/5 * * * * /usr/bin/python3 /Users/root1/sme-audit-system/cron/health_watchdog.py >> /tmp/cron_watchdog.log 2>&1
```

**Step 4: Commit**

```bash
git add cron/health_watchdog.py && git commit -m "feat: health watchdog for all services"
```

---

## PHASE 2: Fix Directus + DB Integrity

### Task 7: Fix Directus admin permissions (403 on custom collections)

**Objective:** Make Directus API reliable for all collections. Currently admin token hits 403 on sme-audit collections.

**Approach:** This is a Directus v11 permissions quirk. The cleanest fix is to re-create the collections via the Directus UI using the Admin role explicitly, OR to use a static token with full access. Since the coordinator uses psycopg2 directly, the priority is fixing it for any scripts that use the DirectusClient.

**Step 1: Login to Directus UI**

URL: http://localhost:3020/admin
User: admin@smeaudit.io
Password: [check .env DIRECTUS_ADMIN_PASSWORD]

Step 2: Navigate: Settings → Collections → Each collection (audit_projects, contacts, companies, leads, etc.) → Settings → Permissions → Check ALL endpoints for Admin role.

Step 3: If still 403, generate a static token:
Settings → API Tokens → Create Static Token with full access.

Step 4: Update `.env` with the static token.

**Step 5: Test with Python**

```bash
PYTHONPATH=/Users/root1 python3 -c "
from foundation.components.directus import DirectusClient
dc = DirectusClient()
r = dc.query('companies', {})
print(f'Directus companies: {len(r)} records')
"
```

---

### Task 8: Audit all 18 remaining projects through coordinator

**Objective:** After coordinator auto-run on cron is working, verify all 19 projects have audit data. This demonstrates the full pipeline working.

**Step 1: Trigger via cron or direct run**

Wait for cron to fire (or manually trigger after cron is running).

**Step 2: Verify in 30 minutes**

```bash
docker exec sme-postgres psql -U sme_admin -d sme_audit -c \
  "SELECT status, COUNT(*) FROM audit_projects GROUP BY status;"
```

Expected: Most projects should be `report_drafting` or `review`.

**Step 3: Verify report count**

```bash
docker exec sme-postgres psql -U sme_admin -d sme_audit -c \
  "SELECT COUNT(*) as generated_reports FROM reports;"
```

---

## PHASE 3: Investor Documentation Package

Build a multi-level investor package for agentcraftconsultency.com — for presenting to industrial engineering firm partners.

### Task 9: Build investor PPTX deck

**Objective:** Create a 12-slide boardroom-ready PPTX using `pptx-author` skill. Used for in-person partner presentations to industrial engineering firms.

**Files:**
- Create: `docs/investor/SME-Audit-Partner-Deck.pptx`
- Skills: `pptx-author`, `consulting-deck-auditor`

**Slide Structure:**

| Slide | Title | Content |
|-------|-------|---------|
| 1 | Cover | "AI Opportunity Audit" + agentcraftconsultency.com + tagline |
| 2 | The Problem | SMEs lose 15-30% of revenue to operational inefficiency (cash leakage) |
| 3 | The Insight | Every SME has system-generated bottlenecks nobody quantifies |
| 4 | Our Solution | 6-module operational audit — workflow mapping → bottleneck analysis → quantified ROI |
| 5 | How It Works | Lead capture → LangGraph audit → DOCX report → client inbox (2-week turnaround) |
| 6 | What You Get | Brand-styled DOCX with bottleneck map, cash leakage score, automation opportunities |
| 7 | Case Study | [Use real data from project 3499489b — 10 opportunities, 65/100 leakage] |
| 8 | ROI to the Client | Example: $12K identified savings / $3K implementation cost / 4-month payback |
| 9 | Partner Model | How industrial engineering firms offer this to their SME clients |
| 10 | Pricing | $2,500–$7,500 per audit (productized), upsell to implementation retainer |
| 11 | Tech Stack | Open-source self-hosted, LLM-only recurring cost — compliant with partner IT policies |
| 12 | Call to Action | Next step: pilot audit with one client |

**Step 1: Build PPTX using pptx-author**

Use `pptx-author` skill to generate.

**Step 2: Run consulting-deck-auditor on it**

```bash
# Delegate to subagent with consulting-deck-auditor skill loaded
```

**Step 3: Commit**

```bash
git add docs/investor/ && git commit -m "docs: add investor PPTX deck"
```

---

### Task 10: Build architecture diagram

**Objective:** Create a dark-themed SVG architecture diagram showing the full lead → audit → report pipeline with all components.

**Files:**
- Create: `docs/investor/architecture-diagram.html`
- Skills: `architecture-diagram` or `concept-diagrams`

**Step 1: Create diagram showing:**

```
[LinkedIn Ad / Landing Form]
        ↓
[Landing Page :3100]
        ↓
[Lead Capture Relay :3002 (FastAPI)]
        ↓
[Directus :3020] ←→ [PostgreSQL :5432]
        ↓                      ↓
[n8n :5678]              [LangGraph Coordinator]
        ↓                      ↓
[OpnForm :3010]     ←→  [ECHO + DARWIN Heart]
        ↓                      ↓
[MinIO :3030]      ←→  [Reports DOCX Generator]
        ↓                      ↓
[Email Resend]     ←  [Report Delivery Cron]
```

**Step 2: Commit**

```bash
git add docs/investor/architecture-diagram.html
git commit -m "docs: add architecture diagram"
```

---

### Task 11: Write investor whitepaper

**Objective:** 4-6 page whitepaper defining the market opportunity, methodology, and commercial model. Uses `consulting-deck-auditor` for quality assurance.

**Files:**
- Create: `docs/investor/SME-Audit-Whitepaper.md`
- Skills: `consulting-deck-auditor`, `humanizer`

**Structure:**

```
1. Executive Summary (200 words)
2. The Problem: System-Generated Cash Leakage in SMEs (500 words)
3. Our Methodology: The 6-Module Operational Audit (800 words)
4. Case Study: Manufacturing Company (400 words, use real data)
5. Commercial Model: Productized Audit + Implementation Upsell (300 words)
6. Partner Value Proposition (300 words)
7. Conclusion + Call to Action (100 words)
```

**Step 1: Write using foundation LLM with structured output**

Use DeepSeek via OpenRouter to draft.

**Step 2: Run through consulting-deck-auditor**

```bash
# Delegate subagent with consulting-deck-auditor loaded
```

**Step 3: Commit**

```bash
git add docs/investor/SME-Audit-Whitepaper.md
git commit -m "docs: add investor whitepaper"
```

---

### Task 12: Write one-pager (single page)

**Objective:** Single A4/letter page summarizing the audit offering for email attachments and casual distribution.

**Files:**
- Create: `docs/investor/SME-Audit-One-Pager.md`

**Content:**
- Tagline: "Know exactly how much your systems are costing you"
- What it is (1 sentence)
- What you get (bullet list, 5 items)
- Example ROI numbers
- Price range
- CTA: "Reply to schedule a free 30-min discovery call"

**Step 1: Write**

```bash
# Direct write with appropriate content
```

**Step 2: Commit**

```bash
git add docs/investor/SME-Audit-One-Pager.md
git commit -m "docs: add one-pager"
```

---

### Task 13: QA investor materials with consulting-deck-auditor

**Objective:** Ensure all investor materials pass the five-layer consulting QA review before distribution.

**Files:**
- Skills: `consulting-deck-auditor`

**Step 1: QA the PPTX deck** — delegate subagent with consulting-deck-auditor skill loaded

**Step 2: QA the whitepaper** — same

**Step 3: Fix all HIGH severity issues flagged**

**Step 4: Commit final investor materials**

```bash
git add docs/investor/ && git commit -m "docs: investor materials pass consulting QA"
```

---

## PHASE 4: Foundation + Integration QA

### Task 14: Verify all foundation imports across the codebase

**Objective:** Ensure every `from foundation.components` import in the sme-audit-system works correctly.

**Step 1: Test all foundation imports**

```bash
cd /Users/root1/sme-audit-system
PYTHONPATH=/Users/root1 python3 -c "
# Test all imports used in sme-audit-system
from foundation.components.directus import DirectusClient, DirectusError
from foundation.components.email import send_confirmation_email
from foundation.components.heart.echo import score_audit_output
from foundation.components.heart.darwin import evolve_prompts
from foundation.components.llm import get_llm  # if exists
print('All foundation imports OK')
"
```

**Step 2: Fix any broken imports**

---

### Task 15: Full integration QA — browser-based test

**Objective:** End-to-end browser test of the full pipeline — form submission → coordinator → report delivery.

**Skills:** `dogfood`, `browser`

**Step 1: Open landing page**

```bash
open http://localhost:3100
```

**Step 2: Fill and submit the lead capture form**

Use browser automation to:
1. Fill: Full name, work email, company name, employee count
2. Click submit
3. Verify success message

**Step 3: Check Directus for new records**

```bash
docker exec sme-postgres psql -U sme_admin -d sme_audit -c \
  "SELECT full_name, work_email FROM contacts ORDER BY created_at DESC LIMIT 3;"
```

**Step 4: Wait for cron to fire, then check project status**

```bash
sleep 120
docker exec sme-postgres psql -U sme_admin -d sme_audit -c \
  "SELECT status, COUNT(*) FROM audit_projects GROUP BY status;"
```

**Step 5: Verify DOCX generated for completed project**

```bash
ls -lh /tmp/report_*.docx 2>/dev/null | tail -5
```

**Step 6: Commit QA results**

```bash
git add docs/qa/integration-test-results.md
git commit -m "docs: full integration QA passed"
```

---

## PHASE 5: Operations Documentation

### Task 16: Save sme-audit-ops skill (runbook for ongoing operations)

**Objective:** Document how to operate the system day-to-day so any consultant can run it.

**Files:**
- Create: `~/.hermes/skills/sme-audit-ops/SKILL.md`

**Content:**
- Service URLs, credentials, ports
- Common operations (start/stop services, check logs, restart a service)
- How to run a manual audit
- How to check audit status
- How to regenerate a report
- Troubleshooting guide
- Cron job management

**Commit:**

```bash
git add ~/.hermes/skills/sme-audit-ops/
git commit -m "docs: add sme-audit-ops runbook skill"
```

---

## Implementation Order Summary

| # | Task | Type | Time | Skills Needed |
|---|------|------|------|--------------|
| 1 | Run coordinator on existing projects | spike/verify | 15 min | terminal |
| 2 | Wire ECHO + DARWIN | code | 30 min | terminal, file |
| 3 | Audit cron + report delivery cron | code | 30 min | terminal, file |
| 4 | Wire DOCX end-to-end | verify/fix | 15 min | terminal |
| 5 | Fix OpnForm → n8n webhook | verify | 15 min | browser |
| 6 | Health watchdog cron | code | 15 min | terminal, file |
| 7 | Fix Directus admin perms | ops | 20 min | browser |
| 8 | Audit all 19 projects | automation | 60 min | terminal (batch) |
| 9 | Build investor PPTX | creative | 45 min | pptx-author, consulting-deck-auditor |
| 10 | Architecture diagram | creative | 30 min | architecture-diagram |
| 11 | Write investor whitepaper | creative | 45 min | humanizer, consulting-deck-auditor |
| 12 | Write one-pager | creative | 15 min | humanizer |
| 13 | QA investor materials | review | 30 min | consulting-deck-auditor |
| 14 | Foundation import verification | verify | 15 min | terminal |
| 15 | Full browser integration QA | QA | 30 min | browser, dogfood |
| 16 | Save sme-audit-ops skill | docs | 30 min | terminal, file |

Total estimated time: ~6 hours across all tasks.

---

## Verification Commands (Quick Health Check)

```bash
# 1. Are all services up?
docker ps --format "table {{.Names}}\t{{.Status}}" | grep sme

# 2. Is relay healthy?
curl -s http://localhost:3002/health

# 3. Pending audits?
docker exec sme-postgres psql -U sme_admin -d sme_audit -c \
  "SELECT status, COUNT(*) FROM audit_projects GROUP BY status;"

# 4. Cron running?
crontab -l | grep sme-audit

# 5. Report generated?
docker exec sme-postgres psql -U sme_admin -d sme_audit -c \
  "SELECT COUNT(*) as delivered_reports FROM reports;"

# 6. Watchdog log?
tail -5 /tmp/cron_watchdog.log
```
