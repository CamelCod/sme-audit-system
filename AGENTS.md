# AI Agent Instructions for SME Audit System

This document guides AI agents through the codebase, development workflow, and contribution patterns.

## Project Overview

**SME AI Opportunity Audit System** — A full-stack platform that orchestrates multi-agent LLM audits of small-to-medium enterprises to identify operational inefficiencies ("cash leakage") and quantify automation ROI. Generates boardroom-ready DOCX reports with ranked recommendations.

- **Backend:** Python + LangGraph (multi-agent orchestration)
- **Frontend:** Next.js 14 (React 18 + TypeScript)
- **Database:** PostgreSQL 16 with JSONB metadata
- **Workflow Automation:** n8n (self-hosted) + Make.com (optional)
- **Admin:** Directus (headless CMS + REST API)
- **Deployment:** Docker Compose (multi-service orchestration)

---

## Getting Started

### Prerequisites
- Docker + Docker Compose v2.20+
- Python 3.12+
- Bash shell

### Quick Start
```bash
# Clone and setup entire stack
bash setup.sh

# Verify services (should all be healthy)
docker compose ps

# Check environment variables
cat .env  # Must include OPENROUTER_API_KEY or ANTHROPIC_API_KEY
```

**Key Service Ports:**
| Service | Port | URL |
|---------|------|-----|
| Landing Page (Next.js) | 3000 | http://localhost:3000 |
| OpnForm | 3010 | http://localhost:3010 |
| Directus (Admin) | 3020 | http://localhost:3020 |
| MinIO (Storage) | 3030 | http://localhost:3030 |
| n8n (Workflows) | 5678 | http://localhost:5678 |
| PostgreSQL | 5432 | localhost:5432 |

---

## Core Architecture

### The Audit Workflow (LangGraph State Machine)

`agent/coordinator.py` implements a **6-module sequential audit** as a directed graph:

```
[Intake] → [Workflow Mapping] → [Bottleneck Analysis] 
           ↓
       [Leakage Scoring] → [Opportunity Identification] → [Report Generation]
```

**Each module is a node function that:**
1. Receives the current audit state (company context, prior analysis)
2. Constructs a system prompt with instructions
3. Calls the LLM (OpenRouter or Anthropic)
4. Extracts JSON from response using `extract_json.py`
5. Persists results to PostgreSQL
6. Returns updated state

**Key Code Sections:**
- **Graph builder:** `coordinator.py:668–701` (state graph definition, conditional edges)
- **Node functions:** `coordinator.py:385–616` (Intake, WorkflowMapping, BottleneckAnalysis, etc.)
- **State definition:** `coordinator.py:60–95` (TypedDict for audit state)
- **LLM factory:** `coordinator.py:44–64` (supports OpenRouter, Anthropic)

### Database Schema

`db/init.sql` (290+ lines) defines the persistent audit data model:

**Audit Pipeline:**
- `companies` — Client organizational context
- `audit_projects` — Individual audit runs (intake → completion)
- `workflow_audits` — Mapped operational workflows
- `bottlenecks` — Identified friction points (severity enum: CRITICAL, HIGH, MEDIUM, LOW)
- `opportunities` — Automation recommendations (status enum: IDENTIFIED, VALIDATED, REJECTED, APPROVED)

**Execution Tracking:**
- `agent_logs` — Every LLM call (module, tokens, cost, response)
- `audit_tasks` — Task-level metadata (confidence scores, input/output snapshots)

**Integrations:**
- `leads`, `webhook_events` — Lead capture + external API callbacks
- `reports` — Generated DOCX metadata

**Enums:**
```sql
CREATE TYPE audit_status AS ENUM ('intake', 'in_progress', 'review', 'approved', 'rejected', 'archived');
CREATE TYPE bottleneck_type AS ENUM ('process_inefficiency', 'skill_gap', 'tool_limitation', 'workflow_bottleneck', 'data_quality');
CREATE TYPE opportunity_status AS ENUM ('identified', 'validated', 'rejected', 'approved', 'archived');
CREATE TYPE severity AS ENUM ('critical', 'high', 'medium', 'low');
```

### Report Generation

