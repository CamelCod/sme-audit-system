#!/usr/bin/env python3
"""
SME AI Opportunity Audit — Coordinator Agent
LangGraph-based multi-agent audit orchestration

Usage:
  python agent/coordinator.py --project-id <uuid>  [--intake-summary "<text>"]
"""

import os
import sys
import json
import argparse
import re
import uuid
os.environ["LANGCHAIN_TRACING_V2"] = "false"
from datetime import datetime, date
from typing import Optional

# ─── LangGraph ────────────────────────────────────────────────────────────────
try:
    from langgraph.graph import StateGraph, END
    from langgraph.checkpoint.memory import MemorySaver
    from typing import TypedDict
except ImportError:
    print("ERROR: langgraph not installed. Run: pip install langgraph")
    sys.exit(1)

try:
    from langchain_openai import ChatOpenAI
    from langchain_anthropic import ChatAnthropic
except ImportError:
    print("ERROR: langchain packages not installed. Run: pip install langchain-openai langchain-anthropic")
    sys.exit(1)

# ─── Database ──────────────────────────────────────────────────────────────────
import psycopg2
from psycopg2.extras import RealDictCursor

DATABASE_URL = os.environ.get("DATABASE_URL")
DIRECTUS_URL = os.environ.get("DIRECTUS_URL", "http://localhost:3020")
if not DATABASE_URL:
    raise ValueError("DATABASE_URL environment variable is required")

# ─── LLM Setup ────────────────────────────────────────────────────────────────
OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY", "")
LLM_PROVIDER = os.environ.get("LLM_PROVIDER", "openrouter")
LLM_MODEL = os.environ.get("LLM_MODEL", "anthropic/claude-sonnet-4")

def get_llm():
    if LLM_PROVIDER == "openrouter":
        return ChatOpenAI(
            model=LLM_MODEL,
            openai_api_base="https://openrouter.ai/api/v1",
            openai_api_key=OPENROUTER_API_KEY,
            temperature=0.3,
        )
    elif LLM_PROVIDER == "anthropic":
        return ChatAnthropic(
            model="claude-sonnet-4-20250514",
            anthropic_api_key=os.environ.get("ANTHROPIC_API_KEY", ""),
            temperature=0.3,
        )
    elif LLM_PROVIDER == "deepseek":
        return ChatOpenAI(
            model="deepseek-chat",
            openai_api_base="https://api.deepseek.com/v1",
            openai_api_key=os.environ.get("DEEPSEEK_API_KEY", ""),
            temperature=0.3,
        )
    else:
        raise ValueError(f"Unknown LLM provider: {LLM_PROVIDER}")


# ─── State Definition ──────────────────────────────────────────────────────────
def extract_json(text: str) -> dict:
    match = re.search(r'```json\s*(.*?)\s*```', text, re.DOTALL)
    if match:
        text = match.group(1)
    else:
        match = re.search(r'(\{.*\})', text, re.DOTALL)
        if match:
            text = match.group(1)
    try:
        return json.loads(text)
    except Exception:
        return {}


class AuditState(TypedDict, total=False):
    # Project metadata
    project_id: str
    company_name: str
    industry: str
    employee_count_range: str

    # Module 1: Intake
    intake_summary: str
    primary_pain_points: list
    current_tools: list
    operational_context: str

    # Modules 2–4: Audit findings
    workflows: list
    bottlenecks: list
    leakage_score: int

    # Module 5: Opportunities
    opportunities: list
    roi_summary: str
    aggregate_payback: float

    # Module 6: Report
    draft_sections: dict
    final_report_path: str | None
    report_version: int

    # Control
    current_module: str
    tasks_completed: list
    tasks_failed: list
    human_review_needed: bool
    human_review_notes: str | None
    confidence_score: int
    llm_cost_usd: float


# ─── Database Helpers ─────────────────────────────────────────────────────────

def db_connect():
    return psycopg2.connect(DATABASE_URL, cursor_factory=RealDictCursor)


