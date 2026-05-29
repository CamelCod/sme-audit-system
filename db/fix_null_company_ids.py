#!/usr/bin/env python3
"""
Fix NULL company_id in audit_projects.

For each scheduled project with NULL company_id:
1. Extract company name from contact's work_email domain
2. Upsert company record
3. Update audit_projects.company_id
"""
import os, sys, re
sys.path.insert(0, '/Users/root1/foundation')

from foundation.components.directus import DirectusClient, DirectusError

def extract_company_from_email(email: str) -> str:
    """Extract company name from email domain."""
    if not email or '@' not in email:
        return 'Unknown Company'
    domain = email.split('@')[1].split('.')[0]
    # Clean up common patterns
    domain = domain.lower()
    # Remove common free email providers
    if domain in ('gmail', 'yahoo', 'hotmail', 'outlook', 'icloud', 'mail', 'test', 'example'):
        return 'Unknown Company'
    # Capitalize first letter of each word
    return re.sub(r'[^\w\s]', '', domain).title()

def main():
    dc = DirectusClient()

    # Get all scheduled projects with NULL company_id
    projects = dc.query('audit_projects', {
        'status': {'op': 'eq', 'value': 'scheduled'},
        'company_id': {'op': 'eq', 'value': None}
    }, fields='id,lead_id,contact_id')

    if not projects:
        print('No projects with NULL company_id found.')
        return

    print(f'Found {len(projects)} projects with NULL company_id')

    fixed = 0
    errors = 0

    for proj in projects:
        project_id = proj['id']
        lead_id = proj['lead_id']
        contact_id = proj['contact_id']

        # Get contact details
        contact = dc.get('contacts', contact_id, fields='id,full_name,work_email')
        if not contact:
            print(f'  Project {project_id}: contact {contact_id} not found, skipping')
            errors += 1
            continue

        work_email = contact.get('work_email', '')
        full_name = contact.get('full_name', 'Unknown')

        # Extract company name from email
        company_name = extract_company_from_email(work_email)
        print(f'  Project {project_id}: contact={full_name} email={work_email} -> company="{company_name}"')

        if company_name == 'Unknown Company':
            # Use a derived name from the full_name as fallback
            company_name = f"Company for {full_name}"
            print(f'    -> Using fallback name: "{company_name}"')

        # Upsert company
        try:
            company_rec = dc.upsert('companies',
                {'name': company_name},
                {'name': {'op': 'eq', 'value': company_name}}
            )
            company_id = company_rec.get('data', {}).get('id')
            if not company_id:
                print(f'    -> Failed to get company_id')
                errors += 1
                continue

 # Update audit_projects with company_id
            dc.update('audit_projects', project_id, {'company_id': company_id})
            print(f'    -> Fixed: company_id={company_id}')
            fixed += 1

        except DirectusError as e:
            print(f'    -> Error: {e}')
            errors += 1

    print(f'\nSummary: fixed={fixed}, errors={errors}')

if __name__ == '__main__':
    main()