`reports/generate_report.py` (500+ lines):
- Fetches audit data from PostgreSQL
- Builds **styled DOCX** with brand colors (Indigo/Gray palette)
- Includes tables (bottlenecks, opportunities), summaries, ROI models
- Outputs to filesystem or MinIO (S3-compatible storage)

**Key Functions:**
- `fetch_audit_data(project_id)` — Query all audit tables
- `build_docx_report(data, template_path)` — Assemble DOCX with Jinja2 templating
- `add_section_with_styling(doc, title, content, color)` — Apply brand colors
- `estimate_roi(opportunity)` — Payback period calculation

---

## Development Workflows

### Running the Full Audit Pipeline

```bash
# 1. Create a new audit project (insert into DB)
# SQLite query (or use Directus UI at http://localhost:3020):
INSERT INTO companies (name, employees, industry) VALUES ('Acme Corp', 30, 'SaaS');
INSERT INTO audit_projects (company_id, status) VALUES (<company_id>, 'intake');

# 2. Run the coordinator agent
cd agent
python coordinator.py --project-id <project_uuid> \
  --intake-summary "30-person SaaS startup, manual invoicing, fragmented tools"

# 3. Monitor logs
docker compose logs -f

# 4. Check results in DB
psql postgresql://sme_admin:$POSTGRES_PASSWORD@localhost/sme_audit
SELECT * FROM audit_projects WHERE id = <project_uuid>\gx
SELECT * FROM opportunities WHERE project_id = <project_uuid> ORDER BY roi_score DESC;

# 5. Generate report
cd reports
python generate_report.py --project-id <project_uuid> --output ./report.docx
```

### Extending the Audit with a New Module

To add a 7th audit module (e.g., "Security Assessment"):

**1. Add database table:**
```sql
CREATE TABLE security_assessments (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  project_id UUID NOT NULL REFERENCES audit_projects(id) ON DELETE CASCADE,
  vulnerabilities JSONB NOT NULL,
  compliance_gaps TEXT[],
  risk_score FLOAT,
  created_at TIMESTAMPTZ DEFAULT now()
);
```

**2. Define node function in `coordinator.py`:**
```python
def node_security_assessment(state: AuditState) -> AuditState:
    project_id = state["project_id"]
    
    # Construct prompt
    prompt = f"""
    Analyze security risks for {state['company_name']} ({state['employees']} staff).
    Current tech stack: {state['current_tools']}
    
    Identify:
    1. Top 5 security vulnerabilities
    2. Compliance gaps (SOC2, GDPR, etc.)
    3. Risk score (0-100)
    
    Output JSON with keys: vulnerabilities, compliance_gaps, risk_score
    """
    
    # Call LLM
    response = llm.invoke([
        {"role": "system", "content": "You are a security auditor."},
        {"role": "user", "content": prompt}
    ])
    
    # Extract and persist
    data = extract_json(response.content)
    cursor.execute("""
      INSERT INTO security_assessments (project_id, vulnerabilities, compliance_gaps, risk_score)
      VALUES (%s, %s, %s, %s)
    """, (project_id, json.dumps(data["vulnerabilities"]), data["compliance_gaps"], data["risk_score"]))
    db.commit()
    
    state["security_data"] = data
    return state

# Add to graph
graph.add_node("security_assessment", node_security_assessment)
graph.add_edge("bottleneck_analysis", "security_assessment")
graph.add_edge("security_assessment", "leakage_scoring")  # or end node
```

**3. Update report generator** to include new section.

---

## Code Patterns & Conventions

### Database Queries (Always Parametrized)

✅ **Good:**
```python
cursor.execute("SELECT * FROM audit_projects WHERE id = %s", (project_id,))
```

❌ **Bad:**
```python
cursor.execute(f"SELECT * FROM audit_projects WHERE id = '{project_id}'")  # SQL injection!
```

### JSON Extraction from LLM Responses

Use `extract_json.py` for robust parsing:

```python
from extract_json import extract_json

response = llm.invoke([...])
try:
    data = extract_json(response.content)
    # data is now a dict
except ValueError as e:
    logger.error(f"Failed to parse LLM response: {e}")
    data = {"error": "parse_failed"}
```

