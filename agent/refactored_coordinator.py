#!/usr/bin/env python3
"""
SME AI Opportunity Audit — Refactored Coordinator
LangGraph-based 13-agent multi-agent audit orchestration.

Built on:
  - foundation/components/llm      — canonical LLM factory (OpenRouter/Ollama/DeepSeek)
  - foundation/components/workflow  — LangGraph workflow primitives
  - foundation/components/heart     — ECHO/DARWIN self-improvement heartbeat

13-Stage Agent Pipeline:
  Stage 1:  INTAKE AGENTS (3 sub-agents)
    1a. Company Profile Agent
    1b. Pain Point Ranker Agent
    1c. High-Risk Signal Detector Agent
  Stage 2:  WORKFLOW ANALYSIS AGENTS (3 sub-agents)
    2a. Workflow Mapper Agent
    2b. Friction Point Extractor Agent
    2c. Automation Potential Scorer Agent
  Stage 3:  LEAKAGE ANALYSIS AGENTS (2 sub-agents)
    3a. Bottleneck Severity Classifier Agent
    3b. Financial Leakage Quantifier Agent
  Stage 4:  OPPORTUNITY AGENTS (3 sub-agents)
    4a. Opportunity Scout Agent
    4b. ROI Viability Filter Agent
    4c. Priority Ranker Agent
  Stage 5:  REPORT AGENTS (2 sub-agents)
    5a. Section Drafting Agent
    5b. Quality Review Agent

ECHO: Every completed agent writes a heart-beat record for DARWIN to consume.
DARWIN: Pre-flight self-improvement pass — reads recent agent failures and
        biases the next run's system prompt away from failure modes.

Usage:
  python agent/refactored_coordinator.py --project-id <uuid> [--intake-summary "..."]
"""

import os
import sys
import json
import argparse
import re
import uuid
import time
os.environ["LANGCHAIN_TRACING_V2"] = "false"

from datetime import datetime, date
from typing import Optional, Literal

# ─── Foundation Components ───────────────────────────────────────────────────
# These stubs represent the expected interface; in production they resolve to
# the real foundation implementation at:
#   /Users/root1/foundation/components/workflow/__init__.py
#   /Users/root1/foundation/components/heart/__init__.py
FOUNDATION_WORKFLOW_AVAILABLE = False
FOUNDATION_HEART_AVAILABLE    = False

try:
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "foundation"))
    from foundation.components.llm import chat as llm_chat, available_models
    from foundation.components.llm import (
        LLMClient,
        chat,
        embed,
        available_models,
    )
    FOUNDATION_LLM_AVAILABLE = True
except ImportError:
    FOUNDATION_LLM_AVAILABLE = False
    # Fallback to direct OpenRouter/Ollama
    def llm_chat(messages, backend="openrouter", model="deepseek/deepseek-chat-v3", **kwargs):
        import httpx
        api_key = os.environ.get("OPENROUTER_API_KEY", "")
        system_prompt = messages[0]["content"] if messages and messages[0].get("role") == "system" else ""
        msgs = messages[1:] if messages and messages[0].get("role") == "system" else messages
        payload = {
            "model": model,
            "messages": [{"role": "system", "content": system_prompt}] + msgs,
            "stream": False,
        }
        for k in ("temperature", "top_p", "max_tokens"):
            if k in kwargs:
                payload[k] = kwargs[k]
        with httpx.Client(timeout=120.0) as client:
            resp = client.post(
                "https://openrouter.ai/api/v1/chat/completions",
                json=payload,
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json",
                         "HTTP-Referer": "https://foundation.local", "X-Title": "SME Audit System"},
            )
            resp.raise_for_status()
            return resp.json()["choices"][0]["message"]["content"]

try:
    from foundation.components.workflow import (
        StateGraph,
        END,
        MemorySaver,
        WorkflowBuilder,
        AgentNode,
    )
    FOUNDATION_WORKFLOW_AVAILABLE = True
except ImportError:
    FOUNDATION_WORKFLOW_AVAILABLE = False

try:
    from foundation.components.heart import (
        ECHO,
        DARWIN,
        HeartBeat,
        SelfImprovementLoop,
    )
    FOUNDATION_HEART_AVAILABLE = True
except ImportError:
    FOUNDATION_HEART_AVAILABLE = False

# ─── LangGraph fallback ───────────────────────────────────────────────────────
try:
    from langgraph.graph import StateGraph, END
    from langgraph.checkpoint.memory import MemorySaver
    from typing import TypedDict
except ImportError:
    print("ERROR: langgraph not installed. Run: pip install langgraph")
    sys.exit(1)

# ─── Database ──────────────────────────────────────────────────────────────────
import psycopg2
from psycopg2.extras import RealDictCursor

DATABASE_URL = os.environ.get("DATABASE_URL")
if not DATABASE_URL:
    raise ValueError("DATABASE_URL environment variable is required")

# ─── LLM Setup ────────────────────────────────────────────────────────────────
# Primary analysis: DeepSeek for large company context
# Fast queries: Claude for structured tool-calling-like responses
DEEPSEEK_MODEL = os.environ.get("DEEPSEEK_MODEL", "deepseek/deepseek-chat-v3")
ANTHROPIC_MODEL = os.environ.get("ANTHROPIC_MODEL", "anthropic/claude-sonnet-4-20250514")

def get_llm(backend: Literal["openrouter", "ollama"] = "openrouter",
            model: str = "") -> LLMClient:
    """Return a foundation LLMClient for the given backend/model."""
    if not FOUNDATION_LLM_AVAILABLE:
        return lambda msgs, **kw: llm_chat(msgs, backend=backend, model=model or DEEPSEEK_MODEL, **kw)
    return lambda msgs, **kw: chat(msgs, backend=backend, model=model or DEEPSEEK_MODEL, **kw)


