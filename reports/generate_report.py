#!/usr/bin/env python3
"""
SME AI Opportunity Audit — Report Generator
Generates a boardroom-ready DOCX audit report from audit data in PostgreSQL.

Usage:
  python reports/generate_report.py --project-id <uuid>  [--version N]  [--output /path/to/report.docx]
"""

import os
import sys
import json
import argparse
import uuid
from datetime import date, datetime

# ─── Foundation LLM (optional — used only when AI-assisted narrative enrichment is enabled) ─
try:
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "foundation"))
    from foundation.components.llm import chat as llm_chat, available_models
    FOUNDATION_LLM_AVAILABLE = True
except ImportError:
    FOUNDATION_LLM_AVAILABLE = False
from pathlib import Path

try:
    from docx import Document
    from docx.shared import Pt, RGBColor, Inches, Cm
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement
except ImportError:
    print("ERROR: python-docx not installed. Run: pip install python-docx")
    sys.exit(1)

import psycopg2
from psycopg2.extras import RealDictCursor

DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql://sme_admin:sme_secure_password_123@localhost:5432/sme_audit"
)

# ─── Color palette ─────────────────────────────────────────────────────────
BRAND_600 = RGBColor(0x4F, 0x46, 0xE5)   # indigo
BRAND_700 = RGBColor(0x43, 0x38, 0xCA)
GRAY_900  = RGBColor(0x11, 0x18, 0x27)
GRAY_600  = RGBColor(0x47, 0x55, 0x69)
GRAY_100  = RGBColor(0xF3, 0xF4, 0xF6)
GREEN_600 = RGBColor(0x16, 0xA3, 0x4A)
RED_600   = RGBColor(0xDC, 0x26, 0x26)
AMBER_500 = RGBColor(0xF5, 0x9E, 0x0B)


# ─── DB Helpers ────────────────────────────────────────────────────────────

def db_connect():
    return psycopg2.connect(DATABASE_URL, cursor_factory=RealDictCursor)


def get_project_data(project_id: str) -> dict:
    with db_connect() as conn:
        with conn.cursor() as cur:
            # Project + company
            cur.execute("""
                SELECT ap.*, c.name as company_name, c.industry,
                       c.employee_count_range, c.monthly_revenue_range, c.website
                FROM audit_projects ap
                JOIN companies c ON c.id = ap.company_id
                WHERE ap.id = %s
            """, (project_id,))
            project = cur.fetchone()

            if not project:
                raise ValueError(f"Project {project_id} not found")

            # Workflow audits
            cur.execute("SELECT * FROM workflow_audits WHERE project_id = %s", (project_id,))
            workflows = cur.fetchall()

            # Bottlenecks
            cur.execute("SELECT * FROM bottlenecks WHERE project_id = %s", (project_id,))
            bottlenecks = cur.fetchall()

            # Opportunities
            cur.execute("""
                SELECT * FROM opportunities
                WHERE project_id = %s
                ORDER BY priority_rank ASC NULLS LAST, roi_score DESC
            """, (project_id,))
            opportunities = cur.fetchall()

            # Agent logs for cost tracking
            cur.execute("""
                SELECT SUM(cost_usd) as total_llm_cost, SUM(llm_calls_used) as total_calls
                FROM agent_logs WHERE project_id = %s
            """, (project_id,))
            cost_data = cur.fetchone()

            # Audit tasks
            cur.execute("""
                SELECT task_name, status, confidence_score, completed_at
                FROM audit_tasks WHERE project_id = %s
                ORDER BY created_at ASC
            """, (project_id,))
            tasks = cur.fetchall()

            return {
                "project": dict(project),
                "workflows": [dict(w) for w in workflows],
                "bottlenecks": [dict(b) for b in bottlenecks],
                "opportunities": [dict(o) for o in opportunities],
                "llm_cost": dict(cost_data) if cost_data else {"total_llm_cost": 0, "total_calls": 0},
                "tasks": [dict(t) for t in tasks],
            }


# ─── Document Helpers ──────────────────────────────────────────────────────

def set_cell_bg(cell, hex_color: str):
    """Set table cell background color."""
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    shd = OxmlElement('w:shd')
    shd.set(qn('w:val'), 'clear')
    shd.set(qn('w:color'), 'auto')
    shd.set(qn('w:fill'), hex_color)
    tcPr.append(shd)