**Why:** LLMs sometimes wrap JSON in markdown, add trailing commas, or output partial structs. `extract_json()` handles these edge cases.

### Environment-Based LLM Selection

```python
def get_llm():
    if os.environ.get("LLM_PROVIDER") == "openrouter":
        return ChatOpenAI(
            model="anthropic/claude-sonnet-4",
            api_key=os.environ["OPENROUTER_API_KEY"],
            base_url="https://openrouter.io/api/v1"
        )
    else:
        return ChatAnthropic(model="claude-3-5-sonnet-20241022")
```

Add to `.env`:
```
LLM_PROVIDER=openrouter  # or anthropic
OPENROUTER_API_KEY=sk-...
```

### Logging LLM Calls to Audit Trail

```python
def log_llm_call(project_id, module_name, tokens_in, tokens_out, cost_usd, response_preview):
    cursor.execute("""
      INSERT INTO agent_logs (project_id, module, tokens_in, tokens_out, cost_usd, response_preview)
      VALUES (%s, %s, %s, %s, %s, %s)
    """, (project_id, module_name, tokens_in, tokens_out, cost_usd, response_preview))
    db.commit()
```

Call after each LLM invocation to track cost/performance.

### DOCX Styling (Brand Colors)

```python
from docx.shared import Pt, RGBColor, Inches

# Brand palette
INDIGO = RGBColor(79, 70, 229)    # Indigo-600
GRAY = RGBColor(107, 114, 128)    # Gray-600
RED = RGBColor(220, 38, 38)       # Red-600 for severity

def add_styled_heading(doc, text, level, color=INDIGO):
    heading = doc.add_heading(text, level=level)
    for run in heading.runs:
        run.font.color.rgb = color
    return heading
```

---

## Testing & Validation

### Manual Testing Checklist

- [ ] **Setup:** Run `bash setup.sh` → all services healthy
- [ ] **Database:** `psql` connects with correct credentials, schema loaded
- [ ] **Audit Flow:** Run coordinator → project state progresses through modules
- [ ] **Report:** Generated DOCX has sections, styling, correct data
- [ ] **API:** Lead capture endpoint returns 200
- [ ] **n8n Workflow:** Form submission → Directus contact created

### Debugging Tips

```bash
# View live logs
docker compose logs -f coordinator  # (if containerized agent)

# Connect to DB directly
psql postgresql://sme_admin:$POSTGRES_PASSWORD@localhost/sme_audit

# Check LLM cost tracking
SELECT module, SUM(cost_usd) FROM agent_logs WHERE project_id = <uuid> GROUP BY module;

# Restart all services
docker compose down && docker compose up -d

# Inspect n8n workflow
curl http://localhost:5678/rest/workflows -u "admin:$N8N_PASSWORD"
```

---

## File Organization

```
sme-audit-system/
├── agent/                    # LangGraph coordinator + helpers
│   ├── coordinator.py        # Main audit state machine (668 lines)
│   ├── extract_json.py       # Robust JSON parsing from LLM
│   └── requirements.txt       # Agent dependencies
├── reports/
│   ├── generate_report.py    # DOCX assembly from audit data
│   └── generate_report.py.j2 # Jinja2 template (if used)
├── db/
│   ├── init.sql              # PostgreSQL schema + enums
│   ├── bootstrap_directus.py # Create Directus admin
│   └── setup_directus.py     # Configure Directus collections
├── landing-page/             # Next.js frontend (lead capture form)
├── forms/                    # OpnForm integration (placeholder)
├── workflow/                 # n8n workflows (JSON definitions)
├── admin/                    # Admin panel (via Directus)
├── docker-compose.yml        # Multi-service orchestration
├── setup.sh                  # Full stack setup script
├── requirements.txt          # Root Python dependencies
├── .env.example              # Environment template
└── AGENTS.md                 # This file
```

---

## Common Tasks

### Add a New Database Table

1. Add to `db/init.sql` with proper constraints:
   ```sql
   CREATE TABLE new_feature (
     id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
     project_id UUID NOT NULL REFERENCES audit_projects(id) ON DELETE CASCADE,
     data JSONB NOT NULL,
     created_at TIMESTAMPTZ DEFAULT now()
   );
   ```

