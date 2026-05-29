# Discovery Form Integration Plan — SME Audit System

> **For Hermes:** Use subagent-driven-development skill to implement this plan task-by-task.

**Goal:** Replace the 4-field landing page with the full AgentCraft Discovery Form (60+ fields, 4 phases, live ROI calculator). Lead submits discovery form → data stored in Directus → coordinator skips intake questions and goes straight to ECHO scoring. Every audit gets accurate ROI baselines before LLM inference runs.

**Architecture:** Landing page remains the entry point (LinkedIn ads, referrals). Instead of a static 4-field form, it embeds or redirects to the discovery form. Discovery form submits to `POST /discovery-form` on the relay. Relay parses the payload, writes rich intake data to Directus, and flags the project as `discovery_complete`. Coordinator detects this flag and skips Module 1 intake questions.

**Tech Stack:** Next.js (landing page), FastAPI relay (lead_capture_relay.py), Directus v11, PostgreSQL, foundation `deepseek` LLM integration.

---

## AUDIT: Discovery Form vs Current SME Audit

### What the Discovery Form Has That SME Audit Doesn't

| Discovery Form Feature | SME Audit Currently | Gap |
|---|---|---|
| 4-phase stepped wizard UI | Single static form | **Major UX gap** |
| Industry dropdown (9 verticals) | employee_count only | **No industry context** |
| IT systems inventory (textarea) | none | **No systems data** |
| Pain intensity matrix (hrs + impact per pain) | none | **No bottleneck quantification** |
| Labour cost inputs (hrCost × affectedStaff × hrsLost) | none | **No ROI baseline** |
| Rework cost + frequency | none | **No quality cost data** |
| Deals lost + deal value | none | **No revenue impact data** |
| Penalty cost exposure | none | **No compliance cost data** |
| Live ROI calculator (calculates as you type) | none | **No real-time value demo** |
| Previous fix attempts field | none | **No failed-solution guard** |
| ISO/QMS status | none | **No compliance maturity** |
| Phase navigation sidebar | none | **No progress visibility** |

### What the SME Audit Has That Discovery Form Doesn't
- Source tracking (linkedin/website/referral) — needed for channel analytics
- Minimal friction (4 fields vs 60+) — landing page conversion principle

### The Fix: Option 2+3
**Keep the 4-field landing page as entry point** (preserves source tracking and conversion rate). **Redirect to discovery form after submission** for leads that want to accelerate their audit. Coordinator uses discovery data when available, falls back to 6-question intake when not.

---

## PHASE 1: Database Schema — Add Intake Fields

### Task 1: Add `discovery_data` JSONB column to `audit_projects`

**Objective:** Store full discovery form payload as structured JSON in the project record.

**Files:**
- Modify: Directus collection settings (via API or migration)
- Test: `psql` verification query

**Step 1: Add column via psql**

Run:
```sql
ALTER TABLE audit_projects
  ADD COLUMN IF NOT EXISTS discovery_data JSONB DEFAULT NULL,
  ADD COLUMN IF NOT EXISTS discovery_completed_at TIMESTAMPTZ DEFAULT NULL;
COMMENT ON COLUMN audit_projects.discovery_data IS 'Full 4-phase discovery form payload';
```

Expected: `ALTER TABLE` — 0 rows affected (no error)

**Step 2: Verify column exists**

Run:
```sql
SELECT column_name, data_type FROM information_schema.columns
  WHERE table_name='audit_projects' AND column_name IN ('discovery_data','discovery_completed_at');
```

Expected: 2 rows — `discovery_data | jsonb` and `discovery_completed_at | timestamp with time zone`

**Step 3: Add Directus field via API**

Run:
```bash
TOKEN=$(cat /tmp/directus_token.txt)
curl -s -X POST "http://localhost:3020/fields/audit_projects" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "field": "discovery_data",
    "type": "json",
    "meta": { "special": "cast-json", "interface": "code", "options": { "language": "json" } }
  }'
```

Expected: HTTP 200

**Step 4: Commit**

```bash
cd /Users/root1/sme-audit-system
git add db/migrations/
git commit -m "feat(schema): add discovery_data JSONB to audit_projects"
```

---

### Task 2: Add `industry` and `country` to `companies` if not present

**Objective:** Store industry vertical and country so coordinator can scope bottleneck patterns.

**Files:**
- Check: `companies` table columns
- Modify: Directus collection (via API)

**Step 1: Check existing columns**

Run:
```bash
docker exec sme-postgres psql -U sme_admin -d sme_audit -c \
  "SELECT column_name FROM information_schema.columns WHERE table_name='companies' AND column_name IN ('industry','country','notes');"
```

Expected: `industry` and `notes` already exist. `country` may be missing.

**Step 2: Add `country` if missing**

If `country` not in list:
```sql
ALTER TABLE companies ADD COLUMN IF NOT EXISTS country VARCHAR(10) DEFAULT NULL;
```

**Step 3: Add Directus field for `country`**

Run:
```bash
TOKEN=$(cat /tmp/directus_token.txt)
curl -s -X POST "http://localhost:3020/fields/companies" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"field":"country","type":"string","meta":{"interface":"input","options":{"placeholder":"UAE, KSA, Kuwait..."}}}'
```

Expected: HTTP 200

**Step 4: Commit**

```bash
git add db/migrations/
git commit -m "feat(schema): add country field to companies"
```

---

### Task 3: Add ROI baseline columns to `audit_projects`

**Objective:** Store the 8 ROI inputs as top-level columns so coordinator can query them without parsing JSON.

**Files:**
- Modify: `audit_projects` table
- Test: `psql` verification

