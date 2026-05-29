#!/usr/bin/env python3
"""Check current n8n workflow state."""
import json, subprocess

API_KEY = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJlZGJmMDEyOC05ZjlkLTRkNzItYjZkOS04N2JiZTBmMWFiMTYiLCJpc3MiOiJuOG4iLCJhdWQiOiJwdWJsaWMtYXBpIiwianRpIjoiNjVmMjY2MGUtOWUyNi00MzI5LWJlMGItMjEwYTU5YzJlMDJmIiwiaWF0IjoxNzc5OTgzODE2fQ.CDj2RYAxxTn7aGR_T65UVsR7pktjyEMKU2EzVt8_mxU"

result = subprocess.run(
    ['curl', '-s', f'http://localhost:5678/api/v1/workflows/U2LRvPNrhIiGKwFM',
     '-H', f'X-N8N-API-KEY: {API_KEY}'],
    capture_output=True, text=True
)
wf = json.loads(result.stdout)
print(f"Workflow: {wf.get('name')}")
print(f"Active: {wf.get('active')}")
print(f"Nodes ({len(wf['nodes'])}):")
for n in wf['nodes']:
    print(f"  [{n.get('id')}] {n['name']} | type={n.get('type')} | typeVersion={n.get('typeVersion')}")
print("\nConnections:")
for node, conns in wf.get('connections', {}).items():
    for _, outputs in conns.items():
        for out in outputs:
            targets = [f"{t['node']}" for t in out]
            print(f"  {node} → {targets}")