# ─── State Definition ────────────────────────────────────────────────────────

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

    # ── Stage 1: Intake (3 agents) ──────────────────────────────────────────
    company_profile: dict          # Agent 1a output
    pain_point_ranking: list       # Agent 1b output
    high_risk_signals: list        # Agent 1c output
    intake_summary: str            # Synthesized summary
    primary_pain_points: list
    current_tools: list
    operational_context: str

    # ── Stage 2: Workflow Analysis (3 agents) ───────────────────────────────
    workflows: list                # Agent 2a output
    friction_points: list          # Agent 2b output
    automation_potential: dict      # Agent 2c output

    # ── Stage 3: Leakage Analysis (2 agents) ─────────────────────────────────
    bottlenecks: list              # Agent 3a output
    leakage_score: int             # Agent 3b output
    financial_leakage: dict        # Agent 3b detailed output

    # ── Stage 4: Opportunity Identification (3 agents) ─────────────────────
    raw_opportunities: list         # Agent 4a output (before filtering)
    opportunities: list             # Agent 4b (filtered, viable)
    priority_ranking: list          # Agent 4c output
    roi_summary: str
    aggregate_payback: float

    # ── Stage 5: Report (2 agents) ──────────────────────────────────────────
    draft_sections: dict           # Agent 5a output
    quality_score: float           # Agent 5b output
    final_report_path: str | None
    report_version: int

    # ── Control & Self-Improvement ─────────────────────────────────────────
    current_stage: str             # "stage_1" ... "stage_5"
    completed_agents: list         # e.g. ["agent_1a", "agent_3b", ...]
    failed_agents: list
    human_review_needed: bool
    human_review_notes: str | None
    confidence_score: int
    llm_cost_usd: float

    # ── ECHO/DARWIN heart-beat state ───────────────────────────────────────
    darwin_bias: str               # Injected system prompt bias from DARWIN
    echo_log: list[dict]           # Heart-beat log for this audit run


# ─── Database Helpers ─────────────────────────────────────────────────────────

def db_connect():
    return psycopg2.connect(DATABASE_URL, cursor_factory=RealDictCursor)


def get_project(project_id: str) -> Optional[dict]:
    with db_connect() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT ap.*, c.name as company_name, c.industry,
                       c.employee_count_range
                FROM audit_projects ap
                JOIN companies c ON c.id = ap.company_id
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
                      duration_ms: int = 0, confidence: int = 0,
                      stage: str = ""):
    """Extended log_agent_action with stage tracking for DARWIN analysis."""
    with db_connect() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                INSERT INTO agent_logs
                  (id, project_id, agent_name, action, llm_calls_used, tokens_used,
                   cost_usd, input_summary, output_summary, duration_ms, created_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW())
            """, (
                str(uuid.uuid4()), project_id, agent_name, action,
                llm_calls, tokens, cost_usd,
                json.dumps(input_summary) if input_summary else None,
                json.dumps(output_summary) if output_summary else None,
                duration_ms
            ))
            conn.commit()

    # ── ECHO heart-beat ─────────────────────────────────────────────────────
    if FOUNDATION_HEART_AVAILABLE and stage:
        try:
            hb = HeartBeat(
                agent_id=agent_name,
                project_id=project_id,
                stage=stage,
                confidence=confidence,
                tokens_used=tokens,
                cost_usd=cost_usd,
                action=action,
                output_hash=str(hash(json.dumps(output_summary, sort_keys=True))) if output_summary else "",
            )
            # ECHO.write(hb)  # Persisted for DARWIN to read
        except Exception:
            pass  # Non-fatal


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
                    <boltmarker_insert>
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


# ─── ECHO / DARWIN Self-Improvement ──────────────────────────────────────────

def darwin_load_bias(project_id: str, company_name: str = "") -> str:
    """
    DARWIN reads recent agent failure patterns from agent_logs and composes
    a system-prompt bias string injected into every subsequent LLM call.
    This biases the model away from failure modes observed in previous audits.
    """
    if not FOUNDATION_HEART_AVAILABLE:
        return ""

    try:
        # Query last 5 agent failures for this company (or any company as fallback)
        with db_connect() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT agent_name, action, error_message, output_summary
                    FROM agent_logs
                    WHERE project_id = %s
                      AND output_summary IS NULL
                    ORDER BY created_at DESC
                    LIMIT 5
                """, (project_id,))
                failures = cur.fetchall()

        if not failures:
            return ""

        bias_lines = [
            "\n[Self-Improvement — DARWIN Bias]",
            "Review the following failure patterns from recent runs and avoid repeating them:",
        ]
        for f in failures:
            if f.get("error_message"):
                bias_lines.append(f"  - {f['agent_name']}/{f['action']}: {f['error_message'][:100]}")
        bias_lines.append("[End DARWIN Bias]\n")
        return "\n".join(bias_lines)
    except Exception:
        return ""


# ─── System Prompts (one per agent in the 13-agent pipeline) ──────────────────

BASE_SYSTEM_PROMPT = """You are an SME AI Opportunity Audit Agent operating in a 13-agent pipeline.
Each agent is specialized, stateless, and returns structured JSON.

The audit company: {company_name} ({industry}, {employee_count_range} employees).

Return JSON only — no prose outside the JSON block.
""" + "{darwin_bias}"  # DARWIN bias injected at runtime

AGENT_1A_PROMPT = """Company Profile Agent (1a/13)
Analyze the intake data and produce a structured company operational profile.

Company: {company_name}
Industry: {industry}
Employee count: {employee_count_range}
Intake summary: {intake_summary}
Current tools: {current_tools}
Operational context: {operational_context}

Tasks:
1. Summarize the company's operational profile in 150 words
2. Identify which business functions are most affected (operations, finance, HR, sales, customer service)
3. Estimate the company's digital maturity (1=very manual, 10=highly automated)
4. Flag any structural risks (tool silos, key-person dependencies, compliance exposure)

Return JSON: {{"profile_summary": "...", "affected_functions": [...], "digital_maturity_score": 0-10, "structural_risks": [...], "confidence": 0-100}}"""