**Step 1: Add ROI baseline columns**

Run:
```sql
ALTER TABLE audit_projects ADD COLUMN IF NOT EXISTS avg_hourly_cost NUMERIC(10,2) DEFAULT NULL;
ALTER TABLE audit_projects ADD COLUMN IF NOT EXISTS affected_staff_count INTEGER DEFAULT NULL;
ALTER TABLE audit_projects ADD COLUMN IF NOT EXISTS hrs_lost_per_week NUMERIC(5,2) DEFAULT NULL;
ALTER TABLE audit_projects ADD COLUMN IF NOT EXISTS rework_cost_per_event NUMERIC(10,2) DEFAULT NULL;
ALTER TABLE audit_projects ADD COLUMN IF NOT EXISTS rework_freq VARCHAR(20) DEFAULT NULL;
ALTER TABLE audit_projects ADD COLUMN IF NOT EXISTS deals_lost_per_year INTEGER DEFAULT NULL;
ALTER TABLE audit_projects ADD COLUMN IF NOT EXISTS avg_deal_value NUMERIC(12,2) DEFAULT NULL;
ALTER TABLE audit_projects ADD COLUMN IF NOT EXISTS penalty_cost_per_year NUMERIC(12,2) DEFAULT NULL;
```

Expected: No errors (0 rows affected each)

**Step 2: Verify all columns**

Run:
```sql
SELECT column_name, data_type FROM information_schema.columns
  WHERE table_name='audit_projects'
    AND column_name IN ('avg_hourly_cost','affected_staff_count','hrs_lost_per_week',
                         'rework_cost_per_event','rework_freq','deals_lost_per_year',
                         'avg_deal_value','penalty_cost_per_year','discovery_data')
  ORDER BY column_name;
```

Expected: 9 rows

**Step 3: Add Directus fields (batch)**

Run:
```bash
TOKEN=$(cat /tmp/directus_token.txt)
for FIELD in avg_hourly_cost affected_staff_count hrs_lost_per_week rework_cost_per_event rework_freq deals_lost_per_year avg_deal_value penalty_cost_per_year; do
  curl -s -X POST "http://localhost:3020/fields/audit_projects" \
    -H "Authorization: Bearer $TOKEN" \
    -H "Content-Type: application/json" \
    -d "{\"field\":\"$FIELD\",\"type\":\"integer\",\"meta\":{\"interface\":\"input\",\"options\":{\"min\":0}}}"
done
```

Expected: 8 × HTTP 200

**Step 4: Commit**

```bash
git add db/migrations/
git commit -m "feat(schema): add ROI baseline columns to audit_projects"
```

---

## PHASE 2: Relay — Add Discovery Form Endpoint

### Task 4: Add `POST /discovery-form` to `lead_capture_relay.py`

**Objective:** Accept the full 4-phase discovery form payload, store it in Directus, and mark the project as `discovery_complete`.

**Files:**
- Modify: `lead_capture_relay.py`

**Step 1: Read current relay structure**

Run:
```bash
head -60 /Users/root1/sme-audit-system/lead_capture_relay.py
```

**Step 2: Add discovery form route (add after existing `/lead` handler)**

```python
@app.post("/discovery-form")
async def discovery_form(request: Request):
    """Receive full 4-phase discovery form. Parse and store in Directus."""
    form_data = await request.form()
    data = {k: v for k, v in form_data.items()}

    # Extract project_id (may come as hidden field)
    project_id = data.get("project_id") or data.get("lead_id")

    token = get_directus_token()
    headers = {"Authorization": f"Bearer {token}"}

    # Write discovery_data as full JSON payload
    discovery_payload = {
        "phase1_company": {
            "company_name": data.get("companyName"),
            "industry": data.get("industry"),
            "country": data.get("country"),
            "size": data.get("sizeGroup"),
            "revenue": data.get("revGroup"),
            "biz_activity": data.get("bizActivity"),
            "subcontractors": data.get("subGroup"),
            "docs_documented": data.get("docGroup"),
            "systems": data.get("systems"),
            "data_storage": data.get("dataGroup"),
            "qms_status": data.get("qmsGroup"),
            "it_contact": data.get("itContact"),
        },
        "phase2_pain": {
            "biggest_pain": data.get("biggestPain"),
            "pain_areas": data.get("painAreas"),
            "pain_matrix": {
                "manual_entry_hrs": data.get("h1"),
                "manual_entry_impact": data.get("s1"),
                "rework_hrs": data.get("h2"),
                "rework_impact": data.get("s2"),
                "delays_hrs": data.get("h3"),
                "delays_impact": data.get("s3"),
                "compliance_hrs": data.get("h4"),
                "compliance_impact": data.get("s4"),
                "cost_tracking_hrs": data.get("h5"),
                "cost_tracking_impact": data.get("s5"),
                "scheduling_hrs": data.get("h6"),
                "scheduling_impact": data.get("s6"),
            },
            "prev_attempts": data.get("prevAttempts"),
            "unlocks": data.get("unlocks"),
        },
        "phase3_cost_baseline": {
            "hr_cost": data.get("hrCost"),
            "affected_staff": data.get("affectedStaff"),
            "hrs_lost": data.get("hrsLost"),
            "rework_cost": data.get("reworkCost"),
            "rework_freq": data.get("reworkFreq"),
            "deals_lost": data.get("dealsLost"),
            "deal_value": data.get("dealValue"),
            "penalty_cost": data.get("penaltyCost"),
        },
        "phase4_solution": {
            "solutions_selected": data.get("selectedSolutions"),
        },
        "submitted_at": datetime.utcnow().isoformat(),
        "source_form": "discovery_form_v1",
    }

    # Extract ROI baseline values for top-level columns
    roi_values = {}
    try:
        roi_values["avg_hourly_cost"] = float(data.get("hrCost") or 0) or None
        roi_values["affected_staff_count"] = int(data.get("affectedStaff") or 0) or None
        roi_values["hrs_lost_per_week"] = float(data.get("hrsLost") or 0) or None
        roi_values["rework_cost_per_event"] = float(data.get("reworkCost") or 0) or None
        roi_values["rework_freq"] = data.get("reworkFreq")
        roi_values["deals_lost_per_year"] = int(data.get("dealsLost") or 0) or None
        roi_values["avg_deal_value"] = float(data.get("dealValue") or 0) or None
        roi_values["penalty_cost_per_year"] = float(data.get("penaltyCost") or 0) or None
    except (ValueError, TypeError):
        pass  # Use None for invalid numeric values

    update_payload = {
        "discovery_data": discovery_payload,
        "discovery_completed_at": datetime.utcnow().isoformat(),
        **roi_values,
    }

    # Update the project
    update_url = f"{DIRECTUS_URL}/items/audit_projects/{project_id}"
    resp = requests.patch(update_url, headers=headers, json=update_payload)
    resp.raise_for_status()

    return {"status": "ok", "project_id": project_id, "discovery": "complete"}
```

