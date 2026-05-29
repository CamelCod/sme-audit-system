#!/usr/bin/env python3
"""
Update n8n workflow using n8n's internal workflow API via browser session.
Falls back to n8n's web-based workflow editor API which accepts form data.
"""
import json, subprocess, re

API_KEY = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJlZGJmMDEyOC05ZjlkLTRkNzItYjZkOS04N2JiZTBmMWFiMTYiLCJpc3MiOiJuOG4iLCJhdWQiOiJwdWJsaWMtYXBpIiwianRpIjoiNjVmMjY2MGUtOWUyNi00MzI5LWJlMGItMjEwYTU5YzJlMDJmIiwiaWF0IjoxNzc5OTgzODE2fQ.CDj2RYAxxTn7aGR_T65UVsR7pktjyEMKU2EzVt8_mxU"
WF_ID = "U2LRvPNrhIiGKwFM"

# ── Step 1: Fetch current workflow
result = subprocess.run(
    ['curl', '-s', f'http://localhost:5678/api/v1/workflows/{WF_ID}',
     '-H', f'X-N8N-API-KEY: {API_KEY}'],
    capture_output=True, text=True
)
workflow = json.loads(result.stdout)
print(f"Fetched: {workflow.get('name')} | {len(workflow['nodes'])} nodes | active={workflow.get('active')}")

# ── Step 2: Build updated workflow (add Code node + email connection)
#    Use n8n-nodes-base.code (built-in) with nodemailer to send email
#    This avoids needing a separate email node

# The existing 4 nodes + add Code node for email
new_nodes = workflow['nodes'] + [
    {
        "id": "code-email-node",
        "name": "Send Confirmation Email",
        "type": "n8n-nodes-base.code",
        "typeVersion": 2,
        "position": [1250, 200],
        "parameters": {
            "jsCode": (
                "// Send confirmation email using nodemailer (installed at /home/node/node_modules/nodemailer)\n"
                "const nodemailer = require('/home/node/node_modules/nodemailer');\n"
                "\n"
                "const transporter = nodemailer.createTransport({\n"
                "  host: 'smtp.gmail.com',\n"
                "  port: 587,\n"
                "  secure: false,\n"
                "  auth: {\n"
                "    user: 'aihamalhawar@gmail.com',\n"
                "    pass: 'YOUR_APP_PASSWORD'\n"  # Replace with actual Gmail App Password
                "  }\n"
                "});\n"
                "\n"
                "const toEmail = $input.item.json.body?.work_email || $input.item.json.body?.email || 'aihamalhawar@gmail.com';\n"
                "\n"
                "const html = `<h2>Your SME AI Opportunity Audit is Confirmed</h2>\n"
                "<p>Thank you. We've received your information and will begin within 2 business days.</p>\n"
                "<h3>What happens next:</h3>\n"
                "<ol>\n"
                "<li><strong>Within 24h:</strong> Secondary intake form arrives.</li>\n"
                "<li><strong>Day 2-3:</strong> 45-minute discovery call scheduled.</li>\n"
                "<li><strong>Day 14:</strong> Full written audit report delivered.</li>\n"
                "</ol>\n"
                "<p>Questions? Reply to this email.</p>\n"
                "<hr><p style='color:#666;font-size:12px;'>SME AI Opportunity Audit System</p>`;\n"
                "\n"
                "const mailOptions = {\n"
                "  from: 'SME Audit <aihamalhawar@gmail.com>',\n"
                "  to: toEmail,\n"
                "  subject: 'Your SME Audit is Confirmed — Next Steps',\n"
                "  html: html\n"
                "};\n"
                "\n"
                "const info = await transporter.sendMail(mailOptions);\n"
                "return [{json: {sent: true, messageId: info.messageId, to: toEmail}}];\n"
            )
        },
        "notes": "Sends email via nodemailer using system nodemailer package"
    }
]

# Update connections: last node → Code email node
workflow['nodes'] = new_nodes
workflow['connections'] = {
    "Webhook Trigger": {"main": [[{"node": "Create Contact", "type": "main", "index": 0}]]},
    "Create Contact": {"main": [[{"node": "Create Lead", "type": "main", "index": 0}]]},
    "Create Lead": {"main": [[{"node": "Create Audit Project", "type": "main", "index": 0}]]},
    "Create Audit Project": {"main": [[{"node": "Send Confirmation Email", "type": "main", "index": 0}]]},
    "Send Confirmation Email": {"main": [[]]},
}

print(f"Updated workflow: {len(workflow['nodes'])} nodes")
for n in workflow['nodes']:
    print(f"  - {n['name']} ({n['type']})")

# ── Step 3: Save and upload (nodes + connections only)
patch = {
    "name": workflow["name"],
    "nodes": workflow["nodes"],
    "connections": workflow["connections"],
    "settings": workflow.get("settings", {"executionOrder": "v1"}),
}

with open('/tmp/wf_update.json', 'w') as f:
    json.dump(patch, f)

result = subprocess.run(
    ['curl', '-s', '-X', 'PUT',
     f'http://localhost:5678/api/v1/workflows/{WF_ID}',
     '-H', f'X-N8N-API-KEY: {API_KEY}',
     '-H', 'Content-Type: application/json',
     '-d', json.dumps(patch)],
    capture_output=True, text=True
)
try:
    d = json.loads(result.stdout)
    if 'id' in d:
        print(f"\nSUCCESS: Workflow updated with {len(d.get('nodes',[]))} nodes")
    else:
        print(f"\nERROR: {d.get('message', d)}")
except:
    print(f"\nUnexpected response: {result.stdout[:400]}")