AGENT_1B_PROMPT = """Pain Point Ranker Agent (1b/13)
Rank the top operational pain points by likely cash impact.

Company: {company_name}
Pain points stated: {pain_points}
Current tools in use: {current_tools}

For each stated pain point:
1. Rate cash impact severity (low < $5K/yr, medium $5-15K, high $15-40K, critical > $40K)
2. Identify which workflow stage it belongs to
3. Estimate weekly hours lost
4. Classify the bottleneck type

Return JSON: {{"ranked_pain_points": [{{"pain_point": "...", "cash_impact": "high", "workflow_stage": "...", "hours_lost_per_week": 0.0, "bottleneck_type": "..."}}], "confidence": 0-100}}"""

AGENT_1C_PROMPT = """High-Risk Signal Detector Agent (1c/13)
Scan intake data for high-risk signals that require human review or special handling.

Company: {company_name}
Pain points: {pain_points}
Operational context: {operational_context}

High-risk signals include:
- Regulatory/compliance exposure (GDPR, SOX, HIPAA, industry-specific)
- Key-person dependencies (single person handles critical workflow)
- Tool silos (critical systems that don't communicate)
- Extremely manual processes (> 20 hrs/week manual entry)
- Financial distress indicators
- Customer data security concerns

Return JSON: {{"risk_signals": [{{"signal": "...", "severity": "critical|high|medium|low", "description": "...", "requires_human_review": true|false}}], "overall_risk_score": 0-100, "confidence": 0-100}}"""

AGENT_2A_PROMPT = """Workflow Mapper Agent (2a/13)
Given recent business context, identify and document the key operational workflows.

Company: {company_name}
Industry: {industry}
Affected functions: {affected_functions}
Known tools: {current_tools}

Identify 4–8 core workflows across these areas:
- Lead-to-cash (sales, invoicing, collections)
- Order-to-cash / fulfillment
- Employee lifecycle (hiring, onboarding, payroll, offboarding)
- Customer support
- Reporting & BI
- Compliance & documentation

For each workflow:
1. Name and 1-sentence description
2. Primary business function
3. Frequency (daily, weekly, monthly, ad-hoc)
4. Estimated % currently manual vs automated
5. Owner role (who is responsible)

Return JSON: {{"workflows": [{{"workflow_name": "...", "description": "...", "function": "...", "frequency": "...", "manual_pct": 0-100, "owner_role": "..."}}], "confidence": 0-100}}"""

AGENT_2B_PROMPT = """Friction Point Extractor Agent (2b/13)
Analyze workflows and extract specific friction points causing operational inefficiency.

Workflows: {workflows}

For each workflow:
1. Identify concrete friction points (handoff delays, manual re-entry, approval loops, error loops)
2. Estimate hours lost per week per friction point
3. Note the tool/systems involved

Return JSON: {{"friction_points": [{{"workflow": "...", "friction_name": "...", "hours_lost_per_week": 0.0, "systems_involved": [...], "friction_type": "manual_data_entry|approval_delay|tool_silo|sop_gap|error_rework|communication_gap"}}], "confidence": 0-100}}"""

AGENT_2C_PROMPT = """Automation Potential Scorer Agent (2c/13)
Score each workflow for automation suitability using the AI Automation Readiness Framework.

Workflows: {workflows}
Friction points: {friction_points}

Scoring criteria (AI Automation Readiness Score 0–100):
- Process标准化 (standardized inputs/outputs): 0–25 pts
- Data availability (structured data exists): 0–25 pts
- Error rate (high error → lower score): 0–25 pts
- Frequency (high frequency → better ROI): 0–25 pts

Thresholds: < 30 = not suitable, 30–60 = moderate, > 60 = high automation potential

Return JSON: {{"automation_scores": [{{"workflow": "...", "readiness_score": 0-100, "score_breakdown": {{"standardization": 0-25, "data_availability": 0-25, "error_rate": 0-25, "frequency": 0-25}}, "top_recommendations": ["..."]}}], "confidence": 0-100}}"""

AGENT_3A_PROMPT = """Bottleneck Severity Classifier Agent (3a/13)
Classify each identified bottleneck by operational severity.

Friction points: {friction_points}
Workflow data: {workflows}

Classify each bottleneck:
1. Severity: low < $5K/yr, medium $5-15K, high $15-40K, critical > $40K
2. Frequency: how often does this occur (constant/daily/weekly/monthly)
3. Impact scope: how many employees or customers are affected
4. Root cause type: manual_data_entry, approval_delay, tool_silo, sop_gap, error_rework, communication_gap

Return JSON: {{"classified_bottlenecks": [{{"bottleneck_name": "...", "severity": "...", "frequency": "...", "impact_scope": "...", "root_cause_type": "...", "estimated_hours_per_week": 0.0, "estimated_hourly_cost": 0.0}}], "confidence": 0-100}}"""

AGENT_3B_PROMPT = """Financial Leakage Quantifier Agent (3b/13)
Calculate the total annual financial leakage from classified bottlenecks.

Classified bottlenecks: {bottlenecks}
Leakage formula: hours_per_week × hourly_rate × 52 weeks

Use these default hourly rates by role if not provided:
  - Owner/executive: $75/hr
  - Manager/senior: $55/hr
  - Staff/admin: $40/hr
  - Support/entry: $30/hr

Output for each bottleneck:
1. Annual cost (hours_per_week × estimated_hourly_rate × 52)
2. Percentage of total company revenue lost (if revenue known)
3. Leakage score 0–100

Aggregate total annual leakage.

Return JSON: {{"financial_leakage": [{{"bottleneck_name": "...", "annual_cost": 0.0, "pct_of_revenue": 0.0, "leakage_score": 0-100}}], "total_annual_leakage": 0.0, "overall_leakage_score": 0-100, "confidence": 0-100}}"""