**Step 3: Test with curl**

Run:
```bash
curl -s -X POST http://localhost:3002/discovery-form \
  -F "project_id=02a6bb31-844a-4e59-80da-c8ac48c39b2a" \
  -F "companyName=Test Discovery Corp" \
  -F "industry=manufacturing" \
  -F "country=UAE" \
  -F "sizeGroup=51-200" \
  -F "hrCost=45" \
  -F "affectedStaff=12" \
  -F "hrsLost=5" \
  -F "reworkCost=300" \
  -F "reworkFreq=Weekly" \
  -F "dealsLost=3" \
  -F "dealValue=25000" \
  -F "penaltyCost=5000" \
  -F "biggestPain=Manual invoice processing" \
  -F "painAreas=Manual reporting,Invoicing/payments" \
  && echo ""
```

Expected: `{"status":"ok","project_id":"02a6bb31-...","discovery":"complete"}`

**Step 4: Verify data in DB**

Run:
```bash
docker exec sme-postgres psql -U sme_admin -d sme_audit -c \
  "SELECT id, discovery_completed_at IS NOT NULL as has_discovery, avg_hourly_cost, affected_staff_count, hrs_lost_per_week FROM audit_projects WHERE id='02a6bb31-844a-4e59-80da-c8ac48c39b2a';"
```

Expected: `t | 45 | 12 | 5` (has_discovery=true, ROI fields populated)

**Step 5: Commit**

```bash
cd /Users/root1/sme-audit-system
git add lead_capture_relay.py
git commit -m "feat(relay): add POST /discovery-form endpoint"
```

---

## PHASE 3: Landing Page — Discovery Form Integration

### Task 5: Build discovery form as Next.js page at `/discovery`

**Objective:** Create `/discovery` route in Next.js that renders the full 4-phase discovery form. Embed it as a modal or separate page triggered by landing page CTA.

**Files:**
- Create: `landing-page/src/app/discovery/page.tsx`
- Modify: `landing-page/src/app/components/Navigation.tsx` (add link)

**Step 1: Create discovery page**