def add_horizontal_rule(doc):
    """Add a horizontal divider."""
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(4)
    pPr = p._p.get_or_add_pPr()
    pBdr = OxmlElement('w:pBdr')
    bottom = OxmlElement('w:bottom')
    bottom.set(qn('w:val'), 'single')
    bottom.set(qn('w:sz'), '6')
    bottom.set(qn('w:space'), '1')
    bottom.set(qn('w:color'), 'E5E7EB')
    pBdr.append(bottom)
    pPr.append(pBdr)


def heading(doc, text: str, level: int = 1, color: RGBColor = BRAND_600):
    """Add a styled heading."""
    p = doc.add_heading(text, level=level)
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    for run in p.runs:
        run.font.color.rgb = color
        run.font.bold = True
    return p


def paragraph(doc, text: str, bold: bool = False, color: RGBColor = GRAY_600):
    """Add a paragraph with optional styling."""
    p = doc.add_paragraph(text)
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    for run in p.runs:
        if bold:
            run.font.bold = True
        run.font.color.rgb = color
        run.font.size = Pt(11)
    return p


def kv_table(doc, rows: list[tuple], title: str = None):
    """Add a key-value table (2 columns)."""
    if title:
        heading(doc, title, level=3, color=GRAY_900)
    table = doc.add_table(rows=len(rows), cols=2)
    table.style = 'Table Grid'
    table.alignment = WD_TABLE_ALIGNMENT.LEFT
    for i, (key, value) in enumerate(rows):
        row = table.rows[i]
        row.cells[0].text = key
        row.cells[1].text = str(value)
        # Style key column
        cell = row.cells[0]
        for para in cell.paragraphs:
            for run in para.runs:
                run.font.bold = True
                run.font.color.rgb = GRAY_900
                run.font.size = Pt(10)
        set_cell_bg(row.cells[0], 'F3F4F6')
    return table


# ─── Section Builders ──────────────────────────────────────────────────────

def section_executive_summary(doc, data: dict):
    """Section 1: Executive Summary."""
    heading(doc, "1. Executive Summary", level=1, color=BRAND_600)
    add_horizontal_rule(doc)

    project = data["project"]
    total_leakage = sum(b.get("estimated_annual_cost", 0) for b in data["bottlenecks"])
    top_opps = data["opportunities"][:3] if data["opportunities"] else []
    total_savings = sum(o.get("estimated_annual_savings", 0) for o in data["opportunities"])

    # Summary box
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(6)
    run = p.add_run(
        f"This audit was conducted for {project['company_name']}, "
        f"a {project.get('industry', 'unspecified')} company with "
        f"{project.get('employee_count_range', 'N/A')} employees."
    )
    run.font.size = Pt(11)
    run.font.color.rgb = GRAY_600

    doc.add_paragraph()

    # Key findings table
    heading(doc, "1.1 Key Findings at a Glance", level=2, color=GRAY_900)

    findings = [
        ("Total Annual Cash Leakage", f"${total_leakage:,.0f}"),
        ("Number of Critical Bottlenecks", str(len([b for b in data["bottlenecks"] if b.get("severity") == "critical"]))),
        ("AI Opportunities Identified", str(len(data["opportunities"]))),
        ("Quick Wins (Payback < 4 months)", str(len([o for o in data["opportunities"] if o.get("payback_months", 99) < 4]))),
        ("Total Estimated Annual Savings", f"${total_savings:,.0f}"),
        ("Aggregate Payback Period", f"{data['opportunities'][0].get('payback_months', 'N/A') if data['opportunities'] else 'N/A'} months"),
    ]
    kv_table(doc, findings)

    doc.add_paragraph()

    # Top opportunities
    if top_opps:
        heading(doc, "1.2 Top 3 AI Automation Opportunities", level=2, color=GRAY_900)
        for i, opp in enumerate(top_opps, 1):
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(4)
            run = p.add_run(f"{i}. {opp.get('opportunity_name', 'Unknown')} — ")
            run.font.bold = True
            run.font.color.rgb = BRAND_600
            run = p.add_run(
                f"Payback: {opp.get('payback_months', 'N/A')} months | "
                f"Annual savings: ${opp.get('estimated_annual_savings', 0):,.0f} | "
                f"ROI score: {opp.get('roi_score', 0):.0f}/100"
            )
            run.font.size = Pt(10)
            run.font.color.rgb = GRAY_600

    doc.add_page_break()


