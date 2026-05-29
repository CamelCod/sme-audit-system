#!/usr/bin/env python3
"""
Update n8n workflow to use native Gmail node.
Try PUT then POST for update.
"""
import json, urllib.request

API_KEY = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJlZGJmMDEyOC05ZjlkLTRkNzItYjZkOS04N2JiZTBmMWFiMTYiLCJpc3MiOiJuOG4iLCJhdWQiOiJwdWJsaWMtYXBpIiwianRpIjoiNjVmMjY2MGUtOWUyNi00MzI5LWJlMGItMjEwYTU5YzJlMDJmIiwiaWF0IjoxNzc5OTgzODE2fQ.CDj2RYAxxTn7aGR_T65UVsR7pktjyEMKU2EzVt8_mxU"
WF_ID   = "U2LRvPNrhIiGKwFM"
GMAIL_CREDS = "RF0Gden0l4c0RMUj"

# ── Fetch current workflow ────────────────────────────────────────────────────
req = urllib.request.Request(
    f"http://localhost:5678/api/v1/workflows/{WF_ID}",
    headers={"X-N8N-API-KEY": API_KEY}
)
with urllib.request.urlopen(req) as r:
    wf = json.loads(r.read())

print(f"Loaded: {wf['name']} | {len(wf['nodes'])} nodes")

# ── Replace email HTTP node with native Gmail node ────────────────────────────
new_nodes = []
for n in wf["nodes"]:
    if n["type"] == "n8n-nodes-base.httpRequest" and "email" in n["name"].lower():
        gmail_node = {
            "id":        "gmail-send-confirm",
            "name":      "Send Confirmation Email",
            "type":      "n8n-nodes-base.gmail",
            "typeVersion": 2,
            "position":  n["position"],
            "credentials": {"gmailOAuth2Api": {"id": GMAIL_CREDS, "name": "Gmail account"}},
            "parameters": {
                "action": "send",
                "to": "={{ $json.body ? ($json.body.work_email || $json.body.email) : 'aihamalhawar@gmail.com' }}",
                "subject": "Your SME AI Opportunity Audit — Confirming We Received Your Request",
                "emailContent": """<h2>Thank you — audit request received.</h2>
<p>Hi,</p>
<p>We have your information and our team is reviewing it now. You will receive your full operational audit report within 3 business days.</p>
<p>In the meantime, please reply to this email if you have any documents, process maps, or system access that would help us build a thorough picture of your operations.</p>
<p>We look forward to helping you find the cash leakage hiding in your business.</p>
<p>Best,<br>The SME Audit Team</p>""",
                "additionalFields": {"fromName": "SME AI Audit", "html": True}
            }
        }
        new_nodes.append(gmail_node)
        print(f"  Replaced: {n['name']} → Gmail node")
    else:
        new_nodes.append(n)

wf["nodes"] = new_nodes

# Try PUT first
update_body = json.dumps({"name": wf["name"], "nodes": wf["nodes"], "connections": wf.get("connections", {})}).encode()
for method in ["PUT", "POST"]:
    req2 = urllib.request.Request(
        f"http://localhost:5678/api/v1/workflows/{WF_ID}",
        data=update_body,
        headers={"X-N8N-API-KEY": API_KEY, "Content-Type": "application/json"},
        method=method
    )
    try:
        with urllib.request.urlopen(req2) as r:
            result = json.loads(r.read())
            print(f"\n{method} success: {result.get('name')}")
            break
    except Exception as e:
        print(f"{method} failed: {e}")
        continue

# ── Activate ─────────────────────────────────────────────────────────────────
req3 = urllib.request.Request(
    f"http://localhost:5678/api/v1/workflows/{WF_ID}/activate",
    data=b"{}",
    headers={"X-N8N-API-KEY": API_KEY, "Content-Type": "application/json"},
    method="POST"
)
try:
    with urllib.request.urlopen(req3) as r:
        act = json.loads(r.read())
        print(f"Activated: {act.get('active')}")
except Exception as e:
    print(f"Activate: {e}")