Create `landing-page/src/app/discovery/page.tsx`:
```tsx
'use client'
import { useState } from 'react'

export default function DiscoveryPage() {
  const [phase, setPhase] = useState(0)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [done, setDone] = useState(false)

  const phases = ['Company Profile', 'Pain Discovery', 'Cost Baseline', 'Solution']

  const handleSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    setIsSubmitting(true)
    const fd = new FormData(e.currentTarget)
    try {
      const resp = await fetch('http://localhost:3002/discovery-form', {
        method: 'POST', body: fd,
      })
      if (resp.ok) setDone(true)
    } finally {
      setIsSubmitting(false)
    }
  }

  if (done) return (
    <div className="min-h-screen bg-[var(--bg-primary)] flex items-center justify-center p-6">
      <div className="bg-green-50 border border-green-200 rounded-2xl p-10 text-center max-w-lg">
        <h2 className="text-2xl font-semibold mb-3">Assessment complete!</h2>
        <p className="text-gray-600">Your full audit is being generated. Expect your report within 3 business days.</p>
      </div>
    </div>
  )

  return (
    <div className="min-h-screen bg-[var(--bg-primary)]">
      {/* Progress bar */}
      <div className="h-1 bg-gray-200 fixed top-0 left-0 right-0 z-50">
        <div className="h-full bg-red-500 transition-all"
          style={{ width: `${((phase + 1) / 4) * 100}%` }} />
      </div>

      <div className="max-w-2xl mx-auto p-8 pt-16">
        <p className="text-xs uppercase tracking-widest text-red-600 mb-2">
          Phase {phase + 1} of 4 — {phases[phase]}
        </p>
        <h1 className="text-3xl font-serif mb-6">{phases[phase]}</h1>

        <form onSubmit={handleSubmit} method="POST">

          {phase === 0 && (
            <div className="space-y-5">
              <div>
                <label className="block text-xs uppercase tracking-wide mb-1">Company Name</label>
                <input name="companyName" required className="w-full border rounded-lg px-4 py-3" />
              </div>
              <div>
                <label className="block text-xs uppercase tracking-wide mb-1">Industry</label>
                <select name="industry" required className="w-full border rounded-lg px-4 py-3">
                  <option value="">Select…</option>
                  <option value="oilgas">Oil & Gas / Energy</option>
                  <option value="construction">Construction / Civil Works</option>
                  <option value="manufacturing">Manufacturing / Industrial</option>
                  <option value="logistics">Logistics / Supply Chain</option>
                  <option value="healthcare">Healthcare / Medical</option>
                  <option value="finance">Finance / Professional Services</option>
                  <option value="realestate">Real Estate / Property</option>
                  <option value="other">Other</option>
                </select>
              </div>
              <div>
                <label className="block text-xs uppercase tracking-wide mb-1">Country / Region</label>
                <input name="country" placeholder="UAE, KSA, Kuwait…" className="w-full border rounded-lg px-4 py-3" />
              </div>
              <div>
                <label className="block text-xs uppercase tracking-wide mb-1">Company Size</label>
                <div className="flex gap-3 flex-wrap">
                  {['1-10','11-50','51-200','201-500','500+'].map(s => (
                    <label key={s} className="flex items-center gap-2 cursor-pointer">
                      <input type="radio" name="sizeGroup" value={s} /> {s}
                    </label>
                  ))}
                </div>
              </div>
              <div>
                <label className="block text-xs uppercase tracking-wide mb-1">Annual Revenue</label>
                <div className="flex gap-3 flex-wrap">
                  {['<$1M','$1-5M','$5-20M','$20-100M','$100M+'].map(r => (
                    <label key={r} className="flex items-center gap-2 cursor-pointer">
                      <input type="radio" name="revGroup" value={r} /> {r}
                    </label>
                  ))}
                </div>
              </div>
              <div>
                <label className="block text-xs uppercase tracking-wide mb-1">Main Software / Systems Used Daily</label>
                <textarea name="systems" rows={3} placeholder="Excel, SAP, WhatsApp, Procore…"
                  className="w-full border rounded-lg px-4 py-3" />
              </div>
              <div>
                <label className="block text-xs uppercase tracking-wide mb-1">Avg Fully-Loaded Employee Cost / Hour (USD)</label>
                <input type="number" name="hrCost" placeholder="e.g. 35" className="w-full border rounded-lg px-4 py-3" />
              </div>
              <div>
                <label className="block text-xs uppercase tracking-wide mb-1">Employees Affected by Inefficiencies</label>
                <input type="number" name="affectedStaff" placeholder="e.g. 8" className="w-full border rounded-lg px-4 py-3" />
              </div>
              <div>
                <label className="block text-xs uppercase tracking-wide mb-1">Hours Lost Per Employee / Week to Manual Work</label>
                <input type="number" name="hrsLost" placeholder="e.g. 6" step="0.5" className="w-full border rounded-lg px-4 py-3" />
              </div>
            </div>
          )}

          {phase === 1 && (
            <div className="space-y-5">
              <div>
                <label className="block text-xs uppercase tracking-wide mb-1">Biggest Operational Headache</label>
                <textarea name="biggestPain" rows={3}
                  placeholder="e.g. Site reports take 3 hours to compile manually…"
                  className="w-full border rounded-lg px-4 py-3" />
              </div>
              <div>
                <label className="block text-xs uppercase tracking-wide mb-1">Pain Areas (select all that apply)</label>
                <div className="grid grid-cols-2 gap-2">
                  {['Manual reporting','Staff coordination','Client communication',
                    'Compliance/audits','Invoicing/payments','Data silos',
                    'Procurement','Scheduling/dispatch','Document management',
                    'Cost overruns','Staff turnover','Customer follow-up'].map(p => (
                    <label key={p} className="flex items-center gap-2 cursor-pointer border rounded px-3 py-2">
                      <input type="checkbox" name="painAreas" value={p} /> {p}
                    </label>
                  ))}
                </div>
              </div>
              <div>
                <label className="block text-xs uppercase tracking-wide mb-1">Average Rework / Error Event Cost (USD)</label>
                <input type="number" name="reworkCost" placeholder="e.g. 500" className="w-full border rounded-lg px-4 py-3" />
              </div>
              <div>
                <label className="block text-xs uppercase tracking-wide mb-1">Rework Frequency</label>
                <div className="flex gap-3 flex-wrap">
                  {[['Daily','daily'],['2–3x/week','weekly'],['Weekly','weekly'],['Monthly','monthly']].map(([label,val]) => (
                    <label key={val} className="flex items-center gap-2 cursor-pointer">
                      <input type="radio" name="reworkFreq" value={val} /> {label}
                    </label>
                  ))}
                </div>
              </div>
            </div>
          )}

          {phase === 2 && (
            <div className="space-y-5">
              <p className="text-gray-600 italic">Translate your operational pains into real numbers.</p>
              <div>
                <label className="block text-xs uppercase tracking-wide mb-1">Deals / Contracts Lost or Delayed Per Year</label>
                <input type="number" name="dealsLost" placeholder="e.g. 4" className="w-full border rounded-lg px-4 py-3" />
              </div>
              <div>
                <label className="block text-xs uppercase tracking-wide mb-1">Average Value of One Lost Deal (USD)</label>
                <input type="number" name="dealValue" placeholder="e.g. 25000" className="w-full border rounded-lg px-4 py-3" />
              </div>
              <div>
                <label className="block text-xs uppercase tracking-wide mb-1">Compliance / Penalty Costs Per Year (USD)</label>
                <input type="number" name="penaltyCost" placeholder="e.g. 10000" className="w-full border rounded-lg px-4 py-3" />
              </div>
            </div>
          )}

          {phase === 3 && (
            <div className="space-y-5">
              <div>
                <label className="block text-xs uppercase tracking-wide mb-1">What Would Solving Your #1 Pain Unlock?</label>
                <textarea name="unlocks" rows={3}
                  placeholder="e.g. We could take on 3× more projects without adding headcount…"
                  className="w-full border rounded-lg px-4 py-3" />
              </div>
              <div>
                <label className="block text-xs uppercase tracking-wide mb-1">Any Previous Attempts to Fix This? What Happened?</label>
                <textarea name="prevAttempts" rows={3}
                  placeholder="e.g. We bought an ERP 2 years ago but staff went back to Excel…"
                  className="w-full border rounded-lg px-4 py-3" />
              </div>
            </div>
          )}

          <input type="hidden" name="project_id" id="project_id" value="" />

          <div className="flex gap-4 mt-8">
            {phase > 0 && (
              <button type="button" onClick={() => setPhase(p => p - 1)}
                className="px-6 py-3 border rounded-lg">← Back</button>
            )}
            {phase < 3 ? (
              <button type="button" onClick={() => setPhase(p => p + 1)}
                className="px-8 py-3 bg-red-600 text-white rounded-lg font-medium">
                Next: {phases[phase + 1]} →
              </button>
            ) : (
              <button type="submit" disabled={isSubmitting}
                className="px-8 py-3 bg-green-700 text-white rounded-lg font-medium">
                {isSubmitting ? 'Submitting…' : 'Submit Assessment →'}
              </button>
            )}
          </div>
        </form>
      </div>
    </div>
  )
}
```

