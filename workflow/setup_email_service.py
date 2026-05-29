#!/usr/bin/env python3
"""Build email microservice + update n8n HTTP Request node to send emails.
Strategy: Replace the crashing Code node with an HTTP Request node.
The email is sent by a Python FastAPI service running on port 3001.
"""
import json, subprocess, time

API_KEY = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJlZGJmMDEyOC05ZjlkLTRkNzItYjZkOS04N2JiZTBmMWFiMTYiLCJpc3MiOiJuOG4iLCJhdWQiOiJwdWJsaWMtYXBpIiwianRpIjoiNjVmMjY2MGUtOWUyNi00MzI5LWJlMGItMjEwYTU5YzJlMDJmIiwiaWF0IjoxNzc5OTgzODE2fQ.CDj2RYAxxTn7aGR_T65UVsR7pktjyEMKU2EzVt8_mxU"
WF_ID = "U2LRvPNrhIiGKwFM"

EMAIL_SERVICE_CODE = (
    '#!/usr/bin/env python3\n'
    '"""Minimal email relay: POST /send -> Gmail SMTP."""\n'
    'from fastapi import FastAPI, HTTPException\n'
    'from pydantic import BaseModel\n'
    'import uvicorn, smtplib\n'
    'from email.mime.text import MIMEText\n'
    'from email.mime.multipart import MIMEMultipart\n'
    '\n'
    'app = FastAPI()\n'
    '\n'
    'HTML_TEMPLATE = """\n'
    '<h2>Your SME AI Opportunity Audit is Confirmed</h2>\n'
    '<p>Hi <strong>{name}</strong>,</p>\n'
    '<p>Thank you for starting your SME AI Opportunity Audit. We have received your information and our team will begin the assessment within <strong>2 business days</strong>.</p>\n'
    '<h3>What happens next:</h3>\n'
    '<ol>\n'
    '<li><strong>Within 24 hours:</strong> You will receive a secondary intake form.</li>\n'
    '<li><strong>Day 2-3:</strong> We will schedule a 45-minute discovery call.</li>\n'
    '<li><strong>Day 14:</strong> You will receive your full written audit report.</li>\n'
    '</ol>\n'
    '<p>Questions? Reply to this email directly.</p>\n'
    '<hr>\n'
    '<p style="color:#666;font-size:12px;">SME AI Opportunity Audit System</p>\n'
    '"""\n'
    '\n'
    'class SendRequest(BaseModel):\n'
    '    to_email: str\n'
    '    full_name: str = "there"\n'
    '    subject: str = "Your SME Audit is Confirmed"\n'
    '\n'
    '@app.post("/send")\n'
    'async def send_email(req: SendRequest):\n'
    '    msg = MIMEMultipart("html")\n'
    '    msg["Subject"] = req.subject\n'
    '    msg["From"] = "SME Audit <aihamalhawar@gmail.com>"\n'
    '    msg["To"] = req.to_email\n'
    '    html = HTML_TEMPLATE.format(name=req.full_name)\n'
    '    msg.attach(MIMEText(html, "html"))\n'
    '    try:\n'
    '        with smtplib.SMTP("smtp.gmail.com", 587) as server:\n'
    '            server.ehlo(); server.starttls(); server.ehlo()\n'
    '            server.login("aihamalhawar@gmail.com", "YOUR_GMAIL_APP_PASSWORD")\n'
    '            server.sendmail("aihamalhawar@gmail.com", [req.to_email], msg.as_string())\n'
    '        return {"sent": True, "to": req.to_email}\n'
    '    except Exception as e:\n'
    '        return {"sent": False, "error": str(e), "to": req.to_email}\n'
    '\n'
    'if __name__ == "__main__":\n'
    '    uvicorn.run(app, host="0.0.0.0", port=3001, log_level="error")\n'
)

with open('/Users/root1/sme-audit-system/email_service.py', 'w') as f:
    f.write(EMAIL_SERVICE_CODE)
print("[OK] Email service written")

# Check if already running
r_check = subprocess.run(['curl', '-s', '-o', '/dev/null', '-w', '%{http_code}',
                          'http://localhost:3001/docs'], capture_output=True, text=True)
if r_check.stdout.strip() == '200':
    print("[OK] Email service already on :3001")
else:
    print("[START] Email service on :3001...")
    subprocess.Popen(
        ['python3', '/Users/root1/sme-audit-system/email_service.py'],
        stdout=open('/tmp/email_service.log', 'w'), stderr=subprocess.STDOUT
    )
    time.sleep(4)
    r2 = subprocess.run(['curl', '-s', '-o', '/dev/null', '-w', '%{http_code}',
                        'http://localhost:3001/docs'], capture_output=True, text=True)
    print(f"[OK] Email service status: HTTP {r2.stdout.strip()}")

# Update n8n workflow: replace Code node with HTTP Request
r = subprocess.run(['curl', '-s', f'http://localhost:5678/api/v1/workflows/{WF_ID}',
                    '-H', f'X-N8N-API-KEY: {API_KEY}'], capture_output=True, text=True)
wf = json.loads(r.stdout)
print(f"\nWorkflow: {len(wf['nodes'])} nodes")

email_http_node = {
    "id": "email-confirmation-node",
    "name": "Send Confirmation Email",
    "type": "n8n-nodes-base.httpRequest",
    "typeVersion": 4.2,
    "position": [1250, 200],
    "parameters": {
        "url": "http://sme-landing:3001/send",
        "method": "POST",
        "sendHeaders": True,
        "headerParameters": {"parameters": [{"name": "Content-Type", "value": "application/json"}]},
        "sendBody": True,
        "contentType": "json",
        "jsonOutputFormat": "json",
        "bodyParameters": {
            "parameters": [
                {"name": "to_email",      "value": "={{ $json.body.work_email || $json.body.email }}"},
                {"name": "full_name",     "value": "={{ $json.body.full_name || 'there' }}"},
                {"name": "subject",       "value": "Your SME Audit is Confirmed"}
            ]
        },
        "options": {"timeout": 15000}
    },
    "notes": "Calls email microservice on sme-landing:3001 to relay confirmation via Gmail SMTP"
}

new_nodes = []
for n in wf['nodes']:
    if n['type'] in ('n8n-nodes-base.code', 'n8n-nodes-base.emailSend'):
        print(f"  Replacing: {n['name']} ({n['type']})")
        new_nodes.append(email_http_node)
    else:
        new_nodes.append(n)

has_email = any(n['type'] == 'n8n-nodes-base.httpRequest' and
                'email' in n.get('name', '').lower() for n in new_nodes)
if not has_email:
    print("  Adding HTTP email node")
    new_nodes.append(email_http_node)

wf['nodes'] = new_nodes
wf['connections'] = {
    "Webhook Trigger":        {"main": [[{"node": "Create Contact",            "type": "main", "index": 0}]]},
    "Create Contact":           {"main": [[{"node": "Create Lead",              "type": "main", "index": 0}]]},
    "Create Lead":              {"main": [[{"node": "Create Audit Project",    "type": "main", "index": 0}]]},
    "Create Audit Project":     {"main": [[{"node": "Send Confirmation Email", "type": "main", "index": 0}]]},
    "Send Confirmation Email":  {"main": [[]]},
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
        print(f"\n[OK] Workflow: {len(d['nodes'])} nodes")
        for n in d['nodes']:
            t = n['type'].split('.')[-1]
            print(f"  [OK] {n['name']} ({t})")
    else:
        print(f"[FAIL] {d}")
except Exception as e:
    print(f"[ERR] {e} | {r2.stdout[:300]}")