#!/usr/bin/env python3
"""Create Directus admin user using bootstrap token."""
import os, sys, json, requests
from dotenv import load_dotenv

load_dotenv()

DIRECTUS_URL = os.environ.get("DIRECTUS_URL", "http://localhost:3020")
EMAIL = os.environ.get("DIRECTUS_ADMIN_EMAIL", "admin@sme-audit.local")
PASSWORD = os.environ.get("DIRECTUS_ADMIN_PASSWORD")

if not PASSWORD:
    print("ERROR: DIRECTUS_ADMIN_PASSWORD environment variable is required")
    sys.exit(1)

# Directus bootstrap endpoint - works when no users exist
resp = requests.post(
    f"{DIRECTUS_URL}/auth/bootstrap",
    json={
        "email": EMAIL,
        "password": PASSWORD,
        "password_confirm": PASSWORD,
        "first_name": "Admin",
        "last_name": "System",
    },
    timeout=10
)
print(f"Bootstrap status: {resp.status_code}")
print(resp.text[:500])