**Step 2: Add navigation link in Navigation.tsx**

Add to the nav:
```tsx
<Link href="/discovery" className="text-sm hover:text-red-500 transition">
  Full Assessment →
</Link>
```

**Step 3: Update landing page CTA to redirect to discovery form**

Modify `page.tsx` CTA button:
```tsx
<a href="/discovery" className="btn-primary" style={{ textDecoration: 'none' }}>
  Take the Full Assessment
  <svg width="18" height="18" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2} aria-hidden="true">
    <path strokeLinecap="round" strokeLinejoin="round" d="M17 8l4 4m0 0l-4 4m4-4H3" />
  </svg>
</a>
```

**Step 4: Verify pages compile**

Run:
```bash
cd /Users/root1/sme-audit-system/landing-page && npm run build 2>&1 | tail -20
```

Expected: No errors

**Step 5: Commit**

```bash
git add landing-page/src/app/discovery/
git add landing-page/src/app/components/Navigation.tsx
git add landing-page/src/app/page.tsx
git commit -m "feat(ui): add discovery form as /discovery route with 4-phase wizard"
```

---

## PHASE 4: Coordinator — Skip Intake When Discovery Data Exists

### Task 6: Modify `node_intake` to detect and use discovery data

**Objective:** When `discovery_data` is present in the project, skip the 6 LLM intake questions and generate the intake summary from the stored form data directly. This saves ~45 seconds and $0.30-0.80 in LLM costs per audit.

**Files:**
- Modify: `agent/coordinator.py`

**Step 1: Read the current `node_intake` function**

Run:
```bash
sed -n '397,420p' /Users/root1/sme-audit-system/agent/coordinator.py
```

**Step 2: Replace `node_intake` with discovery-aware version**

```python
def node_intake(state: AuditState) -> AuditState:
    """
    Module 1: Process and summarize client intake data.
    If discovery_form was completed, skip LLM questions and parse stored data.
    """
    project_id = state["project_id"]
    token = get_directus_token()

    # Check if discovery form was completed
    proj_resp = requests.get(
        f"{DIRECTUS_URL}/items/audit_projects/{project_id}",
        headers={"Authorization": f"Bearer {token}"},
        params={"fields": "discovery_data,discovery_completed_at,company_id"}
    ).json()

    proj = proj_resp.get("data", {})
    discovery = proj.get("discovery_data")

    if discovery and proj.get("discovery_completed_at"):
        # Skip LLM — parse stored discovery data directly
        p1 = discovery.get("phase1_company", {})
        p2 = discovery.get("phase2_pain", {})
        p3 = discovery.get("phase3_cost_baseline", {})

        # Build structured summary from discovery data
        intake_summary = f"""Discovery Form Intake (pre-completed):

Company: {p1.get('company_name')} | Industry: {p1.get('industry')} | Country: {p1.get('country')}
Size: {p1.get('size')} | Revenue: {p1.get('revenue')}

Core Business: {p1.get('biz_activity')}
Subcontractor Reliance: {p1.get('subcontractors')}
Documentation Maturity: {p1.get('docs_documented')}
IT Systems: {p1.get('systems')}
Data Storage: {p1.get('data_storage')}
QMS/ISO Status: {p1.get('qms_status')}

Pain Summary:
#1 Pain: {p2.get('biggest_pain')}
Pain Areas: {p2.get('pain_areas')}
Previous Fix Attempts: {p2.get('prev_attempts')}
What Solving Unlocks: {p2.get('unlocks')}

ROI Baseline:
- Avg hourly cost: ${p3.get('hr_cost')} USD
- Affected staff: {p3.get('affected_staff')} employees
- Hours lost/week/employee: {p3.get('hrs_lost')}
- Rework cost/event: ${p3.get('rework_cost')} | Freq: {p3.get('rework_freq')}
- Deals lost/year: {p3.get('deals_lost')} | Avg deal value: ${p3.get('deal_value')}
- Penalty costs/year: ${p3.get('penalty_cost')}

Note: This client completed the full Discovery Form. Intake data pre-populated — Module 1 questions SKIPPED."""
        state["intake_summary"] = intake_summary
        state["tasks_completed"].append("intake")

    else:
        # Fall back to LLM intake questions (original logic)
        company = _get_company(token, project_id)
        questions = [
            ("industry_sector", "What industry is the company in? Be specific about the vertical and sub-vertical."),
            ("current_systems", "What software, tools, and systems does the team use daily?"),
            ("team_size_and_roles", "How many employees does the company have and what are the key roles?"),
            ("primary_bottlenecks", "What are the 3 most significant operational bottlenecks the company faces?"),
            ("current_revenue_and_cost_structure", "What is the approximate annual revenue and key cost drivers?"),
            ("decision_maker_info", "Who is the primary decision-maker for this engagement?"),
        ]

        answers = {}
        for key, question in questions:
            answer = _ask_intake_question(token, project_id, key, question, company)
            answers[key] = answer

        intake_summary = _build_intake_summary(answers, company)
        state["intake_summary"] = intake_summary
        state["tasks_completed"].append("intake")

    return state
```

