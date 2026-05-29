#!/usr/bin/env python3
"""Update n8n workflow — minimal patch (nodes + connections only)."""
import json, subprocess

API_KEY = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJlZGJmMDEyOC05ZjlkLTRkNzItYjZkOS04N2JiZTBmMWFiMTYiLCJpc3MiOiJuOG4iLCJhdWQiOiJwdWJsaWMtYXBpIiwianRpIjoiNjVmMjY2MGUtOWUyNi00MzI5LWJlMGItMjEwYTU5YzJlMDJmIiwiaWF0IjoxNzc5OTgzODE2fQ.CDj2RYAxxTn7aGR_T65UVsR7pktjyEMKU2EzVt8_mxU"
WF_ID = "U2LRvPNrhIiGKwFM"

# Fetch current workflow
result = subprocess.run(
    ['curl', '-s', f'http://localhost:5678/api/v1/workflows/{WF_ID}',
     '-H', f'X-N8N-API-KEY: {API_KEY}'],
    capture_output=True, text=True
)
workflow = json.loads(result.stdout)
print(f"Original: {len(workflow['nodes'])} nodes")

# Add email node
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
            "<h2>Your SME AI Opportunity Audit is Confirmed</h2>"
            "<p>Thank you. We've received your information and will begin within 2 business days.</p>"
            "<h3>What happens next:</h3>"
            "<ol>"
            "<li><strong>Within 24h:</strong> Secondary intake form arrives.</li>"
            "<li><strong>Day 2-3:</strong> 45-minute discovery call scheduled.</li>"
            "<li><strong>Day 14:</strong> Full written audit report delivered.</li>"
            "</ol>"
            "<p>Questions? Reply to this email.</p>"
            "<hr><p style='color:#666;font-size:12px;'>SME AI Opportunity Audit System</p>"
        )
    }
}
workflow['nodes'].append(email_node)

# Update connections
workflow['connections'] = {
    "Webhook Trigger": {"main": [[{"node": "Create Contact", "type": "main", "index": 0}]]},
    "Create Contact":    {"main": [[{"node": "Create Lead",    "type": "main", "index": 0}]]},
    "Create Lead":       {"main": [[{"node": "Create Audit Project", "type": "main", "index": 0}]]},
    "Create Audit Project": {"main": [[{"node": "Send Confirmation Email", "type": "main", "index": 0}]]},
    "Send Confirmation Email": {"main": [[]]},
}

# Build minimal patch payload — only fields n8n API accepts on PUT update
patch_payload = {
    "name": workflow["name"],
    "nodes": workflow["nodes"],
    "connections": workflow["connections"],
    "settings": workflow.get("settings", {"executionOrder": "v1"}),
}

with open('/tmp/workflow_patch.json', 'w') as f:
    json.dump(patch_payload, f, indent=2)

result = subprocess.run(
    ['curl', '-s', '-X', 'PUT',
     f'http://localhost:5678/api/v1/workflows/{WF_ID}',
     '-H', f'X-N8N-API-KEY: {API_KEY}',
     '-H', 'Content-Type: application/json',
     '-d', json.dumps(patch_payload)],
    capture_output=True, text=True
)
try:
    d = json.loads(result.stdout)
    msg = d.get('message', '') or str(d.get('error', '')) or 'ok'
    print("Update:", msg)
    if 'id' in d:
        print("Success! Workflow updated with", len(d.get('nodes',[])), "nodes")
except:
    print("Raw:", result.stdout[:400])