def section_current_state(doc, data: dict):
    """Section 2: Current State Diagnosis."""
    heading(doc, "2. Current State Diagnosis", level=1, color=BRAND_600)
    add_horizontal_rule(doc)

    if not data["workflows"]:
        paragraph(doc, "No workflow data collected for this audit.", color=GRAY_600)
        return

    heading(doc, "2.1 Workflow Overview", level=2, color=GRAY_900)

    # Workflow table
    rows = [("Workflow", "Stage", "Frequency", "Manual hrs/week", "Automation Level")]
    for wf in data["workflows"]:
        rows.append((
            wf.get("workflow_name", ""),
            wf.get("stage", ""),
            wf.get("frequency", ""),
            str(wf.get("manual_hours_per_week", 0)),
            wf.get("automation_level", "manual").replace("_", " ").title(),
        ))

    table = doc.add_table(rows=len(rows), cols=5)
    table.style = 'Table Grid'
    table.alignment = WD_TABLE_ALIGNMENT.LEFT

    for i, row_data in enumerate(rows):
        row = table.rows[i]
        for j, cell_text in enumerate(row_data):
            cell = row.cells[j]
            cell.text = cell_text
            for para in cell.paragraphs:
                for run in para.runs:
                    run.font.size = Pt(9)
                    if i == 0:
                        run.font.bold = True
                        run.font.color.rgb = BRAND_700
                        set_cell_bg(cell, 'EEF2FF')

    doc.add_paragraph()

    if not data["bottlenecks"]:
        return

    heading(doc, "2.2 Critical Bottleneck Map", level=2, color=GRAY_900)

    for bn in data["bottlenecks"]:
        severity = bn.get("severity", "medium")
        sev_color = {"critical": RED_600, "high": AMBER_500, "medium": GRAY_600, "low": GREEN_600}.get(severity, GRAY_600)
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(3)
        p.paragraph_format.left_indent = Inches(0.3)
        run = p.add_run(f"▸ {bn.get('bottleneck_name', 'Unnamed')} ")
        run.font.bold = True
        run.font.color.rgb = sev_color
        run = p.add_run(f"[{severity.upper()}] — ${bn.get('estimated_annual_cost', 0):,.0f}/year")
        run.font.size = Pt(10)
        run.font.color.rgb = GRAY_600

    doc.add_page_break()


def section_financial_leakage(doc, data: dict):
    """Section 3: Financial Leakage Analysis."""
    heading(doc, "3. Financial Leakage Analysis", level=1, color=BRAND_600)
    add_horizontal_rule(doc)

    bottlenecks = data["bottlenecks"]
    if not bottlenecks:
        paragraph(doc, "No bottleneck data available.", color=GRAY_600)
        return

    total_leakage = sum(b.get("estimated_annual_cost", 0) for b in bottlenecks)
    avg_hourly = sum(b.get("estimated_hourly_cost", 45) for b in bottlenecks) / len(bottlenecks)

    # Summary stats
    stat_table = doc.add_table(rows=1, cols=3)
    stat_table.alignment = WD_TABLE_ALIGNMENT.LEFT
    stat_table.autofit = False

    stat_labels = ["Total Annual Leakage", "Bottlenecks Identified", "Avg Hourly Cost of Lost Time"]
    stat_values = [f"${total_leakage:,.0f}", str(len(bottlenecks)), f"${avg_hourly:.0f}/hr"]

    for i, (label, value) in enumerate(zip(stat_labels, stat_values)):
        cell = stat_table.rows[0].cells[i]
        cell.text = f"{label}\n{value}"
        for para in cell.paragraphs:
            for run in para.runs:
                run.font.size = Pt(9)
        set_cell_bg(cell, 'F3F4F6')

    doc.add_paragraph()

    heading(doc, "3.1 Leakage Summary Table", level=2, color=GRAY_900)

    rows = [("Bottleneck", "Type", "Annual Cost", "Severity")]
    for bn in sorted(bottlenecks, key=lambda x: x.get("estimated_annual_cost", 0), reverse=True):
        rows.append((
            bn.get("bottleneck_name", ""),
            bn.get("bottleneck_type", "other").replace("_", " ").title(),
            f"${bn.get('estimated_annual_cost', 0):,.0f}",
            bn.get("severity", "medium").upper(),
        ))

    table = doc.add_table(rows=len(rows), cols=4)
    table.style = 'Table Grid'

    for i, row_data in enumerate(rows):
        row = table.rows[i]
        for j, cell_text in enumerate(row_data):
            cell = row.cells[j]
            cell.text = cell_text
            for para in cell.paragraphs:
                for run in para.runs:
                    run.font.size = Pt(9)
                    if i == 0:
                        run.font.bold = True
                        set_cell_bg(cell, 'EEF2FF')
                    elif j == 3:  # severity column
                        sev = cell_text.upper()
                        if sev == "CRITICAL":
                            run.font.color.rgb = RED_600
                        elif sev == "HIGH":
                            run.font.color.rgb = AMBER_500
                        else:
                            run.font.color.rgb = GRAY_600

    # Total row
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(4)
    run = p.add_run(f"Total Annual Leakage: ${total_leakage:,.0f}")
    run.font.bold = True
    run.font.size = Pt(11)
    run.font.color.rgb = RED_600

    doc.add_page_break()


