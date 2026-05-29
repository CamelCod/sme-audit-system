-- ─── SME AI Opportunity Audit System — PostgreSQL Schema ─────────────────────
-- Run this once on first startup via docker-entrypoint-initdb.d

BEGIN;

-- ── Extensions ────────────────────────────────────────────────────────────────
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- ── Enums ─────────────────────────────────────────────────────────────────────
CREATE TYPE user_role AS ENUM ('admin', 'consultant', 'client', 'viewer');
CREATE TYPE pipeline_stage AS ENUM (
  'new', 'qualified', 'audit_scheduled', 'intake_complete',
  'audit_in_progress', 'report_drafting', 'report_delivered',
  'follow_up', 'won', 'lost'
);
CREATE TYPE audit_status AS ENUM (
  'scheduled', 'intake', 'evidence_collection', 'synthesis',
  'report_drafting', 'review', 'delivered', 'archived'
);
CREATE TYPE bottleneck_type AS ENUM (
  'manual_data_entry', 'approval_delay', 'tool_silo',
  'sop_gap', 'error_rework', 'communication_gap', 'other'
);
CREATE TYPE severity AS ENUM ('low', 'medium', 'high', 'critical');
CREATE TYPE automation_level AS ENUM (
  'manual', 'partially_automated', 'mostly_automated', 'fully_automated'
);
CREATE TYPE opportunity_status AS ENUM (
  'identified', 'qualified', 'proposed', 'accepted', 'rejected', 'implemented'
);
CREATE TYPE task_status AS ENUM (
  'pending', 'in_progress', 'completed', 'failed', 'escalated'
);
CREATE TYPE lead_source AS ENUM ('linkedin', 'referral', 'organic', 'cold_outreach');

-- ── Companies ──────────────────────────────────────────────────────────────────
CREATE TABLE companies (
  id            UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  name          VARCHAR(255) NOT NULL,
  website       VARCHAR(255),
  employee_count_range VARCHAR(20) CHECK (employee_count_range IN ('10-20', '21-35', '36-50')),
  industry      VARCHAR(100),
  monthly_revenue_range VARCHAR(30),
  notes         TEXT,
  created_at    TIMESTAMPTZ DEFAULT NOW(),
  updated_at    TIMESTAMPTZ DEFAULT NOW()
);

CREATE UNIQUE INDEX companies_name_unique ON companies(lower(name));

-- ── Contacts ───────────────────────────────────────────────────────────────────
CREATE TABLE contacts (
  id            UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  company_id    UUID REFERENCES companies(id) ON DELETE SET NULL,
  full_name     VARCHAR(255) NOT NULL,
  work_email    VARCHAR(255) NOT NULL,
  job_title     VARCHAR(100),
  phone         VARCHAR(50),
  linkedin_url  VARCHAR(500),
  best_contact_time VARCHAR(100),
  created_at    TIMESTAMPTZ DEFAULT NOW(),
  updated_at    TIMESTAMPTZ DEFAULT NOW(),
  UNIQUE(work_email)
);

CREATE INDEX contacts_company_idx ON contacts(company_id);
CREATE INDEX contacts_email_idx ON contacts(work_email);