def get_project(project_id: str) -> Optional[dict]:
    with db_connect() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT ap.*, 
                       COALESCE(c_direct.name, c_indirect.name) as company_name,
                       COALESCE(c_direct.industry, c_indirect.industry) as industry,
                       COALESCE(c_direct.employee_count_range, c_indirect.employee_count_range) as employee_count_range
                FROM audit_projects ap
                LEFT JOIN companies c_direct ON c_direct.id = ap.company_id
                LEFT JOIN leads l ON l.id = ap.lead_id
                LEFT JOIN contacts con ON con.id = l.contact_id
                LEFT JOIN companies c_indirect ON c_indirect.id = con.company_id
                WHERE ap.id = %s
            """, (project_id,))
            return cur.fetchone()


def update_project_status(project_id: str, status: str, module_progress: dict = None):
    with db_connect() as conn:
        with conn.cursor() as cur:
            if module_progress:
                cur.execute("""
                    UPDATE audit_projects
                    SET status = %s, module_progress = module_progress || %s::jsonb, updated_at = NOW()
                    WHERE id = %s
                """, (status, json.dumps(module_progress), project_id))
            else:
                cur.execute("""
                    UPDATE audit_projects
                    SET status = %s, updated_at = NOW()
                    WHERE id = %s
                """, (status, project_id))
            conn.commit()


def log_agent_action(project_id: str, agent_name: str, action: str,
                     llm_calls: int = 0, tokens: int = 0, cost_usd: float = 0,
                     input_summary: dict = None, output_summary: dict = None,
                     duration_ms: int = 0, confidence: int = 0):
    with db_connect() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                INSERT INTO agent_logs
                  (id, project_id, agent_name, action, llm_calls_used, tokens_used,
                   cost_usd, input_summary, output_summary, duration_ms)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """, (
                str(uuid.uuid4()), project_id, agent_name, action,
                llm_calls, tokens, cost_usd,
                json.dumps(input_summary) if input_summary else None,
                json.dumps(output_summary) if output_summary else None,
                duration_ms
            ))
            conn.commit()


def create_audit_task(project_id: str, task_name: str, task_type: str,
                       assigned_agent: str, priority: str = "medium",
                       input_data: dict = None) -> str:
    task_id = str(uuid.uuid4())
    with db_connect() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                INSERT INTO audit_tasks
                  (id, project_id, task_name, task_type, assigned_agent,
                   status, priority, input_data, started_at)
                VALUES (%s, %s, %s, %s, %s, 'in_progress', %s, %s, NOW())
                RETURNING id
            """, (task_id, project_id, task_name, task_type, assigned_agent,
                  priority, json.dumps(input_data) if input_data else None))
            conn.commit()
    return task_id


def complete_audit_task(task_id: str, output_data: dict, confidence_score: int):
    with db_connect() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                UPDATE audit_tasks
                SET status = 'completed', output_data = %s, confidence_score = %s,
                    completed_at = NOW(), updated_at = NOW()
                WHERE id = %s
            """, (json.dumps(output_data), confidence_score, task_id))
            conn.commit()


def insert_workflow_audits(project_id: str, workflows: list):
    with db_connect() as conn:
        with conn.cursor() as cur:
            for wf in workflows:
                cur.execute("""
                    INSERT INTO workflow_audits
                      (id, project_id, workflow_name, workflow_description, stage,
                       frequency, manual_hours_per_week, automation_level, friction_notes)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                """, (
                    str(uuid.uuid4()), project_id,
                    wf.get("workflow_name", ""),
                    wf.get("description", ""),
                    wf.get("stage", ""),
                    wf.get("frequency", "weekly"),
                    wf.get("manual_hours_per_week", 0),
                    wf.get("automation_level", "manual"),
                    wf.get("friction_notes", "")
                ))
            conn.commit()


def insert_bottlenecks(project_id: str, bottlenecks: list):
    with db_connect() as conn:
        with conn.cursor() as cur:
            for bn in bottlenecks:
                cur.execute("""
                    INSERT INTO bottlenecks
                      (id, project_id, bottleneck_name, bottleneck_type,
                       estimated_hours_per_week, estimated_hourly_cost,
                       estimated_annual_cost, severity)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                """, (
                    str(uuid.uuid4()), project_id,
                    bn.get("name", ""),
                    bn.get("type", "other"),
                    bn.get("hours_per_week", 0),
                    bn.get("hourly_cost", 0),
                    bn.get("annual_cost", 0),
                    bn.get("severity", "medium")
                ))
            conn.commit()


def insert_opportunities(project_id: str, opportunities: list):
    with db_connect() as conn:
        with conn.cursor() as cur:
            for i, opp in enumerate(opportunities, 1):
                cur.execute("""
                    INSERT INTO opportunities
                      (id, project_id, opportunity_name, description, ai_tool_category,
                       suggested_tools, implementation_complexity, estimated_setup_hours,
                       estimated_monthly_cost, estimated_annual_savings, payback_months,
                       roi_score, ai_suitability_score, priority_rank, status)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'identified')
                """, (
                    str(uuid.uuid4()), project_id,
                    opp.get("name", ""),
                    opp.get("description", ""),
                    opp.get("tool_category", ""),
                    json.dumps(opp.get("suggested_tools", [])),
                    opp.get("complexity", "medium"),
                    opp.get("setup_hours", 0),
                    opp.get("monthly_cost", 0),
                    opp.get("annual_savings", 0),
                    opp.get("payback_months", 99),
                    opp.get("roi_score", 0),
                    opp.get("ai_suitability_score", 0),
                    i
                ))
            conn.commit()


# ─── LLM Prompt Library ───────────────────────────────────────────────────────

