#!/usr/bin/env python3
"""
Lead Capture Relay — refactored to use foundation.components.
Imports canonical implementations from foundation/ instead of duplicating them.
Bypasses n8n webhook node bug (n8n 2.22.5) — n8n handles follow-up sequences.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "foundation"))

from fastapi import FastAPI, Request, HTTPException
import uvicorn
from datetime import datetime, timedelta

from foundation.components.directus import DirectusClient, DirectusError
from foundation.components.email   import send_confirmation_email

app = FastAPI(title="SME Audit Lead Capture Relay")

# Init foundation client — reads DIRECTUS_TOKEN from env
dc = DirectusClient()
EMAIL_BACKEND = os.environ.get("EMAIL_BACKEND", "auto")


# ── Lead Capture ────────────────────────────────────────────────────────────

@app.post("/lead")
async def capture_lead(request: Request):
    """
    Primary lead capture endpoint.
    Form POST from landing page -> Directus (via foundation) + email confirmation.
    Replaces the n8n webhook (n8n has a node bug in v2.22.5).
    """
    form  = await request.form()
    data  = {k: v for k, v in form.items()}

    full_name    = (data.get("full_name") or data.get("name") or "").strip()
    work_email   = (data.get("work_email") or data.get("email") or "").strip()
    company_name = (data.get("company_name") or data.get("company") or "").strip()
    employee_count = (data.get("employee_count") or "").strip()
    utm_source   = data.get("utm_source", "linkedin")
    utm_campaign = data.get("utm_campaign", "")
    utm_content  = data.get("utm_content", "")

    if not full_name or not work_email or not company_name:
        raise HTTPException(400, "full_name, work_email, company_name required")

    print(f"[Lead] {full_name} | {work_email} | {company_name} | {employee_count}")

    # 1. Upsert company (found by name, or create new)
    company_rec = dc.upsert("companies", {
        "name": company_name,
        "employee_count_range": employee_count,
    }, match={"name": {"op": "eq", "value": company_name}})
    company_id = company_rec.get("data", {}).get("id") if company_rec else None
    print(f"  -> company_id={company_id}")

    # 2. Upsert contact (found by email, or create new)
    contact_rec = dc.upsert("contacts", {
        "full_name":  full_name,
        "work_email": work_email,
        "role_type":   "client",
        "company_id":  company_id,
    }, match={"work_email": {"op": "eq", "value": work_email}})
    contact_id = contact_rec.get("data", {}).get("id") if contact_rec else None
    print(f"  -> contact_id={contact_id}")

    # 3. Create lead with UTM attribution
    lead = {}
    if contact_id:
        lead = dc.create("leads", {
            "contact_id":     contact_id,
            "source":         utm_source,
            "pipeline_stage": "qualified",
            "utm_source":     utm_source,
            "utm_campaign":   utm_campaign,
            "utm_content":    utm_content,
        })
    lead_id = lead.get("data", {}).get("id") if lead else None
    print(f"  -> lead_id={lead_id}")

    # 4. Create audit project (14-day target)
    target_date = (datetime.now() + timedelta(days=14)).strftime("%Y-%m-%d")
    project_id  = None
    if contact_id and lead_id and company_id:
        proj = dc.create("audit_projects", {
            "contact_id":             contact_id,
            "lead_id":                lead_id,
            "company_id":             company_id,
            "status":                 "scheduled",
            "target_completion_date": target_date,
        })
        project_id = proj.get("data", {}).get("id") if proj else None
        print(f"  -> project_id={project_id}")

    # 4. Send confirmation email via foundation email component
    email_ok = send_confirmation_email(work_email, full_name, company_name, backend=EMAIL_BACKEND)
    print(f"  -> email_sent={email_ok}")

    return {
        "status":     "ok",
        "contact_id": contact_id,
        "lead_id":    lead_id,
        "email_sent": email_ok,
    }


# ── Secondary Intake Form ────────────────────────────────────────────────────

@app.post("/qualification")
async def qualification_form(request: Request):
    """
    Secondary intake form endpoint.
    OpnForm POSTs here on form submission.
    - Writes raw submission to Directus
    - Updates audit_projects pipeline_stage to 'intake'
    - Updates leads pipeline_stage to 'intake_complete'
    """
    form = await request.form()
    data = {k: v for k, v in form.items()}

    def _v(val):
        return val.strip() if isinstance(val, str) else ""

    company_id  = _v(data.get("company_id", ""))
    email          = _v(data.get("email", "")) or _v(data.get("work_email", ""))
    manual_hours   = _v(data.get("manual_hours", ""))
    tools_list     = _v(data.get("tools", "")) or _v(data.get("tools_list", ""))
    team_size      = _v(data.get("team_size", ""))
    top_bottleneck = _v(data.get("top_bottleneck", ""))
    monthly_volume = _v(data.get("monthly_volume", ""))
    project_id     = _v(data.get("project_id", ""))
    lead_id        = _v(data.get("lead_id", ""))

    known = {"email", "work_email", "manual_hours", "tools", "tools_list",
             "team_size", "top_bottleneck", "monthly_volume", "project_id", "lead_id"}

    def _cv(v):
        if hasattr(v, "filename"):
            return v.filename or "file uploaded"
        return str(v) if v else ""

    custom = {k: _cv(v) for k, v in data.items() if k not in known and not k.startswith("_")}

    print(f"[Qualification] email={email} project={project_id} lead={lead_id}")

    # Resolve project_id if only lead_id provided
    if not project_id and lead_id:
        projects = dc.query("audit_projects", {"lead_id": {"op": "eq", "value": lead_id}}, fields="id,company_id")
        if projects:
            project_id = projects[0].get("id", "")
            company_id = projects[0].get("company_id")

    # 1. Write form submission
    submission = dc.create("form_submissions", {
        "form_name": "qualification",
        "submission_data": {
            "manual_hours_per_week": manual_hours,
            "tools_list":           tools_list,
            "team_size":            team_size,
            "top_bottleneck":        top_bottleneck,
            "monthly_volume":       monthly_volume,
            "custom_responses":     custom,
        },
        "lead_id":     lead_id,
        "company_id":  company_id if company_id else None,
    })
    sub_id = submission.get("data", {}).get("id") if submission else None
    print(f"  -> form_submission_id={sub_id}")

    # 2. Update audit_projects status
    if project_id:
        dc.update("audit_projects", project_id, {"status": "intake"})
        print(f"  -> audit_project {project_id} status=intake")

    # 3. Update lead stage
    if lead_id:
        dc.update("leads", lead_id, {"pipeline_stage": "intake_complete"})
        print(f"  -> lead {lead_id} pipeline_stage=intake_complete")

    return {"status": "ok", "form_submission_id": sub_id}


# ── Discovery Form (4-Phase) ────────────────────────────────────────────────

@app.post("/discovery-form")
async def discovery_form(request: Request):
    """
    Receives full 4-phase discovery form payload.
    Stores ROI data in PostgreSQL columns + full payload in discovery_data JSONB.
    Marks discovery_completed_at on the project.
    """
    form_data = await request.form()
    data = {k: v for k, v in form_data.items()}

    project_id = data.get("project_id") or data.get("lead_id")
    if not project_id:
        return {"status": "error", "message": "project_id required"}

    print(f"[Discovery Form] project_id={project_id}")

    # Build structured discovery_data JSON
    discovery_payload = {
        "phase1_company": {
            "company_name":   data.get("companyName"),
            "industry":       data.get("industry"),
            "country":        data.get("country"),
            "size":           data.get("sizeGroup"),
            "revenue":        data.get("revGroup"),
            "biz_activity":   data.get("bizActivity"),
            "subcontractors": data.get("subGroup"),
            "docs_documented": data.get("docGroup"),
            "systems":        data.get("systems"),
            "data_storage":   data.get("dataGroup"),
            "qms_status":     data.get("qmsGroup"),
            "it_contact":     data.get("itContact"),
        },
        "phase2_pain": {
            "biggest_pain":      data.get("biggestPain"),
            "pain_areas":        data.get("painAreas"),
            "pain_matrix_hrs": {
                "manual_entry_hrs":    data.get("h1"),
                "manual_entry_impact": data.get("s1"),
                "rework_hrs":          data.get("h2"),
                "rework_impact":       data.get("s2"),
                "delays_hrs":          data.get("h3"),
                "delays_impact":       data.get("s3"),
                "compliance_hrs":      data.get("h4"),
                "compliance_impact":   data.get("s4"),
                "cost_tracking_hrs":   data.get("h5"),
                "cost_tracking_impact": data.get("s5"),
                "scheduling_hrs":      data.get("h6"),
                "scheduling_impact":   data.get("s6"),
            },
            "prev_attempts": data.get("prevAttempts"),
            "unlocks":       data.get("unlocks"),
        },
        "phase3_cost_baseline": {
            "hr_cost":       data.get("hrCost"),
            "affected_staff": data.get("affectedStaff"),
            "hrs_lost":      data.get("hrsLost"),
            "rework_cost":   data.get("reworkCost"),
            "rework_freq":   data.get("reworkFreq"),
            "deals_lost":    data.get("dealsLost"),
            "deal_value":    data.get("dealValue"),
            "penalty_cost":  data.get("penaltyCost"),
        },
        "phase4_solution": {
            "solutions_selected": data.get("selectedSolutions"),
        },
        "submitted_at": datetime.utcnow().isoformat(),
        "source_form":   "discovery_form_v1",
    }

    # Build 8 ROI top-level column values
    roi_values = {}
    for col, form_key in [
        ("avg_hourly_cost",      "hrCost"),
        ("affected_staff_count", "affectedStaff"),
        ("hrs_lost_per_week",    "hrsLost"),
        ("rework_cost_per_event","reworkCost"),
        ("rework_freq",          "reworkFreq"),
        ("deals_lost_per_year",  "dealsLost"),
        ("avg_deal_value",       "dealValue"),
        ("penalty_cost_per_year","penaltyCost"),
    ]:
        val = data.get(form_key)
        if val is not None and val != "":
            try:
                roi_values[col] = float(val) if '.' in str(val) else int(val)
            except (ValueError, TypeError):
                roi_values[col] = None
        else:
            roi_values[col] = None

    update_payload = {
        "discovery_data":         discovery_payload,
        "discovery_completed_at": datetime.utcnow().isoformat(),
        **roi_values,
    }

    # Update project in Directus
    dc.update("audit_projects", project_id, update_payload)
    print(f"  -> Directus update for project {project_id}")

    return {"status": "ok", "project_id": project_id, "discovery": "complete"}


# ── Health ───────────────────────────────────────────────────────────────────

@app.get("/health")
async def health():
    return {"status": "ok", "service": "lead-capture-relay", "foundation": "loaded"}


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=3002, log_level="error")