**Step 3: Add helper function `_build_intake_summary` (keep existing intake logic for fallback)**

Add before `node_intake`:
```python
def _build_intake_summary(answers: dict, company: dict) -> str:
    """Build structured text summary from intake Q&A."""
    return f"""Intake Summary:

Company: {company.get('name', 'Unknown')}
Industry: {answers.get('industry_sector', 'Not specified')}
Employees: {company.get('employee_count_range', 'Not specified')}
Revenue Range: {company.get('monthly_revenue_range', 'Not specified')}

Current Systems: {answers.get('current_systems', 'Not specified')}
Team Structure: {answers.get('team_size_and_roles', 'Not specified')}
Primary Bottlenecks: {answers.get('primary_bottlenecks', 'Not specified')}
Revenue/Cost: {answers.get('current_revenue_and_cost_structure', 'Not specified')}
Decision Maker: {answers.get('decision_maker_info', 'Not specified')}"""
```

**Step 4: Verify the change**

Run:
```bash
cd /Users/root1/sme-audit-system && \
DATABASE_URL="postgresql://sme_admin:sme_secure_password_123@localhost:5432/sme_audit" \
PYTHONPATH=/Users/root1 \
python3 -c "
from agent.coordinator import node_intake
print('node_intake loaded OK')
" 2>&1 | tail -5
```

Expected: `node_intake loaded OK`

**Step 5: Commit**

```bash
git add agent/coordinator.py
git commit -m "feat(coordinator): skip intake Q&A when discovery_form is pre-completed"
```

---

## PHASE 5: Coordinator — Use ROI Baseline in ECHO Scoring

### Task 7: Modify ECHO scoring to use stored ROI values

**Objective:** The `leakage_scoring` prompt should use actual values from `discovery_data` (hrCost × affectedStaff × hrsLost) instead of inferring labour waste from generic assumptions.

**Files:**
- Modify: `agent/coordinator.py` — `ECHO_PROMPT` or leakage_scoring prompt

**Step 1: Find the leakage scoring section**

Run:
```bash
grep -n "leakage\|financial_leakage\|ECHO" /Users/root1/sme-audit-system/agent/coordinator.py | head -20
```

**Step 2: Patch the coordinator to pass ROI values to the leakage prompt**

Find where `leakage_scoring` node is defined and modify the prompt injection to include ROI baseline:

```python
# After: discovery = proj.get("discovery_data")
# Add ROI extraction:
roi_baseline = ""
if discovery:
    p3 = discovery.get("phase3_cost_baseline", {})
    roi_baseline = f"""Pre-calculated ROI Baseline (from Discovery Form):
- Avg hourly employee cost: \${p3.get('hr_cost', 'N/A')}
- Employees affected: {p3.get('affected_staff', 'N/A')}
- Hours lost/week/employee: {p3.get('hrs_lost', 'N/A')}
- Estimated annual labour waste: \${_calc_annual_labour_waste(p3)}
- Rework cost/event: \${p3.get('rework_cost', 'N/A')} ({p3.get('rework_freq', 'N/A')})
- Deals lost/year: {p3.get('deals_lost', 'N/A')} | Avg value: \${p3.get('deal_value', 'N/A')}
- Revenue impact: \${_calc_revenue_impact(p3)}
- Penalty costs: \${p3.get('penalty_cost', 'N/A')}
- TOTAL ESTIMATED ANNUAL COST OF INEFFICIENCY: \${_calc_total_waste(p3)}"""
```

**Step 3: Add calculation helpers (add before node_leakage_scoring)**

```python
def _safe_float(val, default=0.0):
    try:
        return float(val or default)
    except (ValueError, TypeError):
        return default

def _calc_annual_labour_waste(p3: dict) -> float:
    hr_cost = _safe_float(p3.get('hr_cost'))
    staff = _safe_float(p3.get('affected_staff'))
    hrs_wk = _safe_float(p3.get('hrs_lost'))
    return hr_cost * staff * hrs_wk * 52

def _calc_revenue_impact(p3: dict) -> float:
    deals = _safe_float(p3.get('deals_lost'))
    deal_val = _safe_float(p3.get('deal_value'))
    return deals * deal_val

def _calc_total_waste(p3: dict) -> float:
    labour = _calc_annual_labour_waste(p3)
    rework_cost = _safe_float(p3.get('rework_cost'))
    rework_freq_map = {'daily': 260, 'weekly': 52, 'monthly': 12}
    rework_freq = rework_freq_map.get(str(p3.get('rework_freq', '')).lower(), 0)
    rework = rework_cost * rework_freq
    revenue = _calc_revenue_impact(p3)
    penalty = _safe_float(p3.get('penalty_cost'))
    return labour + rework + revenue + penalty
```