def section_opportunity_inventory(doc, data: dict):
    """Section 4: AI Automation Opportunity Inventory."""
    heading(doc, "4. AI Automation Opportunity Inventory", level=1, color=BRAND_600)
    add_horizontal_rule(doc)

    opportunities = data["opportunities"]
    if not opportunities:
        paragraph(doc, "No qualified opportunities identified (all opportunities may exceed 10-month payback threshold).", color=GRAY_600)
        return

    quick_wins = [o for o in opportunities if o.get("payback_months", 99) < 4]
    high_roi = [o for o in opportunities if 4 <= o.get("payback_months", 99) <= 10]

    heading(doc, "4.1 Quick Wins (Payback < 4 months)", level=2, color=GREEN_600)
    if quick_wins:
        rows = [("Rank", "Opportunity", "Payback", "Monthly Cost", "Annual Savings", "ROI Score")]
        for o in quick_wins:
            rows.append((
                str(o.get("priority_rank", "—")),
                o.get("opportunity_name", ""),
                f"{o.get('payback_months', 0):.1f} mo",
                f"${o.get('estimated_monthly_cost', 0):.0f}",
                f"${o.get('estimated_annual_savings', 0):,.0f}",
                f"{o.get('roi_score', 0):.0f}/100",
            ))
        table = doc.add_table(rows=len(rows), cols=6)
        table.style = 'Table Grid'
        for i, row_data in enumerate(rows):
            row = table.rows[i]
            for j, cell_text in enumerate(row_data):
                cell = row.cells[j]
                cell.text = cell_text
                for para in cell.paragraphs:
                    for run in para.runs:
                        run.font.size = Pt(9)
                        if i == 0:
                            run.font.bold = True
                            set_cell_bg(cell, 'ECFDF5')  # green tint
    else:
        paragraph(doc, "No quick wins identified.", color=GRAY_600)

    doc.add_paragraph()
    heading(doc, "4.2 High-ROI Opportunities (Payback 4–10 months)", level=2, color=GRAY_900)
    if high_roi:
        rows = [("Rank", "Opportunity", "Bottleneck Targeted", "Payback", "Annual Savings", "ROI")]
        for o in high_roi:
            rows.append((
                str(o.get("priority_rank", "—")),
                o.get("opportunity_name", ""),
                o.get("description", "")[:50],
                f"{o.get('payback_months', 0):.1f} mo",
                f"${o.get('estimated_annual_savings', 0):,.0f}",
                f"{o.get('roi_score', 0):.0f}/100",
            ))
        table = doc.add_table(rows=len(rows), cols=6)
        table.style = 'Table Grid'
        for i, row_data in enumerate(rows):
            row = table.rows[i]
            for j, cell_text in enumerate(row_data):
                cell = row.cells[j]
                cell.text = cell_text
                for para in cell.paragraphs:
                    for run in para.runs:
                        run.font.size = Pt(9)
                        if i == 0:
                            run.font.bold = True
                            set_cell_bg(cell, 'EEF2FF')
    else:
        paragraph(doc, "No high-ROI opportunities with 4–10 month payback.", color=GRAY_600)

    doc.add_page_break()


