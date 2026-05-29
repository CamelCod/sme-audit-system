#!/usr/bin/env python3
"""
SME Audit System — Directus Setup Script
Creates Directus admin user and configures collections via Directus API.
"""

import os, sys, json, requests
from dotenv import load_dotenv

load_dotenv()

DIRECTUS_URL = os.environ.get("DIRECTUS_URL", "http://localhost:3020")
ADMIN_EMAIL = os.environ.get("DIRECTUS_ADMIN_EMAIL", "admin@sme-audit.local")
ADMIN_PASSWORD = os.environ.get("DIRECTUS_ADMIN_PASSWORD")

def api(method, path, data=None, token=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    resp = requests.request(method, f"{DIRECTUS_URL}{path}", json=data, headers=headers, timeout=10)
    try:
        return resp.json()
    except:
        return {"error": resp.text}

def get_token():
    # Directus 11 uses /auth/login
    result = api("POST", "/auth/login", {"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    if "data" in result and "access_token" in result["data"]:
        return result["data"]["access_token"]
    print(f"Auth failed: {result}")
    return None

def main():
    print("[Directus Setup] Starting...")

    # Validate required environment variables
    if not ADMIN_PASSWORD:
        print("ERROR: DIRECTUS_ADMIN_PASSWORD environment variable is required")
        sys.exit(1)

    # Get token
    token = get_token()
    if not token:
        print("[Directus Setup] Creating admin via init token...")
        # Try to create admin via /users endpoint with initial token
        init_resp = requests.post(
            f"{DIRECTUS_URL}/users",
            json={
                "email": ADMIN_EMAIL,
                "password": ADMIN_PASSWORD,
                "role": None,  # will be admin role
                "status": "active",
                "first_name": "Admin",
                "last_name": "User"
            },
            headers={"Content-Type": "application/json"},
            timeout=10
        )
        print(f"User creation response: {init_resp.status_code} {init_resp.text[:200]}")
        token = get_token()
        if not token:
            print("[Directus Setup] Could not authenticate. Check Directus init.")
            return

    print(f"[Directus Setup] Connected with token: {token[:20]}...")

    # Get admin role
    roles = api("GET", "/roles", token=token)
    admin_role_id = None
    if "data" in roles:
        for role in roles["data"]:
            if role.get("name") == "Admin":
                admin_role_id = role["id"]
                break

    if not admin_role_id:
        create_role = api("POST", "/roles", {"name": "Admin", "description": "Full access"}, token=token)
        admin_role_id = create_role.get("data", {}).get("id")
        print(f"Created admin role: {admin_role_id}")

    # Create admin user
    user_resp = api("POST", "/users", {
        "email": ADMIN_EMAIL,
        "password": ADMIN_PASSWORD,
        "role": admin_role_id,
        "status": "active",
        "first_name": "Admin",
        "last_name": "User"
    }, token=token)
    print(f"User creation: {user_resp}")

    # Make admin user a super-admin
    users = api("GET", "/users", token=token)
    if "data" in users:
        for u in users["data"]:
            if u.get("email") == ADMIN_EMAIL:
                api("PATCH", f"/users/{u['id']}", {"role": admin_role_id, "status": "active"}, token=token)
                print(f"Updated user {u['id']} with admin role")

    print("\n[Directus Setup] ✓ Done")
    print(f"  URL: {DIRECTUS_URL}")
    print(f"  Email: {ADMIN_EMAIL}")
    print(f"  Password: {ADMIN_PASSWORD}")

if __name__ == "__main__":
    main()