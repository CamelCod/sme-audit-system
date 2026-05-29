#!/usr/bin/env python3
"""
Rebuild and replace the n8n workflow with correct Gmail node and email-relay URL.
Uses n8n's internal workflow API via v1 with full workflow replacement.
"""
import json, urllib.request

API_KEY = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJlZGJmMDEyOC05ZjlkLTRkNzItYjZkOS04N2JiZTBmMWFiMTYiLCJpc3MiOiJuOG4iLCJhdWQiOiJwdWJsaWMtYXBpIiwianRpIjoiNjVmMjY2MGUtOWUyNi00MzI5LWJlMGItMjEwYTU5YzJlMDJmIiwiaWF0IjoxNzc5OTgzODE2fQ.CDj2RYAxxTn7aGR_T65UVsR7pktjyEMKU2EzVt8_mxU"
WF_ID   = "U2LRvPNrhIiGKwFM"
GMAIL_CREDS = "RF0Gden0l4c0RMUj"

def api(method, path, data=None):
    body = json.dumps(data).encode() if data else None
    req = urllib.request.Request(
        f"http://localhost:5678{path}",
        data=body,
        headers={"X-N8N-API-KEY": API_KEY, "Content-Type": "application/json"},
        method=method
    )
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())

# ── Fetch existing workflow ─────────────────────────────────────────────────────
status, wf = api("GET", f"/api/v1/workflows/{WF_ID}")
print(f"Fetched: {wf.get('name')} | {len(wf['nodes'])} nodes | active={wf.get('active')}")

# ── Build new node list: preserve all existing HTTP nodes, fix email node ──────
new_nodes = []
for n in wf["nodes"]:
    if n["type"] == "n8n-nodes-base.httpRequest" and "email" in n["name"].lower():
        # Replace with Gmail node
        new_nodes.append({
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
        })
        print(f"  ✓ Replaced with Gmail node")
    else:
        new_nodes.append(n)

# Print new node structure for verification
print("\nNew node list:")
for n in new_nodes:
    creds = n.get("credentials", {})
    print(f"  • {n['name']} | {n['type']} | creds={list(creds.keys())}")

# ── Try PATCH with minimal body first ──────────────────────────────────────────
print("\n── PATCH attempt ──")
# The minimal update body for n8n v1
patch_body = {
    "nodes": new_nodes,
    "connections": wf.get("connections", {}),
}
status, result = api("PATCH", f"/api/v1/workflows/{WF_ID}", patch_body)
print(f"PATCH /api/v1/workflows/{WF_ID} → {status}")
print(f"Result: {str(result)[:300]}")

if status == 200:
    print("\n✓ Workflow updated!")
    print(f"  Nodes: {len(result.get('nodes', []))}")
    for n in result.get("nodes", []):
        print(f"    {n['name']} | {n['type']}")