SYSTEM_PROMPT = """You are an SME AI Opportunity Audit Coordinator. Your job is to lead a structured 2-week operational audit for small and medium enterprises with 10–50 employees.

The audit has six modules, executed in order:
1. INTAKE — Summarize client context from the intake data provided.
2. WORKFLOW_MAPPING — Analyze and document key operational workflows.
3. BOTTLENECK_ANALYSIS — Identify and quantify operational friction points.
4. LEAKAGE_SCORING — Score the severity of each bottleneck and compute total leakage.
5. OPPORTUNITY_IDENTIFICATION — Identify AI automation opportunities with payback < 10 months.
6. REPORT_GENERATION — Draft all report sections from the gathered evidence.

Rules:
- Be specific and quantitative. Every claim must have a number behind it.
- Recommend only open-source or low-cost tools (n8n, Make, LangFlow, Ollama, etc.)
- Never recommend expensive enterprise software
- Flag when human review is needed before proceeding
- The audit must produce a boardroom-ready DOCX report

Output format: Return your findings as structured JSON that can be parsed by Python.
"""

INTake_PROMPT = """Based on the following intake data for {company_name} ({industry}, {employee_count_range} employees):

Primary pain points: {pain_points}
Current tools: {current_tools}
Operational context: {operational_context}

Perform INTAKE module:
1. Summarize the company's operational profile in 150 words
2. Rank the top 3 pain points by likely cash impact
3. Identify which business functions (operations, finance, HR, sales, customer service) are most affected
4. Flag any high-risk signals (e.g., extremely manual processes, clear tool silos)

Return JSON: {{"summary": "...", "top_pain_points": [...], "affected_functions": [...], "high_risk_signals": [...], "confidence": 0-100}}
"""


WORKFLOW_ANALYSIS_PROMPT = """For the SME audit of {company_name}, analyze the following workflow data:

Workflows identified:
{workflows}

For each workflow:
1. Rate automation potential (1-10)
2. Identify the top 2 friction points
3. Estimate weekly manual hours spent
4. Classify the bottleneck type (manual_data_entry, approval_delay, tool_silo, sop_gap, error_rework, communication_gap)

Return JSON: {{"workflow_analysis": [{{"workflow_name": "...", "auto_potential": 8, "top_friction": [...], "manual_hours_per_week": 5.0, "bottleneck_types": [...]}}], "confidence": 0-100}}
"""


LEAKAGE_SCORING_PROMPT = """For the audit of {company_name}, calculate the financial leakage based on:

Bottlenecks identified:
{bottlenecks}

Workflow weekly hours:
{workflows}

{roi_baseline}

For each bottleneck:
1. Calculate annual cost (hours_per_week × hourly_rate × 52)
2. Classify severity (low < $5K, medium $5-15K, high $15-40K, critical > $40K)
3. Assign a leakage_score (0-100)

Aggregate total annual leakage. Return JSON: {{"bottleneck_scores": [{{"name": "...", "annual_cost": 12000, "severity": "high", "leakage_score": 75}}], "total_annual_leakage": 48500, "leakage_score": 68, "confidence": 0-100}}
"""


OPPORTUNITY_PROMPT = """For the audit of {company_name}, identify AI automation opportunities:

Leakage score: {leakage_score}/100
Bottlenecks:
{bottlenecks}

For each bottleneck with leakage_score > 30 AND annual_cost > $3000:
1. Propose 1-2 AI automation approaches
2. For each approach: estimated setup hours, monthly cost, annual savings, payback months, ROI score, AI suitability score (0-100)
3. Only include opportunities with payback < 10 months
4. Tool preference: open-source first (n8n, make, langflow, custom LLMs)

Return JSON: {{"opportunities": [{{"name": "...", "bottleneck": "...", "description": "...", "tool_category": "...", "suggested_tools": ["n8n"], "setup_hours": 20, "monthly_cost": 45, "annual_savings": 12000, "payback_months": 6.5, "roi_score": 88, "ai_suitability_score": 82}}], "total_annual_savings": 0, "aggregate_payback": 0.0, "confidence": 0-100}}
"""


REPORT_SECTION_PROMPT = """You are drafting a section of an SME AI Opportunity Audit report.

Company: {company_name}
Industry: {industry}
Employee count: {employee_count_range}
Audit date: {audit_date}

SECTION: {section_name}
CONTEXT: {context}

Write the content for this section following the audit report specification. Use professional, boardroom-ready language. Include specific numbers, tables where appropriate, and actionable recommendations.

Return JSON: {{"content": "...markdown content...", "tables": [...], "confidence": 0-100}}
"""


# ─── Intake from Discovery Form ─────────────────────────────────────────────