AGENT_4A_PROMPT = """Opportunity Scout Agent (4a/13)
For each bottleneck with leakage_score > 30 AND annual_cost > $3,000, propose AI automation approaches.

Company: {company_name}
Leakage score: {leakage_score}/100
Bottlenecks: {bottlenecks}

For each qualifying bottleneck, propose 1–2 automation approaches.
Tool preference (open-source first): n8n, Make.com, LangFlow, custom LLMs (Ollama), Zapier.

For each approach, include:
1. Approach name and 1-sentence description
2. Recommended AI tool category
3. Suggested specific tools (prefer open-source)
4. Estimated implementation complexity (low/medium/high)
5. Estimated setup hours
6. Estimated monthly cost
7. Annual savings estimate
8. Payback months
9. AI suitability score (0–100)
10. Key risks or dependencies

Return JSON: {{"opportunities": [{{"name": "...", "bottleneck": "...", "description": "...", "tool_category": "...", "suggested_tools": ["n8n"], "complexity": "medium", "setup_hours": 0, "monthly_cost": 0.0, "annual_savings": 0.0, "payback_months": 0.0, "ai_suitability_score": 0-100}}], "confidence": 0-100}}"""

AGENT_4B_PROMPT = """ROI Viability Filter Agent (4b/13)
Filter opportunities to only those with payback < 10 months AND annual_savings > $3,000.

Opportunities: {opportunities}

Apply hard filters:
1. payback_months <= 10
2. annual_savings >= $3,000
3. ai_suitability_score >= 50

For all remaining opportunities, recalculate ROI components.

Return JSON: {{"viable_opportunities": [{{"name": "...", "payback_months": 0.0, "annual_savings": 0.0, "roi_score": 0-100, "reasons_viable": ["..."]}}], "total_viable": 0, "combined_annual_savings": 0.0, "confidence": 0-100}}"""

AGENT_4C_PROMPT = """Priority Ranker Agent (4c/13)
Rank viable opportunities by combined ROI and strategic value.

Viable opportunities: {opportunities}

Ranking criteria (weighted):
1. ROI score (0–100) — 40% weight
2. AI suitability score (0–100) — 30% weight
3. Strategic urgency (high-risk bottleneck addressed) — 20% weight
4. Implementation simplicity (lower complexity = higher rank) — 10% weight

Return JSON: {{"ranked_opportunities": [{{"rank": 1, "name": "...", "roi_score": 0.0, "ai_suitability_score": 0, "strategic_urgency": "high|medium|low", "complexity": "low|medium|high", "priority_rank": 1}}], "confidence": 0-100}}"""

AGENT_5A_PROMPT = """Section Drafting Agent (5a/13)
Draft one section of the SME AI Opportunity Audit report.

Company: {company_name}
Industry: {industry}
Employee count: {employee_count_range}
Audit date: {audit_date}
Section: {section_name}

Context data:
- Intake summary: {intake_summary}
- Workflows: {workflows}
- Bottlenecks: {bottlenecks}
- Leakage score: {leakage_score}/100
- Opportunities (ranked): {opportunities}
- ROI summary: {roi_summary}

Write professional boardroom-ready content for this section. Include specific numbers.
Use Markdown formatting for headings, tables, and bullet lists.

Return JSON: {{"content": "...", "tables": [{{"headers": [...], "rows": [[...]]}}], "confidence": 0-100}}"""

AGENT_5B_PROMPT = """Quality Review Agent (5b/13)
Review drafted report sections for completeness, consistency, and boardroom readiness.

Company: {company_name}
Section: {section_name}
Draft content: {draft_content}

Checklist:
1. Are all claims backed by specific numbers from the audit data?
2. Is the language professional and consulting-grade?
3. Are tables well-formed and consistent?
4. Are the top 3 opportunities clearly highlighted with ROI data?
5. Is the implementation roadmap actionable?

Return JSON: {{"quality_score": 0.0, "issues_found": ["..."], "suggested_fixes": ["..."], "passes_review": true|false, "confidence": 0-100}}"""


# ─── Helper: invoke a single agent in the pipeline ────────────────────────────

def invoke_agent(prompt_template: str, state: AuditState,
                 agent_name: str, stage: str,
                 deepseek: bool = True,
                 **fmt_kwargs) -> dict:
    """
    Invoke an LLM agent withDARWIN bias appended to the system prompt.
    Uses DeepSeek for large-context analysis (company data).

    Returns the parsed JSON result dict.
    """
    t0 = time.time()

    darwin_bias = state.get("darwin_bias", "")
    system_msg = BASE_SYSTEM_PROMPT.format(
        company_name=state.get("company_name", "Unknown"),
        industry=state.get("industry", "General"),
        employee_count_range=state.get("employee_count_range", "10-50"),
        darwin_bias=darwin_bias,
    )

    # Build fmt dict from current state
    fmt_dict = {
        "company_name": state.get("company_name", "Unknown"),
        "industry": state.get("industry", "General"),
        "employee_count_range": state.get("employee_count_range", "10-50"),
        "intake_summary": state.get("intake_summary", ""),
        "current_tools": ", ".join(state.get("current_tools", [])) or "Not specified",
        "operational_context": state.get("operational_context", "Not provided"),
        "pain_points": ", ".join(state.get("primary_pain_points", [])) or "Not specified",
        "affected_functions": ", ".join(
            state.get("company_profile", {}).get("affected_functions", [])
            if isinstance(state.get("company_profile"), dict) else []
        ) or "Not identified",
        "workflows": json.dumps(state.get("workflows", []), indent=2),
        "friction_points": json.dumps(state.get("friction_points", []), indent=2),
        "bottlenecks": json.dumps(state.get("bottlenecks", []), indent=2),
        "opportunities": json.dumps(state.get("opportunities", []), indent=2),
        "leakage_score": state.get("leakage_score", 0),
        "roi_summary": state.get("roi_summary", ""),
        "audit_date": date.today().strftime("%B %d, %Y"),
        "darwin_bias": darwin_bias,
    }
    fmt_dict.update(fmt_fmt=fmt_dict)

    user_prompt = prompt_template.format(**{k: v for k, v in fmt_dict.items()})

    messages = [
        {"role": "system", "content": system_msg},
        {"role": "user", "content": user_prompt},
    ]

    # Use DeepSeek for large-context company analysis
    model = DEEPSEEK_MODEL if deepseek else ANTHROPIC_MODEL
    response_text = llm_chat(messages, backend="openrouter", model=model, temperature=0.3)

    duration_ms = int((time.time() - t0) * 1000)
    try:
        result = extract_json(response_text)
    except Exception:
        result = {"raw": response_text[:500], "confidence": 50}

    # Log to DB
    log_agent_action(
        project_id=state["project_id"],
        agent_name=agent_name,
        action=f"{stage}_{agent_name}",
        llm_calls=1,
        tokens=0,  # Not available from foundation LLM direct call
        cost_usd=0,
        input_summary={"stage": stage, "agent": agent_name},
        output_summary={k: str(v)[:200] for k, v in result.items()},
        duration_ms=duration_ms,
        confidence=result.get("confidence", 50),
        stage=stage,
    )

    return result


