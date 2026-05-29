# Spike: E2E Client Cycle — Landing Page to Report Delivery

**Validates:** Complete client journey from form submission → Directus lead → coordinator audit → DOCX report → email delivery.

## Sub-spikes

| # | Question | Validates (Given/When/Then) | Risk |
|---|----------|----------------------------|------|
| S1 | Landing form submission | Given visitor submits form, when POST fires to /api/capture, then Directus gets contact + lead + audit_project | High |
| S2 | Coordinator audit run | Given new scheduled project exists, when coordinator.py runs, then bottlenecks + opportunities are written | High |
| S3 | Report DOCX generation | Given coordinator completed, when generate_report.py runs, then valid DOCX is produced | Medium |
| S4 | Full browser UI cycle | Given visitor navigates landing page, when they fill + submit form, then confirmation appears and data is in DB | Medium |

## Approach

Run S1-S3 via API/shell (fast, observable). Run S4 via browser automation.
Execute sequentially: S1 must pass before S2, S2 before S3.

## Success Criteria
- S1: Contact + lead + audit_project records exist in Directus/PostgreSQL
- S2: Bottlenecks and opportunities tables are populated for the test project
- S3: /tmp/e2e_report.docx is a valid DOCX (unzip -l shows word/document.xml)
- S4: Browser shows success message, data confirmed in DB
