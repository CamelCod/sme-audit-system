-- Migration: Add discovery_data JSONB and discovery_completed_at to audit_projects
-- Created: 2026-05-29
-- Description: Store full 4-phase discovery form payload and completion timestamp

ALTER TABLE audit_projects
  ADD COLUMN IF NOT EXISTS discovery_data JSONB DEFAULT NULL,
  ADD COLUMN IF NOT EXISTS discovery_completed_at TIMESTAMPTZ DEFAULT NULL;

COMMENT ON COLUMN audit_projects.discovery_data IS 'Full 4-phase discovery form payload';
COMMENT ON COLUMN audit_projects.discovery_completed_at IS 'Timestamp when discovery form was completed';