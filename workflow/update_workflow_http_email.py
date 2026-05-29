#!/usr/bin/env python3
"""Update n8n workflow: replace Code/emailSend node with HTTP Request email node."""
import json, subprocess

API_KEY = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJlZGJmMDEyOC05ZjlkLTRkNzItYjZkOS04N2JiZTBmMWFiMTYiLCJpc3MiOiJuOG4iLCJhdWQiOiJwdWJsaWMtYXBpIiwianRpIjoiNjVmMjY2MGUtOWUyNi00MzI5LWJlMGItMjEwYTU5YzJlMDJmIiwiaWF0IjoxNzc5OTgzODE2fQ.CDj2RYAxxTn7aGR_T65UVsR7pktjyEMKU2EzVt8_mxU"
WF_ID = "U2LRvPNrhIiGKwFM"

r = subprocess.run(['curl', '-s', f'http://localhost:5678/api/v1/workflows/{WF_ID}',
                    '-H', f'X-N8N-API-KEY: {API_KEY}'], capture_output=True, text=True)
wf = json.loads(r.stdout)
print(f"Current: {len(wf['nodes'])} nodes")

# HTTP Request node that calls the email microservice
email_node = {
    "id": "email-confirmation-node",
    "name": "Send Confirmation Email",
    "type": "n8n-nodes-base.httpRequest",
    "typeVersion": 4.2,
    "position": [1250, 200],
    "parameters": {
        "url": "http://sme-landing:3001/send",
        "method": "POST",
        "sendHeaders": True,
        "headerParameters": {
            "parameters": [{"name": "Content-Type", "value": "application/json"}]
        },
        "sendBody": True,
        "contentType": "json",
        "jsonOutputFormat": "json",
        "bodyParameters": {
            "parameters": [
                {"name": "to_email",  "value": "={{ $json.body.work_email || $json.body.email }}"},
                {"name": "full_name", "value": "={{ $json.body.full_name || 'there' }}"},
                {"name": "subject",   "value": "Your SME Audit is Confirmed"}
            ]
        },
        "options": {"timeout": 15000}
    },
    "notes": "HTTP POST to email microservice on port 3001 (sme-landing container)"
}

new_nodes = []
for n in wf['nodes']:
    if n['type'] in ('n8n-nodes-base.code', 'n8n-nodes-base.emailSend'):
        print(f"  Replacing {n['name']} ({n['type'].split('.')[-1]})")
        new_nodes.append(email_node)
    else:
        new_nodes.append(n)

# If no email node yet, append it
has_email = any(
    n['type'] == 'n8n-nodes-base.httpRequest' and 'email' in n.get('name','').lower()
    for n in new_nodes
)
if not has_email:
    print("  Adding HTTP email node after Create Audit Project")
    new_nodes.append(email_node)

wf['nodes'] = new_nodes
wf['connections'] = {
    "Webhook Trigger":        {"main": [[{"node": "Create Contact",            "type": "main", "index": 0}]]},
    "Create Contact":           {"main": [[{"node": "Create Lead",              "type": "main", "index": 0}]]},
    "Create Lead":              {"main": [[{"node": "Create Audit Project",    "type": "main", "index": 0}]]},
    "Create Audit Project":     {"main": [[{"node": "Send Confirmation Email", "type": "main", "index": 0}]]},
    "Send Confirmation Email":   {"main": [[]]},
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
        print(f"\n[OK] Workflow: {len(d['nodes'])} nodes deployed")
        for n in d['nodes']:
            t = n['type'].split('.')[-1]
            note = f" -> {n.get('parameters',{}).get('url','')[:40]}" if 'http' in t else ''
            print(f"  [OK] {n['name']} ({t}){note}")
        print("\nConnections:")
        for src, v in d.get('connections', {}).items():
            for _, outs in v.items():
                targets = [t['node'] for t in outs[0]]
                print(f"  {src} => {targets}")
    else:
        print(f"[FAIL] {d}")
except Exception as e:
    print(f"[ERR] {e} | {r2.stdout[:300]}")