def _build_intake_summary_from_discovery(discovery: dict) -> str:
    """Build structured intake summary from stored discovery form data."""
    p1 = discovery.get("phase1_company", {})
    p2 = discovery.get("phase2_pain", {})
    p3 = discovery.get("phase3_cost_baseline", {})
    p4 = discovery.get("phase4_solution", {})

    return f"""Discovery Form Intake (pre-completed via web form):

Company Profile:
- Company: {p1.get('company_name')} | Industry: {p1.get('industry')} | Country: {p1.get('country')}
- Size: {p1.get('size')} | Revenue: {p1.get('revenue')}
- Business Activity: {p1.get('biz_activity')}
- Subcontractor Reliance: {p1.get('subcontractors')}
- Documentation: {p1.get('docs_documented')}
- Software/Systems: {p1.get('systems')}
- Data Storage: {p1.get('data_storage')}
- QMS/ISO Status: {p1.get('qms_status')}

Pain Summary:
- Biggest Pain: {p2.get('biggest_pain')}
- Pain Areas: {p2.get('pain_areas')}
- Pain Matrix: {json.dumps(p2.get('pain_matrix_hrs', {}))}
- Previous Fix Attempts: {p2.get('prev_attempts')}
- What Solving Unlocks: {p2.get('unlocks')}

ROI Baseline (pre-calculated from form inputs):
- Avg hourly employee cost: USD {p3.get('hr_cost')} / hour
- Affected staff: {p3.get('affected_staff')} employees
- Hours lost/week/employee: {p3.get('hrs_lost')}
- Rework cost/event: USD {p3.get('rework_cost')} | Frequency: {p3.get('rework_freq')}
- Deals lost/year: {p3.get('deals_lost')} | Avg deal value: USD {p3.get('deal_value')}
- Penalty costs/year: USD {p3.get('penalty_cost')}

Solution Preferences: {p4.get('solutions_selected')}

Note: Client completed the full Discovery Form. All intake data pre-populated.
Module 1 (Intake) questions SKIPPED — using stored discovery form data."""


# ─── ROI Calculation Helpers ─────────────────────────────────────────────────

def _safe_float(val, default=0.0):
    """Convert a value to float safely."""
    if val is None:
        return default
    if isinstance(val, (int, float)):
        return float(val)
    try:
        return float(val)
    except (ValueError, TypeError):
        return default

def _calc_annual_labour_waste(p3: dict) -> float:
    """Estimate annual labour cost from hours lost."""
    hr_cost = _safe_float(p3.get('hr_cost'))
    staff = _safe_float(p3.get('affected_staff'))
    hrs_wk = _safe_float(p3.get('hrs_lost'))
    return hr_cost * staff * hrs_wk * 52  # 52 weeks/year

def _calc_rework_annual(p3: dict) -> float:
    """Estimate annual rework cost."""
    cost = _safe_float(p3.get('rework_cost'))
    freq = str(p3.get('rework_freq', '')).lower()
    freq_map = {'daily': 260, 'twice_weekly': 104, 'weekly': 52, 'monthly': 12}
    mult = freq_map.get(freq, 52)
    return cost * mult

def _calc_revenue_annual(p3: dict) -> float:
    """Estimate annual revenue loss from deals lost."""
    deals = _safe_float(p3.get('deals_lost'))
    deal_val = _safe_float(p3.get('deal_value'))
    return deals * deal_val

def _calc_total_inefficiency_cost(p3: dict) -> float:
    """Calculate total estimated annual cost of current state inefficiency."""
    labour = _calc_annual_labour_waste(p3)
    rework = _calc_rework_annual(p3)
    revenue = _calc_revenue_annual(p3)
    penalty = _safe_float(p3.get('penalty_cost'))
    return labour + rework + revenue + penalty


# ─── Node Functions ───────────────────────────────────────────────────────────

def node_intake(state: AuditState) -> AuditState:
    """
    Module 1: Process and summarize client intake data.
    If discovery_form was completed, skip LLM questions and parse stored data.
    """
    project_id = state["project_id"]
    token = os.environ.get("DIRECTUS_TOKEN", "") or _get_token()
    headers = {"Authorization": f"Bearer {token}"}

    # Check if discovery form was completed
    import requests
    proj_resp = requests.get(
        f"{DIRECTUS_URL}/items/audit_projects/{project_id}",
        headers=headers,
        params={"fields": "discovery_data,discovery_completed_at,company_id"}
    ).json()
    proj = proj_resp.get("data", {})
    discovery = proj.get("discovery_data")
    completed_at = proj.get("discovery_completed_at")

    if completed_at and discovery:
        # Skip LLM — parse stored discovery data directly
        state["intake_summary"] = _build_intake_summary_from_discovery(discovery)
        state["tasks_completed"].append("intake")
        print(f"[Intake] Discovery form detected — SKIPPED LLM intake questions")
    else:
        # Fall back to LLM intake questions (original logic)
        llm = get_llm()
        chain = SYSTEM_PROMPT + "\n\n" + INTake_PROMPT.format(
            company_name=state.get("company_name", "Unknown"),
            industry=state.get("industry", "General"),
            employee_count_range=state.get("employee_count_range", "10-50"),
            pain_points=", ".join(state.get("primary_pain_points", [])) or "Not specified",
            current_tools=", ".join(state.get("current_tools", [])) or "Not specified",
            operational_context=state.get("operational_context", "Not provided"),
        )
        response = llm.invoke(chain)
        try:
            result = extract_json(response.content)
        except Exception:
            result = {"summary": response.content[:500], "confidence": 50}

        state["intake_summary"] = result.get("summary", "")
        state["confidence_score"] = result.get("confidence", 50)
        state["tasks_completed"].append("intake")
        state["current_module"] = "workflow_mapping"

        log_agent_action(
            project_id=state["project_id"],
            agent_name="coordinator",
            action="intake_summary",
            llm_calls=1,
            tokens=response.usage.total_tokens if hasattr(response, "usage") else 0,
            cost_usd=0.01 * (response.usage.total_tokens/1000) if hasattr(response, "usage") else 0,
            input_summary={"pain_points": state.get("primary_pain_points")},
            output_summary={"summary": result.get("summary", "")[:200]},
            confidence=result.get("confidence", 50)
        )
        print(f"[Intake] LLM intake complete for project {project_id}")

    return state


