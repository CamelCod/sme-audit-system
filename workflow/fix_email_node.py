#!/usr/bin/env python3
"""Fix: replace broken emailSend node OR add Code node with working nodemailer."""
import json, subprocess

API_KEY = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJlZGJmMDEyOC05ZjlkLTRkNzItYjZkOS04N2JiZTBmMWFiMTYiLCJpc3MiOiJuOG4iLCJhdWQiOiJwdWJsaWMtYXBpIiwianRpIjoiNjVmMjY2MGUtOWUyNi00MzI5LWJlMGItMjEwYTU5YzJlMDJmIiwiaWF0IjoxNzc5OTgzODE2fQ.CDj2RYAxxTn7aGR_T65UVsR7pktjyEMKU2EzVt8_mxU"
WF_ID = "U2LRvPNrhIiGKwFM"

r = subprocess.run(['curl', '-s', f'http://localhost:5678/api/v1/workflows/{WF_ID}',
                    '-H', f'X-N8N-API-KEY: {API_KEY}'], capture_output=True, text=True)
wf = json.loads(r.stdout)
print(f"Current: {len(wf['nodes'])} nodes")
for n in wf['nodes']:
    print(f"  {n['name']} | {n['type']}")

# The working Code node with nodemailer
email_code_node = {
    "id": "email-confirmation-node",
    "name": "Send Confirmation Email",
    "type": "n8n-nodes-base.code",
    "typeVersion": 2,
    "position": [1250, 200],
    "parameters": {
        "jsCode": (
            "const nodemailer = require('/home/node/node_modules/nodemailer');\n"
            "const item = $input.item.json;\n"
            "const body = item.body || {};\n"
            "const toEmail = body.work_email || body.email || 'aihamalhawar@gmail.com';\n"
            "const fullName = body.full_name || 'there';\n"
            "const transporter = nodemailer.createTransport({\n"
            "  host: 'smtp.gmail.com',\n"
            "  port: 587,\n"
            "  secure: false,\n"
            "  auth: {\n"
            "    user: 'aihamalhawar@gmail.com',\n"
            "    pass: 'YOUR_GMAIL_APP_PASSWORD'\n"
            "  }\n"
            "});\n"
            "const html = '<h2>Your SME AI Opportunity Audit is Confirmed</h2><p>Hi <strong>' + fullName + '</strong>,</p><p>Thank you. We have received your information and will begin within 2 business days.</p><h3>Next steps:</h3><ol><li><strong>Within 24h:</strong> Secondary intake form arrives.</li><li><strong>Day 2-3:</strong> 45-minute discovery call.</li><li><strong>Day 14:</strong> Full written audit report delivered.</li></ol><p>Questions? Reply to this email.</p><hr><p style=\"color:#666;font-size:12px;\">SME AI Opportunity Audit System</p>';\n"
            "try {\n"
            "  const info = await transporter.sendMail({\n"
            "    from: 'SME Audit <aihamalhawar@gmail.com>',\n"
            "    to: toEmail,\n"
            "    subject: 'Your SME Audit is Confirmed',\n"
            "    html: html\n"
            "  });\n"
            "  return [{json: {sent: true, messageId: info.messageId, to: toEmail}}];\n"
            "} catch (err) {\n"
            "  return [{json: {sent: false, error: err.message, to: toEmail}}];\n"
            "}\n"
        )
    },
    "notes": "nodemailer from /home/node/node_modules. Replace YOUR_GMAIL_APP_PASSWORD with real Gmail App Password."
}

# Build new node list
new_nodes = []
replaced = False
for n in wf['nodes']:
    if n['type'] == 'n8n-nodes-base.emailSend':
        print(f"Replacing broken emailSend: {n['name']}")
        new_nodes.append(email_code_node)
        replaced = True
    else:
        new_nodes.append(n)

if not replaced:
    print("Adding Code email node after Create Audit Project")
    new_nodes.append(email_code_node)

print(f"New node count: {len(new_nodes)}")

# Rebuild connections
wf['nodes'] = new_nodes
wf['connections'] = {
    "Webhook Trigger":        {"main": [[{"node": "Create Contact",            "type": "main", "index": 0}]]},
    "Create Contact":           {"main": [[{"node": "Create Lead",               "type": "main", "index": 0}]]},
    "Create Lead":              {"main": [[{"node": "Create Audit Project",     "type": "main", "index": 0}]]},
    "Create Audit Project":     {"main": [[{"node": "Send Confirmation Email",  "type": "main", "index": 0}]]},
    "Send Confirmation Email": {"main": [[]]},
}

patch = {
    "name": wf["name"],
    "nodes": wf["nodes"],
    "connections": wf["connections"],
    "settings": wf.get("settings", {"executionOrder": "v1"}),
}

r2 = subprocess.run(['curl', '-s', '-X', 'PUT',
                     f'http://localhost:5678/api/v1/workflows/{WF_ID}',
                     '-H', f'X-N8N-API-KEY: {API_KEY}',
                     '-H', 'Content-Type: application/json',
                     '-d', json.dumps(patch)], capture_output=True, text=True)
try:
    d = json.loads(r2.stdout)
    if 'id' in d:
        print(f"\nSUCCESS: {len(d.get('nodes',[]))} nodes deployed")
        for n in d.get('nodes',[]):
            print(f"  ✓ {n['name']} ({n['type'].split('.')[-1]})")
        print("\nWorkflow connections:")
        for src, v in d.get('connections',{}).items():
            for _, outs in v.items():
                targets = [t['node'] for t in outs[0]]
                print(f"  {src} → {targets}")
    else:
        print(f"FAILED: {d}")
except Exception as e:
    print(f"Parse error: {e} | {r2.stdout[:300]}")