-- ── Leads ───────────────────────────────────────────────────────────────────────
CREATE TABLE leads (
  id                UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  contact_id        UUID REFERENCES contacts(id) ON DELETE SET NULL,
  source            lead_source DEFAULT 'linkedin',
  utm_source        VARCHAR(100),
  utm_campaign      VARCHAR(100),
  utm_content       VARCHAR(100),
  referrer_url      TEXT,
  pipeline_stage    pipeline_stage DEFAULT 'new',
  lost_reason       VARCHAR(100),
  converted_to_company_id UUID REFERENCES companies(id) ON DELETE SET NULL,
  created_at        TIMESTAMPTZ DEFAULT NOW(),
  updated_at        TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX leads_stage_idx ON leads(pipeline_stage);
CREATE INDEX leads_source_idx ON leads(source);
CREATE INDEX leads_created_idx ON leads(created_at DESC);

-- ── Form Submissions ────────────────────────────────────────────────────────────
CREATE TABLE form_submissions (
  id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  lead_id         UUID REFERENCES leads(id) ON DELETE CASCADE,
  form_name       VARCHAR(100) NOT NULL,
  submission_data JSONB NOT NULL,
  utm_params      JSONB,
  ip_address      VARCHAR(45),
  user_agent      TEXT,
  submitted_at    TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX form_submissions_lead_idx ON form_submissions(lead_id);
CREATE INDEX form_submissions_form_idx ON form_submissions(form_name);
CREATE INDEX form_submissions_submitted_idx ON form_submissions(submitted_at DESC);

-- ── Audit Projects ─────────────────────────────────────────────────────────────
CREATE TABLE audit_projects (
  id                    UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  company_id            UUID REFERENCES companies(id) ON DELETE CASCADE,
  lead_id               UUID REFERENCES leads(id) ON DELETE SET NULL,
  consultant_id         UUID,  -- references auth.users(id) when auth is configured
  status                audit_status DEFAULT 'scheduled',
  module_progress       JSONB DEFAULT '{}',
  started_at            TIMESTAMPTZ,
  target_completion_date DATE,
  completed_at          TIMESTAMPTZ,
  created_at            TIMESTAMPTZ DEFAULT NOW(),
  updated_at            TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX audit_projects_company_idx ON audit_projects(company_id);
CREATE INDEX audit_projects_status_idx ON audit_projects(status);
CREATE INDEX audit_projects_consultant_idx ON audit_projects(consultant_id);

-- ── Workflow Audits (Module 2 output) ──────────────────────────────────────────
CREATE TABLE workflow_audits (
  id                  UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  project_id          UUID REFERENCES audit_projects(id) ON DELETE CASCADE,
  workflow_name       VARCHAR(255) NOT NULL,
  workflow_description TEXT,
  stage               VARCHAR(100),
  frequency           VARCHAR(50),
  manual_hours_per_week NUMERIC(6,2),
  automation_level    automation_level DEFAULT 'manual',
  friction_notes     TEXT,
  evidence_files      JSONB DEFAULT '[]',
  created_at          TIMESTAMPTZ DEFAULT NOW(),
  updated_at          TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX workflow_audits_project_idx ON workflow_audits(project_id);

-- ── Bottlenecks (Module 3 output) ─────────────────────────────────────────────
CREATE TABLE bottlenecks (
  id                     UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  project_id             UUID REFERENCES audit_projects(id) ON DELETE CASCADE,
  workflow_audit_id      UUID REFERENCES workflow_audits(id) ON DELETE CASCADE,
  bottleneck_name        VARCHAR(255) NOT NULL,
  bottleneck_type         bottleneck_type,
  estimated_hours_per_week NUMERIC(6,2),
  estimated_hourly_cost  NUMERIC(8,2),
  estimated_annual_cost  NUMERIC(12,2),
  severity               severity DEFAULT 'medium',
  created_at             TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX bottlenecks_project_idx ON bottlenecks(project_id);
CREATE INDEX bottlenecks_severity_idx ON bottlenecks(severity);

-- ── Opportunities (Module 5 output) ───────────────────────────────────────────
CREATE TABLE opportunities (
  id                    UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  project_id            UUID REFERENCES audit_projects(id) ON DELETE CASCADE,
  bottleneck_id        UUID REFERENCES bottlenecks(id) ON DELETE SET NULL,
  opportunity_name      VARCHAR(255) NOT NULL,
  description           TEXT,
  ai_tool_category      VARCHAR(100),
  suggested_tools       JSONB DEFAULT '[]',
  implementation_complexity VARCHAR(20) DEFAULT 'medium',
  estimated_setup_hours NUMERIC(6,1),
  estimated_monthly_cost NUMERIC(10,2),
  estimated_annual_savings NUMERIC(12,2),
  payback_months        NUMERIC(4,1),
  roi_score             NUMERIC(4,1),
  ai_suitability_score  NUMERIC(3,0),
  priority_rank         INTEGER,
  status                opportunity_status DEFAULT 'identified',
  created_at            TIMESTAMPTZ DEFAULT NOW(),
  updated_at            TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX opportunities_project_idx ON opportunities(project_id);
CREATE INDEX opportunities_status_idx ON opportunities(status);
CREATE INDEX opportunities_payback_idx ON opportunities(payback_months);
CREATE INDEX opportunities_roi_idx ON opportunities(roi_score DESC);

-- ── ROI Models ─────────────────────────────────────────────────────────────────
CREATE TABLE roi_models (
  id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  project_id      UUID REFERENCES audit_projects(id) ON DELETE CASCADE,
  opportunity_id  UUID REFERENCES opportunities(id) ON DELETE CASCADE,
  model_name      VARCHAR(255),
  model_data      JSONB NOT NULL,
  created_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX roi_models_project_idx ON roi_models(project_id);

-- ── Reports ────────────────────────────────────────────────────────────────────
CREATE TABLE reports (
  id                  UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  project_id          UUID REFERENCES audit_projects(id) ON DELETE CASCADE,
  report_type         VARCHAR(50) DEFAULT 'executive_audit',
  version             INTEGER DEFAULT 1,
  file_path           VARCHAR(500),
  file_url            VARCHAR(500),
  generated_at        TIMESTAMPTZ,
  generated_by        VARCHAR(50) DEFAULT 'agent',
  reviewed_by_consultant BOOLEAN DEFAULT FALSE,
  delivered_to_client BOOLEAN DEFAULT FALSE,
  delivered_at        TIMESTAMPTZ,
  created_at          TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX reports_project_idx ON reports(project_id);

-- ── Audit Tasks ────────────────────────────────────────────────────────────────
CREATE TABLE audit_tasks (
  id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  project_id      UUID REFERENCES audit_projects(id) ON DELETE CASCADE,
  task_name       VARCHAR(255) NOT NULL,
  task_type       VARCHAR(50),
  assigned_agent  VARCHAR(100),
  status          task_status DEFAULT 'pending',
  priority        VARCHAR(20) DEFAULT 'medium',
  input_data      JSONB,
  output_data     JSONB,
  confidence_score NUMERIC(3,0),
  error_message   TEXT,
  started_at      TIMESTAMPTZ,
  completed_at    TIMESTAMPTZ,
  created_at      TIMESTAMPTZ DEFAULT NOW(),
  updated_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX audit_tasks_project_idx ON audit_tasks(project_id);
CREATE INDEX audit_tasks_status_idx ON audit_tasks(status);

-- ── Agent Logs ─────────────────────────────────────────────────────────────────
CREATE TABLE agent_logs (
  id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  project_id      UUID REFERENCES audit_projects(id) ON DELETE CASCADE,
  task_id         UUID REFERENCES audit_tasks(id) ON DELETE SET NULL,
  agent_name      VARCHAR(100) NOT NULL,
  action          VARCHAR(255) NOT NULL,
  llm_calls_used  INTEGER DEFAULT 0,
  tokens_used     INTEGER,
  cost_usd        NUMERIC(8,4),
  input_summary   JSONB,
  output_summary  JSONB,
  duration_ms     INTEGER,
  created_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX agent_logs_project_idx ON agent_logs(project_id);
CREATE INDEX agent_logs_created_idx ON agent_logs(created_at DESC);

-- ── Webhook Events ──────────────────────────────────────────────────────────────
CREATE TABLE webhook_events (
  id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  source          VARCHAR(100) NOT NULL,
  event_type      VARCHAR(100) NOT NULL,
  payload         JSONB NOT NULL,
  processed       BOOLEAN DEFAULT FALSE,
  processing_error TEXT,
  processed_at    TIMESTAMPTZ,
  created_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX webhook_events_source_idx ON webhook_events(source);
CREATE INDEX webhook_events_processed_idx ON webhook_events(processed);

-- ── Materialized Views ─────────────────────────────────────────────────────────
CREATE MATERIALIZED VIEW pipeline_summary AS
  SELECT
    pipeline_stage,
    COUNT(*) as count,
    COUNT(*) FILTER (WHERE updated_at > NOW() - INTERVAL '7 days') as recent_count,
    COUNT(*) FILTER (WHERE updated_at > NOW() - INTERVAL '30 days') as monthly_count
  FROM leads
  GROUP BY pipeline_stage;

CREATE UNIQUE INDEX pipeline_summary_stage_idx ON pipeline_summary(pipeline_stage);

CREATE MATERIALIZED VIEW opportunity_summary AS
  SELECT
    p.status,
    p.priority_rank,
    p.payback_months,
    p.roi_score,
    p.ai_suitability_score,
    p.estimated_annual_savings,
    a.company_id,
    a.id as project_id
  FROM opportunities p
  JOIN audit_projects a ON p.project_id = a.id;

CREATE INDEX opp_summary_status_idx ON opportunity_summary(status);
CREATE INDEX opp_summary_roi_idx ON opportunity_summary(roi_score DESC);

-- ── Seed Data: Admin User ───────────────────────────────────────────────────────
INSERT INTO contacts (id, full_name, work_email, job_title)
VALUES (
  uuid_generate_v4(),
  'System Admin',
  'admin@sme-audit.local',
  'Administrator'
);

-- ── Seed Data: Sample Lead ──────────────────────────────────────────────────────
INSERT INTO companies (id, name, industry, employee_count_range)
VALUES (
  uuid_generate_v4(),
  'Acme Manufacturing Co.',
  'Manufacturing',
  '21-35'
);

-- ── Triggers ──────────────────────────────────────────────────────────────────
CREATE OR REPLACE FUNCTION update_updated_at()
RETURNS TRIGGER AS $$
BEGIN
  NEW.updated_at = NOW();
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_companies_updated_at     BEFORE UPDATE ON companies       FOR EACH ROW EXECUTE FUNCTION update_updated_at();
CREATE TRIGGER trg_contacts_updated_at     BEFORE UPDATE ON contacts       FOR EACH ROW EXECUTE FUNCTION update_updated_at();
CREATE TRIGGER trg_leads_updated_at       BEFORE UPDATE ON leads         FOR EACH ROW EXECUTE FUNCTION update_updated_at();
CREATE TRIGGER trg_audit_projects_updated_at BEFORE UPDATE ON audit_projects FOR EACH ROW EXECUTE FUNCTION update_updated_at();
CREATE TRIGGER trg_workflow_audits_updated_at BEFORE UPDATE ON workflow_audits FOR EACH ROW EXECUTE FUNCTION update_updated_at();
CREATE TRIGGER trg_opportunities_updated_at BEFORE UPDATE ON opportunities FOR EACH ROW EXECUTE FUNCTION update_updated_at();
CREATE TRIGGER trg_audit_tasks_updated_at BEFORE UPDATE ON audit_tasks   FOR EACH ROW EXECUTE FUNCTION update_updated_at();

COMMIT;