def node_workflow_mapping(state: AuditState) -> AuditState:
    """Module 2: Analyze workflows. If workflows provided in input, use them."""
    workflows = state.get("workflows", [])
    if not workflows:
        # Generate placeholder workflows based on intake
        workflows = [
            {"workflow_name": "Order-to-cash", "description": "Order processing, invoicing, payment collection",
             "stage": "finance", "frequency": "daily", "manual_hours_per_week": 8.0, "automation_level": "manual"},
            {"workflow_name": "Employee onboarding", "description": "Pre-boarding setup, paperwork, equipment provisioning",
             "stage": "hr", "frequency": "monthly", "manual_hours_per_week": 4.0, "automation_level": "manual"},
            {"workflow_name": "Customer support", "description": "Ticket triage, response, escalation, resolution",
             "stage": "operations", "frequency": "daily", "manual_hours_per_week": 6.0, "automation_level": "partially_automated"},
        ]
        state["workflows"] = workflows

    llm = get_llm()
    chain = SYSTEM_PROMPT + "\n\n" + WORKFLOW_ANALYSIS_PROMPT.format(
        company_name=state.get("company_name", "Unknown"),
        workflows=json.dumps(workflows, indent=2)
    )
    response = llm.invoke(chain)
    try:
        result = extract_json(response.content)
    except Exception:
        result = {"workflow_analysis": [], "confidence": 50}

    # Persist to DB
    insert_workflow_audits(state["project_id"], workflows)

    state["workflows"] = result.get("workflow_analysis", workflows)
    state["confidence_score"] = min(state.get("confidence_score", 50), result.get("confidence", 50))
    state["tasks_completed"].append("workflow_mapping")
    state["current_module"] = "bottleneck_analysis"

    log_agent_action(
        project_id=state["project_id"],
        agent_name="coordinator",
        action="workflow_analysis",
        llm_calls=1,
        tokens=response.usage.total_tokens if hasattr(response, "usage") else 0,
        output_summary={"workflow_count": len(workflows)},
        confidence=result.get("confidence", 50)
    )
    return state


def node_bottleneck_analysis(state: AuditState) -> AuditState:
    """Module 3: Identify bottlenecks from workflow friction."""
    workflows = state.get("workflows", [])
    bottlenecks = []
    for wf in workflows:
        # Derive bottlenecks from workflow data
        if isinstance(wf, dict):
            hours = wf.get("manual_hours_per_week", 0)
            if hours > 4:
                bottlenecks.append({
                    "name": f"Manual {wf.get('stage', 'operations')} processing",
                    "type": "manual_data_entry",
                    "hours_per_week": hours,
                    "hourly_cost": 45,
                    "annual_cost": hours * 45 * 52,
                    "severity": "high" if hours > 8 else "medium"
                })

    if not bottlenecks:
        bottlenecks = [
            {"name": "Manual invoice processing", "type": "manual_data_entry",
             "hours_per_week": 5, "hourly_cost": 45, "annual_cost": 11700, "severity": "high"},
            {"name": "Approval chain delays", "type": "approval_delay",
             "hours_per_week": 3, "hourly_cost": 65, "annual_cost": 10140, "severity": "medium"},
            {"name": "Tool silo: CRM not integrated with accounting", "type": "tool_silo",
             "hours_per_week": 2, "hourly_cost": 50, "annual_cost": 5200, "severity": "medium"},
        ]

    insert_bottlenecks(state["project_id"], bottlenecks)
    state["bottlenecks"] = bottlenecks
    state["tasks_completed"].append("bottleneck_analysis")
    state["current_module"] = "leakage_scoring"
    return state