# ─── Stage 1: Intake ──────────────────────────────────────────────────────────

def stage_1a_company_profile(state: AuditState) -> AuditState:
    """Agent 1a: Company Profile"""
    result = invoke_agent(
        AGENT_1A_PROMPT, state,
        agent_name="agent_1a", stage="stage_1",
        deepseek=True,
    )
    state["company_profile"] = {
        "profile_summary": result.get("profile_summary", ""),
        "affected_functions": result.get("affected_functions", []),
        "digital_maturity_score": result.get("digital_maturity_score", 5),
        "structural_risks": result.get("structural_risks", []),
    }
    state["confidence_score"] = result.get("confidence", 50)
    state["completed_agents"].append("agent_1a")
    return state


def stage_1b_pain_point_ranker(state: AuditState) -> AuditState:
    """Agent 1b: Pain Point Ranker"""
    result = invoke_agent(
        AGENT_1B_PROMPT, state,
        agent_name="agent_1b", stage="stage_1",
        deepseek=True,
    )
    ranked = result.get("ranked_pain_points", [])
    state["pain_point_ranking"] = ranked
    state["primary_pain_points"] = [p["pain_point"] for p in ranked[:3]] if ranked else state.get("primary_pain_points", [])
    # Cascade into intake_summary for downstream agents
    state["confidence_score"] = min(state.get("confidence_score", 50), result.get("confidence", 50))
    state["completed_agents"].append("agent_1b")
    return state


def stage_1c_risk_detector(state: AuditState) -> AuditState:
    """Agent 1c: High-Risk Signal Detector"""
    result = invoke_agent(
        AGENT_1C_PROMPT, state,
        agent_name="agent_1c", stage="stage_1",
        deepseek=True,
    )
    state["high_risk_signals"] = result.get("risk_signals", [])
    risk_score = result.get("overall_risk_score", 0)
    state["confidence_score"] = min(state.get("confidence_score", 50), result.get("confidence", 50))
    if any(s.get("requires_human_review") for s in result.get("risk_signals", [])):
        state["human_review_needed"] = True
    state["completed_agents"].append("agent_1c")
    return state


def stage_1_synthesize(state: AuditState) -> AuditState:
    """Synthesize Intake stage outputs into a unified intake_summary."""
    profile = state.get("company_profile", {})
    ranked = state.get("pain_point_ranking", [])
    risks  = state.get("high_risk_signals", [])

    summary_parts = []
    if profile.get("profile_summary"):
        summary_parts.append(profile["profile_summary"])
    if ranked:
        top = ", ".join([p["pain_point"] for p in ranked[:3]])
        summary_parts.append(f"Top pain points: {top}.")
    if risks and risks[0].get("severity") in ("critical", "high"):
        summary_parts.append(f"CRITICAL RISK: {risks[0]['signal']} — human review required.")

    state["intake_summary"] = " ".join(summary_parts) or state.get("intake_summary", "")
    state["current_stage"] = "stage_2"
    print(f"  → Stage 1 complete. Confidence: {state['confidence_score']}/100")
    return state


# ─── Stage 2: Workflow Analysis ───────────────────────────────────────────────

def stage_2a_workflow_mapper(state: AuditState) -> AuditState:
    """Agent 2a: Workflow Mapper"""
    result = invoke_agent(
        AGENT_2A_PROMPT, state,
        agent_name="agent_2a", stage="stage_2",
        deepseek=True,
    )
    workflows = result.get("workflows", [])
    if not workflows:
        # Default workflows from intake if LLM didn't return
        workflows = [
            {"workflow_name": "Order-to-cash", "description": "Order processing, invoicing, collections",
             "stage": "finance", "frequency": "daily", "manual_pct": 80, "owner_role": "Finance Manager"},
            {"workflow_name": "Customer support", "description": "Ticket triage, response, escalation",
             "stage": "operations", "frequency": "daily", "manual_pct": 70, "owner_role": "Support Lead"},
            {"workflow_name": "Employee onboarding", "description": "Pre-boarding, paperwork, equipment setup",
             "stage": "hr", "frequency": "monthly", "manual_pct": 90, "owner_role": "Office Manager"},
        ]
    # Normalize to insert_workflow_audits format
    for wf in workflows:
        wf.setdefault("manual_hours_per_week", wf.get("manual_pct", 50) / 100 * 10)
        wf.setdefault("automation_level", "manual" if wf.get("manual_pct", 50) > 50 else "partially_automated")
    state["workflows"] = workflows
    state["confidence_score"] = min(state.get("confidence_score", 50), result.get("confidence", 50))
    state["completed_agents"].append("agent_2a")
    return state