def section_roadmap(doc, data: dict):
    """Section 5: Implementation Roadmap."""
    heading(doc, "5. Implementation Roadmap", level=1, color=BRAND_600)
    add_horizontal_rule(doc)

    opportunities = data["opportunities"]
    if not opportunities:
        paragraph(doc, "No implementation roadmap available — no qualified opportunities.", color=GRAY_600)
        return

    phases = [
        ("Phase 1: Quick Wins", "Months 1–3", [o for o in opportunities if o.get("payback_months", 99) < 4]),
        ("Phase 2: Core Automation", "Months 4–8", [o for o in opportunities if 4 <= o.get("payback_months", 99) <= 10]),
        ("Phase 3: Advanced AI", "Months 9–14", [o for o in opportunities if o.get("payback_months", 99) > 10]),
    ]

    for phase_name, timeline, opps in phases:
        heading(doc, phase_name, level=2, color=BRAND_600)
        p = doc.add_paragraph()
        run = p.add_run(f"Timeline: {timeline}")
        run.font.size = Pt(10)
        run.font.italic = True
        run.font.color.rgb = GRAY_600

        if not opps:
            paragraph(doc, "No opportunities in this phase.", color=GRAY_600)
            continue

        rows = [("Opportunity", "Est. Setup Hours", "Monthly Cost", "Payback")]
        for o in opps:
            rows.append((
                o.get("opportunity_name", ""),
                f"{o.get('estimated_setup_hours', 0):.0f} hrs",
                f"${o.get('estimated_monthly_cost', 0):.0f}",
                f"{o.get('payback_months', 0):.1f} mo",
            ))

        table = doc.add_table(rows=len(rows), cols=4)
        table.style = 'Table Grid'
        for i, row_data in enumerate(rows):
            row = table.rows[i]
            for j, cell_text in enumerate(row_data):
                cell = row.cells[j]
                cell.text = cell_text
                for para in cell.paragraphs:
                    for run in para.runs:
                        run.font.size = Pt(9)
                        if i == 0:
                            run.font.bold = True
                            set_cell_bg(cell, 'F3F4F6')

        doc.add_paragraph()

    doc.add_page_break()


def section_roi_model(doc, data: dict):
    """Section 6: ROI Model and Financial Projections."""
    heading(doc, "6. ROI Model and Financial Projections", level=1, color=BRAND_600)
    add_horizontal_rule(doc)

    opportunities = data["opportunities"]
    if not opportunities:
        paragraph(doc, "No ROI model data available.", color=GRAY_600)
        return

    total_savings = sum(o.get("estimated_annual_savings", 0) for o in opportunities)
    total_monthly_cost = sum(o.get("estimated_monthly_cost", 0) for o in opportunities)
    total_setup_hours = sum(o.get("estimated_setup_hours", 0) for o in opportunities)
    setup_cost = total_setup_hours * 50  # $50/hr consultant rate
    annual_opex = total_monthly_cost * 12
    year1_net = total_savings - setup_cost - annual_opex
    agg_payback = (setup_cost + annual_opex) / total_savings * 12 if total_savings > 0 else 0

    heading(doc, "6.1 Financial Summary", level=2, color=GRAY_900)
    rows = [
        ("Total Estimated Annual Savings", f"${total_savings:,.0f}"),
        ("One-Time Setup Cost (at $50/hr)", f"${setup_cost:,.0f}"),
        ("Annual Ongoing Cost (OpEx)", f"${annual_opex:,.0f}"),
        ("Year 1 Net Benefit", f"${year1_net:,.0f}"),
        ("Aggregate Payback Period", f"{agg_payback:.1f} months"),
        ("3-Year Cumulative Savings (est.)", f"${(total_savings * 3) - setup_cost:,.0f}"),
    ]
    kv_table(doc, rows)

    doc.add_paragraph()
    heading(doc, "6.2 Opportunity ROI Comparison", level=2, color=GRAY_900)

    rows = [("Opportunity", "Annual Savings", "One-Time Cost", "Payback", "3-Yr ROI")]
    for o in opportunities:
        one_time = o.get("estimated_setup_hours", 0) * 50
        annual = o.get("estimated_annual_savings", 0)
        payback = o.get("payback_months", 0)
        yr3_roi = ((annual * 3) - one_time - (o.get("estimated_monthly_cost", 0) * 12 * 3)) / (one_time + (o.get("estimated_monthly_cost", 0) * 12 * 3)) * 100 if one_time else 0
        rows.append((
            o.get("opportunity_name", ""),
            f"${annual:,.0f}",
            f"${one_time:,.0f}",
            f"{payback:.1f} mo",
            f"{yr3_roi:.0f}%",
        ))

    table = doc.add_table(rows=len(rows), cols=5)
    table.style = 'Table Grid'
    for i, row_data in enumerate(rows):
        row = table.rows[i]
        for j, cell_text in enumerate(row_data):
            cell = row.cells[j]
            cell.text = cell_text
            for para in cell.paragraphs:
                for run in para.runs:
                    run.font.size = Pt(9)
                    if i == 0:
                        run.font.bold = True
                        set_cell_bg(cell, 'EEF2FF')

    doc.add_page_break()