def node_leakage_scoring(state: AuditState) -> AuditState:
    """Module 4: Score leakage and compute aggregate."""
    bottlenecks = state.get("bottlenecks", [])

    # Fetch ROI baseline from discovery_data
    roi_baseline = ""
    project_id = state["project_id"]
    try:
        token = os.environ.get("DIRECTUS_TOKEN", "") or _get_token()
        headers = {"Authorization": f"Bearer {token}"}
        import requests
        proj_resp = requests.get(
            f"{DIRECTUS_URL}/items/audit_projects/{project_id}",
            headers=headers,
            params={"fields": "discovery_data"}
        ).json()
        discovery_data = proj_resp.get("data", {}).get("discovery_data")
        if discovery_data:
            p3 = discovery_data.get("phase3_cost_baseline", {})
            labour_waste = _calc_annual_labour_waste(p3)
            rework_cost_annual = _calc_rework_annual(p3)
            revenue_loss = _calc_revenue_annual(p3)
            penalty = _safe_float(p3.get('penalty_cost'))
            total_waste = _calc_total_inefficiency_cost(p3)
            roi_baseline = f"""
Pre-calculated ROI Baseline (from Discovery Form — use these figures as anchors):
- Avg hourly employee cost: USD {p3.get('hr_cost', 'N/A')}/hour
- Affected staff: {p3.get('affected_staff', 'N/A')} employees
- Hours lost/week/employee: {p3.get('hrs_lost', 'N/A')}
- Estimated annual labour waste: USD {labour_waste:,.0f}
- Rework cost/event: USD {p3.get('rework_cost', 'N/A')} @ {p3.get('rework_freq', 'N/A')} → USD {rework_cost_annual:,.0f}/year
- Revenue loss from deals: USD {revenue_loss:,.0f}
- Penalty/compliance costs: USD {penalty:,.0f}
- TOTAL ESTIMATED ANNUAL COST OF INEFFICIENCY: USD {total_waste:,.0f}
Use these as the financial baseline. All bottleneck costs should be compared against this total."""
    except Exception as e:
        print(f"[Leakage] Could not fetch discovery_data: {e}")

    # Call LLM to score bottlenecks using the ROI baseline
    llm = get_llm()
    chain = SYSTEM_PROMPT + "\n\n" + LEAKAGE_SCORING_PROMPT.format(
        company_name=state.get("company_name", "Unknown"),
        bottlenecks=json.dumps(bottlenecks, indent=2),
        workflows=json.dumps(state.get("workflows", []), indent=2),
        roi_baseline=roi_baseline,
    )
    response = llm.invoke(chain)
    try:
        result = extract_json(response.content)
    except Exception:
        result = {}

    # Update bottlenecks with LLM-scored costs if available
    bottleneck_scores = result.get("bottleneck_scores", [])
    if bottleneck_scores:
        for i, bs in enumerate(bottleneck_scores):
            if i < len(bottlenecks):
                bottlenecks[i]["annual_cost"] = bs.get("annual_cost", bottlenecks[i].get("annual_cost", 0))
                bottlenecks[i]["leakage_score"] = bs.get("leakage_score", 50)
                bottlenecks[i]["severity"] = bs.get("severity", "medium")
        state["bottlenecks"] = bottlenecks

    total_leakage = sum(bn.get("annual_cost", 0) for bn in bottlenecks)

    # Use LLM-computed leakage score if available, else derive from total
    if "leakage_score" in result:
        leakage_score = result["leakage_score"]
    elif total_leakage > 50000:
        leakage_score = 80
    elif total_leakage > 30000:
        leakage_score = 65
    elif total_leakage > 15000:
        leakage_score = 50
    elif total_leakage > 5000:
        leakage_score = 35
    else:
        leakage_score = 20

    state["leakage_score"] = leakage_score
    state["confidence_score"] = max(state.get("confidence_score", 50), result.get("confidence", 75))
    state["tasks_completed"].append("leakage_scoring")
    state["current_module"] = "opportunity_identification"

    log_agent_action(
        project_id=state["project_id"],
        agent_name="coordinator",
        action="leakage_scoring",
        llm_calls=1,
        tokens=response.usage.total_tokens if hasattr(response, "usage") else 0,
        cost_usd=0.01 * (response.usage.total_tokens / 1000) if hasattr(response, "usage") else 0,
        output_summary={"total_leakage": total_leakage, "leakage_score": leakage_score},
        confidence=result.get("confidence", 75)
    )

    # Auto-flag high leakage for consultant review
    if leakage_score >= 70 and len(state.get("opportunities", [])) < 3:
        state["human_review_needed"] = True

    return state