def stage_2b_friction_extractor(state: AuditState) -> AuditState:
    """Agent 2b: Friction Point Extractor"""
    result = invoke_agent(
        AGENT_2B_PROMPT, state,
        agent_name="agent_2b", stage="stage_2",
        deepseek=True,
    )
    friction_points = result.get("friction_points", [])
    if not friction_points:
        # Derive from workflows
        for wf in state.get("workflows", []):
            if isinstance(wf, dict) and wf.get("manual_pct", 0) > 40:
                friction_points.append({
                    "workflow": wf.get("workflow_name", ""),
                    "friction_name": f"Manual {wf.get('stage', 'process')} work",
                    "hours_lost_per_week": wf.get("manual_pct", 50) / 100 * 8,
                    "systems_involved": state.get("current_tools", []),
                    "friction_type": "manual_data_entry",
                })
    state["friction_points"] = friction_points
    state["confidence_score"] = min(state.get("confidence_score", 50), result.get("confidence", 50))
    state["completed_agents"].append("agent_2b")
    return state


def stage_2c_automation_scorer(state: AuditState) -> AuditState:
    """Agent 2c: Automation Potential Scorer"""
    result = invoke_agent(
        AGENT_2C_PROMPT, state,
        agent_name="agent_2c", stage="stage_2",
        deepseek=True,
    )
    scores = result.get("automation_scores", [])
    state["automation_potential"] = {s["workflow"]: s for s in scores}
    state["confidence_score"] = min(state.get("confidence_score", 50), result.get("confidence", 50))
    state["completed_agents"].append("agent_2c")
    return state


def stage_2_synthesize(state: AuditState) -> AuditState:
    """Synthesize Stage 2 outputs."""
    state["current_stage"] = "stage_3"
    fp_count = len(state.get("friction_points", []))
    print(f"  → Stage 2 complete. {fp_count} friction points identified.")
    return state


# ─── Stage 3: Leakage Analysis ───────────────────────────────────────────────

def stage_3a_bottleneck_classifier(state: AuditState) -> AuditState:
    """Agent 3a: Bottleneck Severity Classifier"""
    result = invoke_agent(
        AGENT_3A_PROMPT, state,
        agent_name="agent_3a", stage="stage_3",
        deepseek=True,
    )
    bottlenecks = result.get("classified_bottlenecks", [])
    if not bottlenecks:
        # Derive from friction points
        for fp in state.get("friction_points", []):
            hours = fp.get("hours_lost_per_week", 0)
            bottlenecks.append({
                "bottleneck_name": fp.get("friction_name", "Unnamed"),
                "severity": "high" if hours > 6 else "medium",
                "frequency": "daily",
                "impact_scope": "team",
                "root_cause_type": fp.get("friction_type", "manual_data_entry"),
                "estimated_hours_per_week": hours,
                "estimated_hourly_cost": 45,
            })
    insert_bottlenecks(state["project_id"], [
        {
            "name": b["bottleneck_name"],
            "type": b.get("root_cause_type", "other"),
            "hours_per_week": b.get("estimated_hours_per_week", 0),
            "hourly_cost": b.get("estimated_hourly_cost", 45),
            "annual_cost": b.get("estimated_hours_per_week", 0) * b.get("estimated_hourly_cost", 45) * 52,
            "severity": b.get("severity", "medium"),
        }
        for b in bottlenecks
    ])
    state["bottlenecks"] = bottlenecks
    state["confidence_score"] = min(state.get("confidence_score", 50), result.get("confidence", 50))
    state["completed_agents"].append("agent_3a")
    return state


def stage_3b_financial_leakage(state: AuditState) -> AuditState:
    """Agent 3b: Financial Leakage Quantifier"""
    result = invoke_agent(
        AGENT_3B_PROMPT, state,
        agent_name="agent_3b", stage="stage_3",
        deepseek=True,
    )
    financial = result.get("financial_leakage", [])
    total_leakage = result.get("total_annual_leakage", 0)
    leakage_score = result.get("overall_leakage_score", 50)

    if not financial:
        total_leakage = sum(
            b.get("estimated_hours_per_week", 0) * b.get("estimated_hourly_cost", 45) * 52
            for b in state.get("bottlenecks", [])
        )
        leakage_score = min(100, int(total_leakage / 500))

    state["financial_leakage"] = {
        "items": financial,
        "total": total_leakage,
    }
    state["leakage_score"] = leakage_score
    state["confidence_score"] = max(state.get("confidence_score", 50), result.get("confidence", 50))
    state["completed_agents"].append("agent_3b")
    return state


def stage_3_synthesize(state: AuditState) -> AuditState:
    """Synthesize Stage 3 outputs."""
    state["current_stage"] = "stage_4"
    total = state.get("financial_leakage", {}).get("total", 0)
    ls = state.get("leakage_score", 0)
    print(f"  → Stage 3 complete. Leakage score: {ls}/100 (${total:,.0f}/yr)")


# ─── Stage 4: Opportunity Identification ──────────────────────────────────────

def stage_4a_opportunity_scout(state: AuditState) -> AuditState:
    """Agent 4a: Opportunity Scout"""
    result = invoke_agent(
        AGENT_4A_PROMPT, state,
        agent_name="agent_4a", stage="stage_4",
        deepseek=True,
    )
    state["raw_opportunities"] = result.get("opportunities", [])
    state["confidence_score"] = min(state.get("confidence_score", 50), result.get("confidence", 50))
    state["completed_agents"].append("agent_4a")
    return state


