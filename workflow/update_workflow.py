#!/usr/bin/env python3
"""Update n8n workflow to add email confirmation node."""
import json, subprocess, os

API_KEY = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJlZGJmMDEyOC05ZjlkLTRkNzItYjZkOS04N2JiZTBmMWFiMTYiLCJpc3MiOiJuOG4iLCJhdWQiOiJwdWJsaWMtYXBpIiwianRpIjoiNjVmMjY2MGUtOWUyNi00MzI5LWJlMGItMjEwYTU5YzJlMDJmIiwiaWF0IjoxNzc5OTgzODE2fQ.CDj2RYAxxTn7aGR_T65UVsR7pktjyEMKU2EzVt8_mxU"
WF_ID = "U2LRvPNrhIiGKwFM"

# Fetch current workflow
result = subprocess.run(
    ['curl', '-s', f'http://localhost:5678/api/v1/workflows/{WF_ID}',
     '-H', f'X-N8N-API-KEY: {API_KEY}'],
    capture_output=True, text=True
)
workflow = json.loads(result.stdout)
print(f"Fetched workflow: {workflow.get('name')}, nodes: {len(workflow.get('nodes',[]))}")

# Email confirmation node (using n8n-nodes-base.emailSend, typeVersion 2.2)
email_node = {
    "id": "email-confirmation-node",
    "name": "Send Confirmation Email",
    "type": "n8n-nodes-base.emailSend",
    "typeVersion": 2.2,
    "position": [1250, 200],
    "parameters": {
        "fromEmail": "aihamalhawar@gmail.com",
        "to": "{{ $json.body.work_email || $json.body.email }}",
        "subject": "Your SME Audit is Confirmed — Next Steps",
        "html": (
            "<html><body style='font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto;'>"
            "<h2 style='color: #1a1a2e;'>Your SME AI Opportunity Audit is Confirmed</h2>"
            "<p>Thank you for starting your audit. We've received your information and will begin within 2 business days.</p>"
            "<h3>What happens next:</h3>"
            "<ol>"
            "<li><strong>Within 24 hours:</strong> You'll receive a secondary intake form.</li>"
            "<li><strong>Day 2–3:</strong> We'll schedule a 45-minute discovery call.</li>"
            "<li><strong>Day 14:</strong> You'll receive your full written audit report.</li>"
            "</ol>"
            "<p>Questions? Reply to this email directly.</p>"
            "<hr><p style='color:#666;font-size:12px;'>SME AI Opportunity Audit System</p>"
            "</body></html>"
        )
    },
    "notes": "Sends confirmation to lead after audit project is created"
}

workflow['nodes'].append(email_node)

# Update connections: Create Audit Project → Email
workflow['connections'] = {
    "Webhook Trigger": {"main": [[{"node": "Create Contact", "type": "main", "index": 0}]]},
    "Create Contact":    {"main": [[{"node": "Create Lead",    "type": "main", "index": 0}]]},
    "Create Lead":       {"main": [[{"node": "Create Audit Project", "type": "main", "index": 0}]]},
    "Create Audit Project": {"main": [[{"node": "Send Confirmation Email", "type": "main", "index": 0}]]},
    "Send Confirmation Email": {"main": [[]]},
}

# Save to temp file
with open('/tmp/updated_workflow.json', 'w') as f:
    json.dump(workflow, f, indent=2)
print(f"Workflow saved with {len(workflow['nodes'])} nodes")

# Upload via n8n API
update_result = subprocess.run(
    ['curl', '-s', '-X', 'PUT',
     f'http://localhost:5678/api/v1/workflows/{WF_ID}',
     '-H', f'X-N8N-API-KEY: {API_KEY}',
     '-H', 'Content-Type: application/json',
     '-d', json.dumps(workflow)],
    capture_output=True, text=True
)
resp = update_result.stdout
try:
    d = json.loads(resp)
    print("Update success:", d.get('name', d.get('message', 'ok')))
except:
    print("Response:", resp[:300])