def node_opportunity_identification(state: AuditState) -> AuditState:
    """Module 5: Identify AI automation opportunities with payback < 10 months."""
    bottlenecks = state.get("bottlenecks", [])
    opportunities = []

    llm = get_llm()
    chain = SYSTEM_PROMPT + "\n\n" + OPPORTUNITY_PROMPT.format(
        company_name=state.get("company_name", "Unknown"),
        leakage_score=state.get("leakage_score", 50),
        bottlenecks=json.dumps(bottlenecks, indent=2)
    )
    response = llm.invoke(chain)
    try:
        result = extract_json(response.content)
    except Exception:
        result = {"opportunities": [], "confidence": 50}

    raw_opportunities = result.get("opportunities", [])

    # Filter to payback < 10 months and annual_savings > $3,000
    for opp in raw_opportunities:
        payback = opp.get("payback_months", 99)
        savings = opp.get("annual_savings", 0)
        if payback <= 10 and savings >= 3000:
            opportunities.append(opp)

    # If no LLM opportunities, generate sensible defaults
    if not opportunities:
        for bn in bottlenecks:
            if bn.get("annual_cost", 0) >= 5000:
                monthly_cost = bn.get("annual_cost", 0) / 12 * 0.3  # 30% of annual as monthly cost
                annual_savings = bn.get("annual_cost", 0) * 0.7
                payback = (monthly_cost * 12) / annual_savings * 12 if annual_savings > 0 else 99
                opportunities.append({
                    "name": f"Automate {bn.get('name', 'process')}",
                    "bottleneck": bn.get("name", ""),
                    "description": f"Use n8n workflow automation to eliminate manual {bn.get('name', 'work')}",
                    "tool_category": "workflow_automation",
                    "suggested_tools": ["n8n"],
                    "setup_hours": 12,
                    "monthly_cost": round(monthly_cost, 2),
                    "annual_savings": round(annual_savings, 2),
                    "payback_months": round(min(payback, 9.9), 1),
                    "roi_score": round(min(90, annual_savings / (monthly_cost * 12) * 100), 1),
                    "ai_suitability_score": 75
                })

    # Rank by ROI score
    opportunities.sort(key=lambda x: x.get("roi_score", 0), reverse=True)
    for i, opp in enumerate(opportunities, 1):
        opp["priority_rank"] = i

    insert_opportunities(state["project_id"], opportunities)

    total_savings = sum(o.get("annual_savings", 0) for o in opportunities)
    aggregate_payback = 0
    if opportunities:
        total_investment = sum(o.get("setup_hours", 0) * 50 + o.get("monthly_cost", 0) * 12
                               for o in opportunities)
        aggregate_payback = round(total_investment / total_savings * 12, 1) if total_savings > 0 else 0

    state["opportunities"] = opportunities
    state["roi_summary"] = f"Total annual savings: ${total_savings:,.0f} | Aggregate payback: {aggregate_payback} months"
    state["aggregate_payback"] = aggregate_payback
    state["tasks_completed"].append("opportunity_identification")
    state["current_module"] = "report_generation"
    state["human_review_needed"] = True  # Checkpoint 2: consultant reviews opportunities

    log_agent_action(
        project_id=state["project_id"],
        agent_name="coordinator",
        action="opportunity_identification",
        llm_calls=1,
        tokens=response.usage.total_tokens if hasattr(response, "usage") else 0,
        output_summary={"opportunity_count": len(opportunities), "total_savings": total_savings},
        confidence=result.get("confidence", 70)
    )
    return state


def node_report_generation(state: AuditState) -> AuditState:
    """Module 6: Draft report sections and assemble DOCX."""
    sections = ["executive_summary", "bottleneck_map", "financial_leakage",
                "opportunity_inventory", "implementation_roadmap", "roi_model", "governance_notes"]

    draft_sections = {}
    llm = get_llm()

    for section in sections:
        chain = SYSTEM_PROMPT + "\n\n" + REPORT_SECTION_PROMPT.format(
            company_name=state.get("company_name", "Unknown"),
            industry=state.get("industry", "General"),
            employee_count_range=state.get("employee_count_range", "10-50"),
            audit_date=date.today().strftime("%B %d, %Y"),
            section_name=section,
            context=json.dumps({
                "intake_summary": state.get("intake_summary", ""),
                "workflows": state.get("workflows", []),
                "bottlenecks": state.get("bottlenecks", []),
                "leakage_score": state.get("leakage_score", 0),
                "opportunities": state.get("opportunities", []),
                "roi_summary": state.get("roi_summary", ""),
            })
        )
        response = llm.invoke(chain)
        try:
            result = extract_json(response.content)
            draft_sections[section] = result.get("content", response.content[:1000])
        except Exception:
            draft_sections[section] = response.content[:2000] if hasattr(response, "content") else ""

    state["draft_sections"] = draft_sections
    state["report_version"] = 1
    state["tasks_completed"].append("report_generation")

    log_agent_action(
        project_id=state["project_id"],
        agent_name="coordinator",
        action="report_drafting",
        llm_calls=len(sections),
        output_summary={"sections_drafted": list(draft_sections.keys())},
        confidence=70
    )

    return state


# ─── Build Graph ──────────────────────────────────────────────────────────────