def section_governance(doc, data: dict):
    """Section 7: Governance and Risk Notes."""
    heading(doc, "7. Governance and Risk Notes", level=1, color=BRAND_600)
    add_horizontal_rule(doc)

    heading(doc, "7.1 Implementation Risks", level=2, color=GRAY_900)
    risks = [
        ("Change management", "Team adoption is the primary risk. Automated workflows only deliver value if employees use them consistently."),
        ("Tool complexity", "Open-source tools (n8n, Make) require initial configuration and ongoing maintenance."),
        ("Data quality", "AI automation amplifies existing data problems. Dirty data in means dirty outputs out."),
        ("Scope creep", "Phase 2 and 3 opportunities may reveal dependencies that expand implementation timelines."),
    ]
    kv_table(doc, [("Risk", "Mitigation")] + risks)

    doc.add_paragraph()
    heading(doc, "7.2 Success Metrics", level=2, color=GRAY_900)

    opportunities = data["opportunities"]
    if opportunities:
        rows = [("Opportunity", "Primary Metric", "Target")]
        for o in opportunities:
            rows.append((
                o.get("opportunity_name", ""),
                f"Reduce {o.get('bottleneck', 'manual work')} hours",
                f"${o.get('estimated_annual_savings', 0):,.0f}/year saved",
            ))
        table = doc.add_table(rows=len(rows), cols=3)
        table.style = 'Table Grid'
        for i, row_data in enumerate(rows):
            row = table.rows[i]
            for j, cell_text in enumerate(row_data):
                cell = row.cells[j]
                cell.text = cell_text
                for para in cell.paragraphs:
                    for run in para.runs:
                        run.font.size = Pt(9)
                        if i == 0:
                            run.font.bold = True
                            set_cell_bg(cell, 'F3F4F6')

    doc.add_paragraph()
    heading(doc, "7.3 Monitoring Cadence", level=2, color=GRAY_900)
    cadence = [
        ("Weekly (Months 1–3)", "Review workflow execution logs; track hours saved vs. baseline."),
        ("Monthly (Months 4–12)", "Re-run ROI calculation with actual costs and savings; compare to model."),
        ("Quarterly (Year 2+)", "Full audit of automation health; identify new leakage points; update roadmap."),
    ]
    kv_table(doc, cadence)

    doc.add_page_break()


def section_appendix(doc, data: dict):
    """Appendix: Audit trace and LLM cost."""
    heading(doc, "Appendix A: Audit Trace", level=1, color=GRAY_900)
    add_horizontal_rule(doc)

    tasks = data.get("tasks", [])
    if tasks:
        rows = [("Task", "Status", "Confidence", "Completed At")]
        for t in tasks:
            rows.append((
                t.get("task_name", ""),
                t.get("status", "").upper(),
                f"{t.get('confidence_score', 'N/A')}/100" if t.get("confidence_score") else "—",
                t.get("completed_at", "—")[:19] if t.get("completed_at") else "In progress",
            ))
        table = doc.add_table(rows=len(rows), cols=4)
        table.style = 'Table Grid'
        for i, row_data in enumerate(rows):
            row = table.rows[i]
            for j, cell_text in enumerate(row_data):
                cell = row.cells[j]
                cell.text = cell_text
                for para in cell.paragraphs:
                    for run in para.runs:
                        run.font.size = Pt(9)
                        if i == 0:
                            run.font.bold = True
                            set_cell_bg(cell, 'F3F4F6')
    else:
        paragraph(doc, "No task records found.", color=GRAY_600)

    doc.add_paragraph()

    heading(doc, "Appendix B: LLM Cost and Audit Traceability", level=2, color=GRAY_900)
    cost = data.get("llm_cost", {})
    rows = [
        ("Total LLM Calls", str(cost.get("total_calls", 0))),
        ("Total LLM Cost", f"${cost.get('total_llm_cost', 0):.4f}"),
        ("Audit Date", datetime.now().strftime("%B %d, %Y %H:%M")),
        ("Report Version", f"v{data.get('version', 1)}"),
    ]
    kv_table(doc, rows)


