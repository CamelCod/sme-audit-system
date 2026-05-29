#!/usr/bin/env python3
"""Check which node types are available in n8n."""
import json, subprocess

API_KEY = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJlZGJmMDEyOC05ZjlkLTRkNzItYjZkOS04N2JiZTBmMWFiMTYiLCJpc3MiOiJuOG4iLCJhdWQiOiJwdWJsaWMtYXBpIiwianRpIjoiNjVmMjY2MGUtOWUyNi00MzI5LWJlMGItMjEwYTU5YzJlMDJmIiwiaWF0IjoxNzc5OTgzODE2fQ.CDj2RYAxxTn7aGR_T65UVsR7pktjyEMKU2EzVt8_mxU"

result = subprocess.run(
    ['curl', '-s', 'http://localhost:5678/api/v1/nodeTypes',
     '-H', f'X-N8N-API-KEY: {API_KEY}'],
    capture_output=True, text=True
)

try:
    node_types = json.loads(result.stdout)
    email_types = [n for n in node_types if 'email' in n.get('name','').lower() or 'gmail' in n.get('name','').lower() or 'mail' in n.get('name','').lower()]
    print("Email-related node types:")
    for n in email_types:
        print(f"  {n.get('name')} (v{n.get('currentVersion')}) — {n.get('displayName','')}")
    print(f"\nTotal node types: {len(node_types)}")
    # Also show some non-email core nodes for comparison
    core = [n for n in node_types if 'n8n-nodes' in n.get('name','') and n.get('name','').count('.') == 2][:20]
    print("\nSample core nodes:")
    for n in core:
        print(f"  {n.get('name')}")
except Exception as e:
    print(f"Error: {e}")
    print("Response:", result.stdout[:500])