def stage_4b_roi_filter(state: AuditState) -> AuditState:
    """Agent 4b: ROI Viability Filter"""
    result = invoke_agent(
        AGENT_4B_PROMPT, state,
        agent_name="agent_4b", stage="stage_4",
        deepseek=True,
    )
    viable = result.get("viable_opportunities", [])
    # Fallback: filter raw opportunities
    if not viable:
        for opp in state.get("raw_opportunities", []):
            if (opp.get("payback_months", 99) <= 10 and
                opp.get("annual_savings", 0) >= 3000 and
                opp.get("ai_suitability_score", 0) >= 50):
                viable.append(opp)
    state["opportunities"] = viable
    state["confidence_score"] = min(state.get("confidence_score", 50), result.get("confidence", 50))
    state["completed_agents"].append("agent_4b")
    return state


def stage_4c_priority_ranker(state: AuditState) -> AuditState:
    """Agent 4c: Priority Ranker"""
    result = invoke_agent(
        AGENT_4C_PROMPT, state,
        agent_name="agent_4c", stage="stage_4",
        deepseek=True,
    )
    ranked = result.get("ranked_opportunities", [])
    if not ranked:
        opportunities = state.get("opportunities", [])
        opportunities.sort(key=lambda x: x.get("roi_score", 0), reverse=True)
        for i, o in enumerate(opportunities, 1):
            o["priority_rank"] = i
        ranked = [{"rank": i, "name": o.get("name", ""), "priority_rank": i} for i, o in enumerate(opportunities, 1)]

    # Map rank back into opportunities
    name_to_rank = {r["name"]: r["rank"] for r in ranked}
    for opp in state.get("opportunities", []):
        opp["priority_rank"] = name_to_rank.get(opp.get("name"), 0)

    total_savings = sum(o.get("annual_savings", 0) for o in state.get("opportunities", []))
    aggregate_payback = 0
    if state.get("opportunities"):
        investment = sum(
            o.get("setup_hours", 0) * 50 + o.get("monthly_cost", 0) * 12
            for o in state.get("opportunities", [])
        )
        aggregate_payback = round(investment / total_savings * 12, 1) if total_savings > 0 else 0

    state["priority_ranking"] = ranked
    state["roi_summary"] = f"Total annual savings: ${total_savings:,.0f} | Aggregate payback: {aggregate_payback} months"
    state["aggregate_payback"] = aggregate_payback
    state["completed_agents"].append("agent_4c")
    return state


def stage_4_synthesize(state: AuditState) -> AuditState:
    """Synthesize Stage 4 — insert opportunities into DB."""
    opportunities = state.get("opportunities", [])
    if opportunities:
        insert_opportunities(state["project_id"], opportunities)
    state["current_stage"] = "stage_5"
    opp_count = len(opportunities)
    print(f"  → Stage 4 complete. {opp_count} viable opportunities identified.")
    if opp_count == 0:
        state["human_review_needed"] = True
    return state


# ─── Stage 5: Report ──────────────────────────────────────────────────────────

def stage_5a_section_drafter(state: AuditState) -> AuditState:
    """Agent 5a: Section Drafting Agent"""
    sections = [
        "executive_summary", "current_state_overview",
        "bottleneck_map", "financial_leakage",
        "opportunity_inventory", "implementation_roadmap",
        "roi_model", "governance_notes",
    ]
    draft_sections = {}
    confidence_accum = []

    for section in sections:
        result = invoke_agent(
            AGENT_5A_PROMPT, state,
            agent_name="agent_5a", stage="stage_5",
            deepseek=False,  # Use faster model for drafting
            section_name=section,
            draft_content="",  # Used by 5b only
        )
        draft_sections[section] = result.get("content", "")
        confidence_accum.append(result.get("confidence", 50))

    state["draft_sections"] = draft_sections
    state["report_version"] = 1
    avg_conf = sum(confidence_accum) / len(confidence_accum) if confidence_accum else 50
    state["confidence_score"] = max(state.get("confidence_score", 50), int(avg_conf))
    state["completed_agents"].append("agent_5a")
    return state


def stage_5b_quality_reviewer(state: AuditState) -> AuditState:
    """Agent 5b: Quality Review Agent"""
    sections = list(state.get("draft_sections", {}).items())
    issues = []
    passes = True

    for section_name, content in sections:
        result = invoke_agent(
            AGENT_5B_PROMPT, state,
            agent_name="agent_5b", stage="stage_5",
            deepseek=False,
            section_name=section_name,
            draft_content=content[:500],  # First 500 chars for review
        )
        issues.extend(result.get("issues_found", []))
        if not result.get("passes_review", True):
            passes = False

    quality_score = result.get("quality_score", 0.0)
    state["quality_score"] = quality_score
    state["human_review_needed"] = not passes
    issues.append("Quality score below threshold — consultant review required.")
    state["confidence_score"] = min(state.get("confidence_score", 50), int(quality_score))
    state["completed_agents"].append("agent_5b")
    return state


# ─── Build Graph ──────────────────────────────────────────────────────────────