# ─── Main Generator ─────────────────────────────────────────────────────────

def generate_report(project_id: str, output_path: str = None, version: int = 1):
    print(f"[Report Gen] Starting report generation for project: {project_id}")
    data = get_project_data(project_id)
    project = data["project"]

    # Create document
    doc = Document()

    # ── Document properties ──────────────────────────────────────────
    section = doc.sections[0]
    section.page_width  = Inches(8.5)
    section.page_height = Inches(11)
    section.left_margin   = Inches(1.2)
    section.right_margin  = Inches(1.2)
    section.top_margin    = Inches(1.0)
    section.bottom_margin = Inches(1.0)

    # ── Title Page ───────────────────────────────────────────────────
    doc.add_paragraph()
    doc.add_paragraph()
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run("SME AI OPPORTUNITY AUDIT")
    run.font.size = Pt(28)
    run.font.bold = True
    run.font.color.rgb = BRAND_600

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run("Operational Diagnostic Report")
    run.font.size = Pt(16)
    run.font.italic = True
    run.font.color.rgb = GRAY_600

    doc.add_paragraph()
    doc.add_paragraph()

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run(project["company_name"])
    run.font.size = Pt(20)
    run.font.bold = True
    run.font.color.rgb = GRAY_900

    doc.add_paragraph()

    meta_rows = [
        ("Prepared for", project["company_name"]),
        ("Industry", project.get("industry", "Not specified")),
        ("Employee count", project.get("employee_count_range", "N/A")),
        ("Audit date", datetime.now().strftime("%B %d, %Y")),
        ("Report version", f"v{version}"),
        ("Classification", "CONFIDENTIAL"),
    ]
    meta_table = doc.add_table(rows=len(meta_rows), cols=2)
    meta_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, (key, value) in enumerate(meta_rows):
        row = meta_table.rows[i]
        row.cells[0].text = key
        row.cells[1].text = str(value) if value is not None else "Not specified"
        row.cells[0].width = Inches(1.8)
        row.cells[1].width = Inches(3.5)
        for cell in row.cells:
            for para in cell.paragraphs:
                para.alignment = WD_ALIGN_PARAGRAPH.LEFT
                for run in para.runs:
                    run.font.size = Pt(10)
                    if cell == row.cells[0]:
                        run.font.bold = True
                        run.font.color.rgb = GRAY_600
                    else:
                        run.font.color.rgb = GRAY_900
        set_cell_bg(row.cells[0], 'F9FAFB')

    doc.add_page_break()

    # ── Executive Summary ────────────────────────────────────────────
    section_executive_summary(doc, data)

    # ── Current State ───────────────────────────────────────────────
    section_current_state(doc, data)

    # ── Financial Leakage ───────────────────────────────────────────
    section_financial_leakage(doc, data)

    # ── Opportunity Inventory ────────────────────────────────────────
    section_opportunity_inventory(doc, data)

    # ── Roadmap ─────────────────────────────────────────────────────
    section_roadmap(doc, data)

    # ── ROI Model ───────────────────────────────────────────────────
    section_roi_model(doc, data)

    # ── Governance ──────────────────────────────────────────────────
    section_governance(doc, data)

    # ── Appendix ────────────────────────────────────────────────────
    section_appendix(doc, data)

    # ── Save ────────────────────────────────────────────────────────
    if not output_path:
        company_slug = project["company_name"].lower().replace(" ", "-").replace(",", "")[:30]
        timestamp = datetime.now().strftime("%Y%m%d")
        output_dir = Path(f"/Users/root1/sme-audit-system/storage/{project['company_name'].replace(' ', '-')[:30]}")
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = str(output_dir / f"audit-report-{company_slug}-{timestamp}-v{version}.docx")

    doc.save(output_path)
    print(f"[Report Gen] ✓ Report saved to: {output_path}")
    return output_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate SME Audit Report DOCX")
    parser.add_argument("--project-id", required=True, help="Audit project UUID")
    parser.add_argument("--version", type=int, default=1, help="Report version number")
    parser.add_argument("--output", default=None, help="Output file path")
    args = parser.parse_args()

    try:
        path = generate_report(args.project_id, args.output, args.version)
        print(f"\n✓ SUCCESS: Report generated at {path}")
    except Exception as e:
        print(f"\n✗ ERROR: {e}")
        sys.exit(1)