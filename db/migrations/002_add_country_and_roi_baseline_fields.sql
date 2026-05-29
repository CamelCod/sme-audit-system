-- Migration: 002_add_country_and_roi_baseline_fields.sql
-- Date: 2026-05-29
-- Description: Add country field to companies + 8 ROI baseline columns to audit_projects

-- Task 2: Add country to companies
ALTER TABLE companies ADD COLUMN IF NOT EXISTS country VARCHAR(10) DEFAULT NULL;

-- Task 3: Add 8 ROI baseline columns to audit_projects
ALTER TABLE audit_projects ADD COLUMN IF NOT EXISTS avg_hourly_cost NUMERIC(10,2) DEFAULT NULL;
ALTER TABLE audit_projects ADD COLUMN IF NOT EXISTS affected_staff_count INTEGER DEFAULT NULL;
ALTER TABLE audit_projects ADD COLUMN IF NOT EXISTS hrs_lost_per_week NUMERIC(5,2) DEFAULT NULL;
ALTER TABLE audit_projects ADD COLUMN IF NOT EXISTS rework_cost_per_event NUMERIC(10,2) DEFAULT NULL;
ALTER TABLE audit_projects ADD COLUMN IF NOT EXISTS rework_freq VARCHAR(20) DEFAULT NULL;
ALTER TABLE audit_projects ADD COLUMN IF NOT EXISTS deals_lost_per_year INTEGER DEFAULT NULL;
ALTER TABLE audit_projects ADD COLUMN IF NOT EXISTS avg_deal_value NUMERIC(12,2) DEFAULT NULL;
ALTER TABLE audit_projects ADD COLUMN IF NOT EXISTS penalty_cost_per_year NUMERIC(12,2) DEFAULT NULL;