2. Restart PostgreSQL to apply:
   ```bash
   docker compose down postgres
   docker compose up -d postgres
   ```

3. Update Python code to interact with the table.

### Deploy a New n8n Workflow

1. Export from n8n UI (Workflow → Export)
2. Save to `workflow/<name>.json`
3. Update `setup.sh` to import it:
   ```bash
   curl -X POST http://localhost:5678/rest/workflows \
     -H "Content-Type: application/json" \
     -u "admin:$N8N_PASSWORD" \
     -d @workflow/<name>.json
   ```
4. Re-run setup or manually curl.

### Add a New API Endpoint

FastAPI relay is at `lead_capture_relay.py`. Example:

```python
from fastapi import FastAPI, HTTPException

app = FastAPI()

@app.post("/new-endpoint")
async def new_endpoint(payload: dict):
    # Validate payload
    if not payload.get("required_field"):
        raise HTTPException(status_code=400, detail="Missing required_field")
    
    # Process (e.g., persist to DB, call external API)
    # ...
    
    return {"status": "ok", "id": <id>}
```

Start service:
```bash
python lead_capture_relay.py  # Runs on port 3002
```

---

## Performance Considerations

### LLM Call Costs

OpenRouter pricing (~0.01 USD per 1M tokens):
- **Intake module:** ~2,000 tokens → $0.00002
- **Full audit (6 modules):** ~15,000 tokens → $0.00015 per project
- **Expensive modules:** Bottleneck Analysis (detailed analysis)

**Optimization:**
- Cache prompts for similar clients
- Use lower-cost models (Llama 2) for initial screening
- Batch multiple companies if possible

### Database Performance

PostgreSQL indexes on common queries:
```sql
CREATE INDEX idx_audit_projects_status ON audit_projects(status);
CREATE INDEX idx_opportunities_roi_score ON opportunities(roi_score DESC);
CREATE INDEX idx_agent_logs_project_id ON agent_logs(project_id);
```

### Frontend Load

Next.js is statically pre-rendered. Dynamic routes (`/audit/[id]`) use revalidation.

---

## Troubleshooting

| Issue | Solution |
|-------|----------|
| **PostgreSQL won't start** | Check `POSTGRES_PASSWORD` in `.env`; ensure port 5432 is free. `docker compose logs postgres` |
| **LLM API errors** | Verify `OPENROUTER_API_KEY` or `ANTHROPIC_API_KEY` in `.env`. Check account balance/quota. |
| **n8n workflow not importing** | Ensure n8n is running (`docker compose ps`). Check n8n password in `.env`. |
| **JSON extraction fails** | Inspect raw LLM response in `agent_logs` table. May need to adjust prompt or fallback logic. |
| **Report not generating** | Verify audit data exists in all required tables. Check `generate_report.py` logs. |
| **Form submission lost** | Check `webhook_events` table for unprocessed events. Verify Directus is accessible. |

---

## Contributing

### Making Code Changes

1. **Branch:** Create feature branch from `main` (e.g., `feature/security-audit`)
2. **Code:** Follow Python conventions (parametrized queries, robust JSON handling, logging)
3. **Test:** Manual testing checklist above
4. **Commit:** Clear messages (e.g., "Add security assessment module to coordinator")
5. **PR:** Link to any issues; describe changes

### Adding Tests

Currently no automated tests. For new features:
- Add doctest examples to functions
- Document manual test steps in comments
- Consider pytest if codebase grows

### Documentation

- Update AGENTS.md when adding modules or changing workflows
- Add inline comments for complex logic (LLM extraction, scoring algorithms)
- Keep `.env.example` in sync with required variables

---

## Resources

- **LangGraph docs:** https://langchain-ai.github.io/langgraph/
- **PostgreSQL docs:** https://www.postgresql.org/docs/16/
- **n8n docs:** https://docs.n8n.io/
- **Directus docs:** https://docs.directus.io/
- **Next.js docs:** https://nextjs.org/docs

---

**Last updated:** 2024  
**Maintained by:** SME Audit System Team