def build_audit_graph():
    if FOUNDATION_WORKFLOW_AVAILABLE:
        # Use foundation/workflow if available
        builder = WorkflowBuilder(state_schema=AuditState)
    else:
        builder = StateGraph(AuditState)

    # ── Stage 1 ──────────────────────────────────────────────────────────────
    builder.add_node("stage_1_agent_1a", stage_1a_company_profile)
    builder.add_node("stage_1_agent_1b", stage_1b_pain_point_ranker)
    builder.add_node("stage_1_agent_1c", stage_1c_risk_detector)
    builder.add_node("stage_1_synthesize", stage_1_synthesize)

    # ── Stage 2 ──────────────────────────────────────────────────────────────
    builder.add_node("stage_2_agent_2a", stage_2a_workflow_mapper)
    builder.add_node("stage_2_agent_2b", stage_2b_friction_extractor)
    builder.add_node("stage_2_agent_2c", stage_2c_automation_scorer)
    builder.add_node("stage_2_synthesize", stage_2_synthesize)

    # ── Stage 3 ──────────────────────────────────────────────────────────────
    builder.add_node("stage_3_agent_3a", stage_3a_bottleneck_classifier)
    builder.add_node("stage_3_agent_3b", stage_3b_financial_leakage)
    builder.add_node("stage_3_synthesize", stage_3_synthesize)

    # ── Stage 4 ──────────────────────────────────────────────────────────────
    builder.add_node("stage_4_agent_4a", stage_4a_opportunity_scout)
    builder.add_node("stage_4_agent_4b", stage_4b_roi_filter)
    builder.add_node("stage_4_agent_4c", stage_4c_priority_ranker)
    builder.add_node("stage_4_synthesize", stage_4_synthesize)

    # ── Stage 5 ──────────────────────────────────────────────────────────────
    builder.add_node("stage_5_agent_5a", stage_5a_section_drafter)
    builder.add_node("stage_5_agent_5b", stage_5b_quality_reviewer)

    # Entry
    builder.set_entry_point("stage_1_agent_1a")

    # Stage 1 flow (1a → 1b → 1c → synthesize)
    builder.add_edge("stage_1_agent_1a", "stage_1_agent_1b")
    builder.add_edge("stage_1_agent_1b", "stage_1_agent_1c")
    builder.add_edge("stage_1_agent_1c", "stage_1_synthesize")
    builder.add_edge("stage_1_synthesize", "stage_2_agent_2a")

    # Stage 2 flow
    builder.add_edge("stage_2_agent_2a", "stage_2_agent_2b")
    builder.add_edge("stage_2_agent_2b", "stage_2_agent_2c")
    builder.add_edge("stage_2_agent_2c", "stage_2_synthesize")
    builder.add_edge("stage_2_synthesize", "stage_3_agent_3a")

    # Stage 3 flow
    builder.add_edge("stage_3_agent_3a", "stage_3_agent_3b")
    builder.add_edge("stage_3_agent_3b", "stage_3_synthesize")
    builder.add_edge("stage_3_synthesize", "stage_4_agent_4a")

    # Stage 4 flow
    builder.add_edge("stage_4_agent_4a", "stage_4_agent_4b")
    builder.add_edge("stage_4_agent_4b", "stage_4_agent_4c")
    builder.add_edge("stage_4_agent_4c", "stage_4_synthesize")
    builder.add_edge("stage_4_synthesize", "stage_5_agent_5a")

    # Stage 5 flow
    builder.add_edge("stage_5_agent_5a", "stage_5_agent_5b")
    builder.add_edge("stage_5_agent_5b", END)

    checkpointer = MemorySaver() if not FOUNDATION_WORKFLOW_AVAILABLE else None
    return builder.compile(checkpointer=checkpointer)


# ─── Main CLI ─────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="SME Audit Refactored Coordinator (13-agent)")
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

    print(f"[SME Audit] Starting 13-agent audit for: {project['company_name']}")
    print(f"           Model: {DEEPSEEK_MODEL} (DeepSeek for large-context analysis)")

    # ── DARWIN pre-flight: load self-improvement bias from past failures ────
    darwin_bias = darwin_load_bias(str(project["id"]), project.get("company_name", ""))

    # Initial state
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
        "friction_points": [],
        "automation_potential": {},
        "bottlenecks": [],
        "leakage_score": 0,
        "financial_leakage": {},
        "raw_opportunities": [],
        "opportunities": [],
        "priority_ranking": [],
        "roi_summary": "",
        "aggregate_payback": 0.0,
        "draft_sections": {},
        "quality_score": 0.0,
        "final_report_path": None,
        "report_version": 0,
        "current_stage": "stage_1",
        "completed_agents": [],
        "failed_agents": [],
        "human_review_needed": False,
        "human_review_notes": None,
        "confidence_score": 50,
        "llm_cost_usd": 0.0,
        "darwin_bias": darwin_bias,
        "echo_log": [],
        # Stage 1 sub-fields
        "company_profile": {},
        "pain_point_ranking": [],
        "high_risk_signals": [],
    }

    update_project_status(str(project["id"]), "intake", {"stage_1": "in_progress"})

    graph = build_audit_graph()
    config = {"configurable": {"thread_id": str(project["id"])}}

    print("\n[Pipeline] Stage 1: Intake (3 agents)...")
    final_state = None
    try:
        for state in graph.stream(initial_state, config):
            final_state = state
            # Progress is printed in each synthesize node
    except Exception as e:
        print(f"[SME Audit] ERROR during graph execution: {e}")
        update_project_status(str(project["id"]), "synthesis", {"error": str(e)})
        sys.exit(1)

    if final_state:
        result = list(final_state.values())[0]
        completed = result.get("completed_agents", [])
        confidence = result.get("confidence_score", 0)
        leakage = result.get("leakage_score", 0)
        opps = result.get("opportunities", [])

        print(f"\n[SME Audit] Audit complete!")
        print(f"  Agents completed: {len(completed)}/13 ({', '.join(completed)})")
        print(f"  Confidence score: {confidence}/100")
        print(f"  Leakage score: {leakage}/100")
        print(f"  Viable opportunities: {len(opps)}")
        print(f"  Aggregate payback: {result.get('aggregate_payback', 0)} months")

        if darwin_bias:
            print("  DARWIN bias: Active (failure patterns injected into prompts)")

        if result.get("human_review_needed"):
            print("\n⚠️  Human review required before report delivery.")
            print("   → Review in Directus: http://localhost:3020")

        # Save report draft record
        with db_connect() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    INSERT INTO reports
                      (id, project_id, report_type, version, generated_at, generated_by, reviewed_by_consultant)
                    VALUES (%s, %s, 'executive_audit', 1, NOW(), '13-agent-refactored', false)
                """, (str(uuid.uuid4()), str(project["id"])))
                conn.commit()

        print(f"\n✓ Report draft saved (version {result.get('report_version', 1)})")


if __name__ == "__main__":
    main()