**Step 4: Commit**

```bash
git add agent/coordinator.py
git commit -m "feat(coordinator): inject pre-calculated ROI baseline into leakage scoring"
```

---

## PHASE 6: End-to-End Test

### Task 8: Run full E2E with discovery form data

**Objective:** Verify the complete flow: discovery form submission → discovery data stored → coordinator skips intake → full audit runs → DOCX generated.

**Step 1: Submit discovery form via curl**

Run:
```bash
PROJECT_ID="02a6bb31-844a-4e59-80da-c8ac48c39b2a"
curl -s -X POST http://localhost:3002/discovery-form \
  -F "project_id=$PROJECT_ID" \
  -F "companyName=Discovery Form Test Corp" \
  -F "industry=manufacturing" \
  -F "country=UAE" \
  -F "sizeGroup=51-200" \
  -F "bizActivity=Industrial manufacturing and contracting" \
  -F "systems=SAP ERP, Excel, WhatsApp, Procore" \
  -F "qmsGroup=Yes — internal only" \
  -F "hrCost=45" \
  -F "affectedStaff=25" \
  -F "hrsLost=6" \
  -F "reworkCost=800" \
  -F "reworkFreq=Weekly" \
  -F "dealsLost=4" \
  -F "dealValue=30000" \
  -F "penaltyCost=12000" \
  -F "biggestPain=Manual invoice processing — takes 3 hours per week" \
  -F "painAreas=Manual reporting,Invoicing/payments,Data silos" \
  -F "prevAttempts=Bought an ERP 2 years ago but staff reverted to Excel" \
  -F "unlocks=We could reduce invoice processing to 20 minutes and take on 30% more projects"
```

Expected: `{"status":"ok","project_id":"...","discovery":"complete"}`

**Step 2: Verify discovery_data stored**

Run:
```bash
docker exec sme-postgres psql -U sme_admin -d sme_audit -c \
  "SELECT id, discovery_completed_at IS NOT NULL as has_disc, avg_hourly_cost, affected_staff_count, hrs_lost_per_week, deals_lost_per_year FROM audit_projects WHERE id='$PROJECT_ID';"
```

Expected: `t | 45 | 25 | 6 | 4`

**Step 3: Run coordinator with discovery flag**

Run:
```bash
cd /Users/root1/sme-audit-system && \
DIRECTUS_TOKEN=$(cat /tmp/directus_token.txt) \
DATABASE_URL="postgresql://sme_admin:sme_secure_password_123@localhost:5432/sme_audit" \
DEEPSEEK_API_KEY="sk-8a3ae24d67a34cd79ab0f5f40ee74e08" \
LLM_PROVIDER="deepseek" \
PYTHONPATH=/Users/root1:. \
python3 agent/coordinator.py --project-id $PROJECT_ID > /tmp/discovery_coord.log 2>&1 &
echo "PID: $!"
sleep 90
tail -20 /tmp/discovery_coord.log
```

Expected: "SKIPPED" appears in intake section (discovery data detected)

**Step 4: Generate DOCX**

Run:
```bash
cd /Users/root1/sme-audit-system && \
DIRECTUS_TOKEN=$(cat /tmp/directus_token.txt) \
DATABASE_URL="postgresql://sme_admin:sme_secure_password_123@localhost:5432/sme_audit" \
DEEPSEEK_API_KEY="sk-8a3ae24d67a34cd79ab0f5f40ee74e08" \
LLM_PROVIDER="deepseek" \
PYTHONPATH=/Users/root1:. \
python3 reports/generate_report.py --project-id $PROJECT_ID --output /tmp/discovery-report.docx 2>&1 | tail -10
sleep 30
ls -lh /tmp/discovery-report.docx
```

Expected: File exists, > 30KB

**Step 5: Verify report has ROI data**

Run:
```bash
docker exec sme-postgres psql -U sme_admin -d sme_audit -c \
  "SELECT COUNT(*) as opportunities, COUNT(*) FILTER (WHERE estimated_annual_savings > 0) as with_savings FROM opportunities WHERE project_id='$PROJECT_ID';"
```

Expected: opportunities >= 5, all with savings > 0

---

## PHASE 7: Cron Setup (Production Automation)

### Task 9: Set up production cron jobs

**Step 1: Create systemd service for relay**

```ini
# /etc/systemd/system/sme-lead-relay.service
[Unit]
Description=SME Lead Capture Relay
After=network.target

[Service]
Type=simple
User=root
WorkingDirectory=/Users/root1/sme-audit-system
Environment=PYTHONPATH=/Users/root1
Environment=DATABASE_URL=postgresql://sme_admin:sme_secure_password_123@localhost:5432/sme_audit
Environment=DIRECTUS_URL=http://localhost:3020
ExecStart=/usr/local/bin/python3 /Users/root1/sme-audit-system/lead_capture_relay.py
Restart=always

[Install]
WantedBy=multi-user.target
```

**Step 2: Add crontab entries**

