#!/usr/bin/env python3
"""Revert workflow to 4-node version (before email node) + test."""
import json, subprocess

API_KEY = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJlZGJmMDEyOC05ZjlkLTRkNzItYjZkOS04N2JiZTBmMWFiMTYiLCJpc3MiOiJuOG4iLCJhdWQiOiJwdWJsaWMtYXBpIiwianRpIjoiNjVmMjY2MGUtOWUyNi00MzI5LWJlMGItMjEwYTU5YzJlMDJmIiwiaWF0IjoxNzc5OTgzODE2fQ.CDj2RYAxxTn7aGR_T65UVsR7pktjyEMKU2EzVt8_mxU"
WF_ID = "U2LRvPNrhIiGKwFM"

# Fetch current workflow
r = subprocess.run(['curl', '-s', f'http://localhost:5678/api/v1/workflows/{WF_ID}',
                     '-H', f'X-N8N-API-KEY: {API_KEY}'], capture_output=True, text=True)
wf = json.loads(r.stdout)
print(f"Before: {len(wf['nodes'])} nodes")
for n in wf['nodes']:
    print(f"  {n['name']} | {n['type']}")

# Remove email node, revert to 4-node workflow
original_nodes = [n for n in wf['nodes'] if n['type'] != 'n8n-nodes-base.emailSend']
original_connections = {
    "Webhook Trigger": {"main": [[{"node": "Create Contact", "type": "main", "index": 0}]]},
    "Create Contact":    {"main": [[{"node": "Create Lead", "type": "main", "index": 0}]]},
    "Create Lead":       {"main": [[{"node": "Create Audit Project", "type": "main", "index": 0}]]},
    "Create Audit Project": {"main": [[]]},
}

patch = {
    "name": wf["name"],
    "nodes": original_nodes,
    "connections": original_connections,
    "settings": wf.get("settings", {"executionOrder": "v1"}),
}

r = subprocess.run(['curl', '-s', '-X', 'PUT',
                     f'http://localhost:5678/api/v1/workflows/{WF_ID}',
                     '-H', f'X-N8N-API-KEY: {API_KEY}',
                     '-H', 'Content-Type: application/json',
                     '-d', json.dumps(patch)], capture_output=True, text=True)
try:
    d = json.loads(r.stdout)
    if 'id' in d:
        print(f"\nReverted to {len(d.get('nodes',[]))} nodes")
    else:
        print(f"Revert failed: {d}")
except:
    print("Response:", r.stdout[:300])

# ── Test the 4-node workflow
print("\n=== Testing 4-node workflow ===")
r2 = subprocess.run(['curl', '-s', '-X', 'POST',
                     'http://localhost:5678/webhook/sme-lead',
                     '-F', 'full_name=John Mitchell',
                     '-F', 'work_email=john@acmemfg.com',
                     '-F', 'company_name=Acme Manufacturing Co',
                     '-F', 'employee_count=21-35'],
                    capture_output=True, text=True)
print(f"Webhook HTTP status info: {r2.stdout[:200]}")

# Wait and check executions
import time; time.sleep(3)

r3 = subprocess.run(['curl', '-s',
                      f'http://localhost:5678/api/v1/workflows/{WF_ID}/executions',
                      '-H', f'X-N8N-API-KEY: {API_KEY}'],
                     capture_output=True, text=True)
try:
    d3 = json.loads(r3.stdout)
    print("Recent executions:", json.dumps(d3, indent=2)[:600])
except:
    print("Exec response:", r3.stdout[:300])