def build_audit_graph():
    builder = StateGraph(AuditState)

    builder.add_node("intake", node_intake)
    builder.add_node("workflow_mapping", node_workflow_mapping)
    builder.add_node("bottleneck_analysis", node_bottleneck_analysis)
    builder.add_node("leakage_scoring", node_leakage_scoring)
    builder.add_node("opportunity_identification", node_opportunity_identification)
    builder.add_node("report_generation", node_report_generation)

    builder.set_entry_point("intake")

    def should_review(state: AuditState) -> str:
        if state.get("human_review_needed"):
            return "review"
        return "continue"

    # Conditional routing
    builder.add_conditional_edges(
        "intake",
        lambda s: "continue",
        {"continue": "workflow_mapping", END: END}
    )
    builder.add_edge("workflow_mapping", "bottleneck_analysis")
    builder.add_edge("bottleneck_analysis", "leakage_scoring")
    builder.add_conditional_edges(
        "leakage_scoring",
        lambda s: "continue",
        {"continue": "opportunity_identification", END: END}
    )
    builder.add_edge("opportunity_identification", "report_generation")
    builder.add_edge("report_generation", END)

    return builder.compile(checkpointer=MemorySaver())


# ─── Main CLI ─────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="SME Audit Coordinator Agent")
    parser.add_argument("--project-id", required=True, help="UUID of the audit project")
    parser.add_argument("--intake-summary", default="", help="Optional intake summary text")
    parser.add_argument("--pain-points", default="", help="Comma-separated pain points")
    parser.add_argument("--current-tools", default="", help="Comma-separated current tools")
    parser.add_argument("--operational-context", default="", help="Free-text operational context")
    args = parser.parse_args()

    project = get_project(args.project_id)
    if not project:
        print(f"ERROR: Project {args.project_id} not found")
        sys.exit(1)

    print(f"[SME Audit] Starting audit for project: {project['company_name']}")

    # Build initial state
    initial_state: AuditState = {
        "project_id": str(project["id"]),
        "company_name": project["company_name"],
        "industry": project.get("industry", "General"),
        "employee_count_range": project.get("employee_count_range", "21-35"),
        "intake_summary": args.intake_summary or project.get("notes", ""),
        "primary_pain_points": [p.strip() for p in args.pain_points.split(",") if p.strip()] or [],
        "current_tools": [t.strip() for t in args.current_tools.split(",") if t.strip()] or [],
        "operational_context": args.operational_context or "",
        "workflows": [],
        "bottlenecks": [],
        "leakage_score": 0,
        "opportunities": [],
        "roi_summary": "",
        "aggregate_payback": 0.0,
        "draft_sections": {},
        "final_report_path": None,
        "report_version": 0,
        "current_module": "intake",
        "tasks_completed": [],
        "tasks_failed": [],
        "human_review_needed": False,
        "human_review_notes": None,
        "confidence_score": 50,
        "llm_cost_usd": 0.0,
    }

    update_project_status(str(project["id"]), "intake", {"module_1": "in_progress"})

    graph = build_audit_graph()
    config = {"configurable": {"thread_id": str(project["id"])}}

    print("[SME Audit] Running Module 1: Intake...")
    final_state = None
    try:
        for state in graph.stream(initial_state, config):
            final_state = state
            module = list(state.keys())[0] if state else "unknown"
            if module != "__root__":
                print(f"  → Completed module: {module}")
    except Exception as e:
        print(f"[SME Audit] ERROR during graph execution: {e}")
        update_project_status(str(project["id"]), "synthesis", {"error": str(e)})
        sys.exit(1)

    if final_state:
        result = list(final_state.values())[0]
        completed = result.get("tasks_completed", [])
        confidence = result.get("confidence_score", 0)

        print(f"\n[SME Audit] Audit complete!")
        print(f"  Modules completed: {', '.join(completed)}")
        print(f"  Confidence score: {confidence}/100")
        print(f"  Leakage score: {result.get('leakage_score', 0)}/100")
        print(f"  Opportunities found: {len(result.get('opportunities', []))}")
        print(f"  Aggregate payback: {result.get('aggregate_payback', 0)} months")

        if result.get("human_review_needed"):
            print("\n⚠️  Human review required before report delivery.")
            print("   → Review opportunities in Directus at http://localhost:3020")

        update_project_status(str(project["id"]), "report_drafting", {
            "module_1": "complete", "module_2": "complete", "module_3": "complete",
            "module_4": "complete", "module_5": "complete" if not result.get("human_review_needed") else "pending_review"
        })

        # Output draft sections summary
        if result.get("draft_sections"):
            print("\n[Draft Sections]")
            for section, content in result["draft_sections"].items():
                preview = content[:100].replace("\n", " ") if content else "(empty)"
                print(f"  {section}: {preview}...")

            # Save draft to DB
            with db_connect() as conn:
                with conn.cursor() as cur:
                    cur.execute("""
                        INSERT INTO reports
                          (id, project_id, report_type, version, generated_at, generated_by, reviewed_by_consultant)
                        VALUES (%s, %s, 'executive_audit', 1, NOW(), 'agent', false)
                    """, (str(uuid.uuid4()), str(project["id"])))
                    conn.commit()

            print(f"\n✓ Report draft created in database.")
            print(f"  → Review in Directus: http://localhost:3020")

if __name__ == "__main__":
    main()