```bash
# Add to crontab (crontab -e)
# Process scheduled audits every 15 min
*/15 * * * * cd /Users/root1/sme-audit-system && PYTHONPATH=/Users/root1 DIRECTUS_TOKEN=$(cat /tmp/directus_token.txt) DATABASE_URL="postgresql://sme_admin:sme_secure_password_123@localhost:5432/sme_audit" DEEPSEEK_API_KEY="sk-8a3ae24d67a34cd79ab0f5f40ee74e08" LLM_PROVIDER="deepseek" python3 cron/run_audit_on_leads.py >> /tmp/audit_cron.log 2>&1

# Generate reports every 15 min
*/15 * * * * cd /Users/root1/sme-audit-system && PYTHONPATH=/Users/root1 DIRECTUS_TOKEN=$(cat /tmp/directus_token.txt) DATABASE_URL="postgresql://sme_admin:sme_secure_password_123@localhost:5432/sme_audit" DEEPSEEK_API_KEY="sk-8a3ae24d67a34cd79ab0f5f40ee74e08" LLM_PROVIDER="deepseek" python3 cron/run_report_delivery.py >> /tmp/report_cron.log 2>&1

# Health watchdog every 5 min
*/5 * * * * cd /Users/root1/sme-audit-system && PYTHONPATH=/Users/root1 python3 cron/health_watchdog.py >> /tmp/health.log 2>&1

# Refresh Directus token daily at 6am
0 6 * * * curl -s -X POST http://localhost:3020/auth/login -H "Content-Type: application/json" -d '{"email":"admin@smeaudit.io","password":"SmeAudit2026!"}' | python3 -c "import sys,json; print(json.load(sys.stdin)['data']['access_token'])" > /tmp/directus_token.txt
```

**Step 3: Verify crons register**

Run: `crontab -l`

**Step 4: Commit**

```bash
git add cron/
git commit -m "feat(cron): add production cron jobs for audit, report delivery, health"
```

---

## PHASE 8: Investor Documentation — Update Pitch Materials

### Task 10: Update investor deck with discovery form screenshots

**Objective:** Replace the generic landing page screenshot in the investor deck with the discovery form's ROI calculator panel — proving the audit produces real dollar figures, not generic recommendations.

**Files:**
- Modify: `docs/investor/SME-Audit-Partner-Deck.pptx`
- Modify: `docs/investor/SME-Audit-One-Pager.md`

**Step 1: Capture discovery form ROI panel screenshot**

Navigate to: `foundation/components/forms/consulting_discovery_form.html`
Take screenshot of the "Cost Baseline" phase showing the ROI calculator cards with calculated values.
Save as: `docs/investor/discovery-form-roi-panel.png`

**Step 2: Update one-pager to mention discovery form**

In `SME-Audit-One-Pager.md`, add after the process description:

```markdown
### The Assessment Form — 60 Data Points, Real Numbers

Unlike generic questionnaires, the SME AI Opportunity Audit begins with a structured
60-field discovery form that captures:

- **Labour cost baseline**: hourly cost × affected staff × hours lost
- **Quality cost**: rework event cost × frequency
- **Revenue impact**: deals lost/year × average deal value
- **Compliance exposure**: penalty and SLA breach costs

The form's live ROI calculator shows clients their estimated annual waste
*before* they receive the full audit report — creating immediate buy-in.
```

**Step 3: Update partner deck slide 4 (The Process)**

Replace "Answer 4 questions" copy with:
```
Phase 1: Company Profile    — 16 fields
Phase 2: Pain Discovery    — 24 fields  
Phase 3: Cost Baseline     — 11 fields (live ROI calculator)
Phase 4: Solution          — client preferences

Total: 60+ structured data points
→ Audit coordinator receives full context before a single LLM call
```

**Step 4: Commit**

```bash
git add docs/investor/
git commit -m "docs: update investor materials with discovery form evidence"
```

---

## Summary: Task Order

| # | Task | Time Estimate |
|---|------|--------------|
| 1 | Add `discovery_data` JSONB + `discovery_completed_at` to `audit_projects` | 5 min |
| 2 | Add `country` to `companies` | 3 min |
| 3 | Add 8 ROI baseline columns to `audit_projects` | 5 min |
| 4 | Add `POST /discovery-form` to relay | 15 min |
| 5 | Build `/discovery` Next.js page (4-phase form) | 30 min |
| 6 | Update coordinator `node_intake` to skip when discovery complete | 15 min |
| 7 | Add ROI baseline injection into leakage scoring | 10 min |
| 8 | E2E test — discovery form → audit → DOCX | 15 min |
| 9 | Set up production crons + systemd | 15 min |
| 10 | Update investor pitch materials | 10 min |

**Total: ~2 hours of implementation**

---

## Common Pitfalls

1. **Discovery form redirect loses project_id** — The hidden `project_id` field must be populated from the URL or from localStorage after the initial 4-field form submission. The discovery form needs to know which project to update.

2. **JSONB null handling** — Always check `proj.get("discovery_data") is not None` before accessing nested keys. Use `.get()` with defaults throughout.

3. **`no-cors` fetch** — The Next.js `LeadForm.tsx` uses `mode: 'no-cors'` which swallows the response. Discovery form should use regular `fetch` without `no-cors` so it can show errors.

4. **Phase navigation state loss** — If user refreshes `/discovery`, they lose phase progress. Consider storing phase state in `sessionStorage`.

5. **Directus token expiry** — The daily token refresh cron must run BEFORE the audit cron. Add to crontab in order.

---

## Verification Checklist

- [ ] `discovery_data` JSONB column exists in `audit_projects`
- [ ] `discovery_completed_at` timestamp column exists
- [ ] 8 ROI columns (`avg_hourly_cost`, etc.) exist in `audit_projects`
- [ ] `POST /discovery-form` returns 200 with valid project_id
- [ ] Discovery data visible in Directus admin panel
- [ ] `/discovery` route loads in browser
- [ ] Phase navigation works (0→1→2→3→submit)
- [ ] Coordinator skips intake when `discovery_completed_at IS NOT NULL`
- [ ] Coordinator leakage scoring uses pre-calculated ROI values
- [ ] DOCX generated contains ROI data from discovery form
- [ ] Cron jobs registered and firing
- [ ] Investor deck updated with discovery form evidence
