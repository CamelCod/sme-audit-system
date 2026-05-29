#!/usr/bin/env python3
"""Check n8n loaded node registry from container logs."""
import subprocess

# Get n8n startup logs which list registered nodes
result = subprocess.run(
    ['docker', 'logs', 'sme-n8n', '--tail', '100'],
    capture_output=True, text=True
)
lines = result.stdout.split('\n') + result.stderr.split('\n')
# Look for node registration lines
for line in lines:
    if any(x in line.lower() for x in ['node', 'email', 'mail', 'smtp', 'registered']):
        print(line[:200])