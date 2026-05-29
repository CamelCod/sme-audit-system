#!/usr/bin/env python3
"""
Deploy SME Lead Capture scenario to Make.com via REST API.
Usage: python3 deploy_make_scenario.py
Requires: MAKE_API_KEY env var or pass --key
"""
import argparse, json, urllib.request, urllib.error, sys

# ── Config ────────────────────────────────────────────────────────────────────
DIRECTUS_TOKEN = "FwE9WZVK2U6iOAxjYyitJWhN4brGVF1r"
GMAIL_USER     = "aihamalhawar@gmail.com"

SCENARIO_PAYLOAD = {
    "name": "SME Lead Capture Pipeline",
    "description": "Webhook → Directus (contact + lead + project) → Gmail confirmation",
    "flows": [
        {
            "id": "flow_1",
            "name": "Lead Capture Flow",
            "flow": [
                # ── Custom Webhook Trigger ───────────────────────────────────
                {
                    "id": "webhook_trigger",
                    "type": "customWebhooks",
                    "module": "customWebhooks.customWebhooks",
                    "name": "Form Submission Webhook",
                    "parameters": {
                        "port": 3002,
                        "path": "sme-lead-capture",
                        "responseCode": 200,
                        "responseType": "text/plain"
                    },
                    "filter": {}
                },
                # ── Create Contact in Directus ─────────────────────────────
                {
                    "id": "create_contact",
                    "type": "http",
                    "module": "http.request",
                    "name": "Create Contact in Directus",
                    "parameters": {
                        "method": "POST",
                        "url": f"http://sme-directus:8055/items/contacts",
                        "body": {
                            "full_name": "{{1.full_name}}",
                            "work_email": "{{1.work_email}}",
                            "role_type": "client"
                        },
                        "headers": {
                            "Authorization": f"Bearer {DIRECTUS_TOKEN}",
                            "Content-Type": "application/json"
                        }
                    },
                    "filter": {}
                },
                # ── Create Lead in Directus ───────────────────────────────
                {
                    "id": "create_lead",
                    "type": "http",
                    "module": "http.request",
                    "name": "Create Lead in Directus",
                    "parameters": {
                        "method": "POST",
                        "url": f"http://sme-directus:8055/items/leads",
                        "body": {
                            "contact_id": "{{2.data.id}}",
                            "source": "linkedin",
                            "pipeline_stage": "qualified",
                            "utm_source": "{{1.utm_source}}",
                            "utm_campaign": "{{1.utm_campaign}}"
                        },
                        "headers": {
                            "Authorization": f"Bearer {DIRECTUS_TOKEN}",
                            "Content-Type": "application/json"
                        }
                    },
                    "filter": {}
                },
                # ── Send Gmail Confirmation ─────────────────────────────────
                {
                    "id": "send_email",
                    "type": "google",
                    "module": "google.gmail.sendMessage",
                    "name": "Send Gmail Confirmation",
                    "parameters": {
                        "oauth2": {
                            "scopes": ["https://www.googleapis.com/auth/gmail.send"],
                            "connection": "gmail_connection"
                        },
                        "to": "{{1.work_email}}",
                        "from": GMAIL_USER,
                        "subject": "Your SME Audit is Confirmed — What Happens Next",
                        "body": "Hi {{1.full_name}},\n\nYour audit request is confirmed. We will begin within 2 business days.\n\nThe SME AI Audit Team"
                    },
                    "filter": {}
                }
            ]
        }
    ]
}

def make_api(method, path, data=None, token=None):
    """Make.com REST API call across all known regions."""
    base_urls = [
        "https://eu1.make.com/api/v2",
        "https://us1.make.com/api/v2",
        "https://www.make.com/api/v2",
    ]
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Accept": "application/json"
    }
    body = json.dumps(data).encode() if data else None
    last_err = None
    for base in base_urls:
        url = f"{base}{path}"
        try:
            req = urllib.request.Request(url, data=body, headers=headers, method=method)
            with urllib.request.urlopen(req, timeout=10) as r:
                resp = json.loads(r.read())
                print(f"✓ Success on {base}{path} → {r.status}")
                return resp
        except urllib.error.HTTPError as e:
            body_resp = e.read().decode()[:200]
            last_err = f"HTTP {e.code}: {body_resp}"
            print(f"✗ {base}{path} → {e.code}: {body_resp[:80]}")
        except Exception as e:
            last_err = str(e)
            print(f"✗ {base}{path} → {e}")
    print(f"All regions failed. Last error: {last_err}")
    return None

def find_working_region(token):
    """Find which Make.com region this account uses."""
    for region in ["eu1", "us1", "www"]:
        url = f"https://{region}.make.com/api/v2/scenarios"
        req = urllib.request.Request(url, headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json"
        })
        try:
            with urllib.request.urlopen(req, timeout=8) as r:
                json.loads(r.read())
                print(f"✓ Working region: {region}.make.com")
                return region
        except urllib.error.HTTPError as e:
            if e.code == 401:
                body = json.loads(e.read())
                if body.get("code") == "SC401":
                    print(f"✗ {region} → Invalid token (SC401)")
                elif body.get("code") == "IM015":
                    print(f"? {region} → Needs session (IM015) - key valid but requires login context")
            elif e.code == 403:
                print(f"? {region} → 403 Forbidden")
        except Exception as e:
            print(f"? {region} → {e}")
    return None

def main():
    parser = argparse.ArgumentParser(description="Deploy SME scenario to Make.com")
    parser.add_argument("--key", default=os.environ.get("MAKE_API_KEY"),
                        help="Make.com API key")
    args = parser.parse_args()
    if not args.key:
        print("Error: --key or MAKE_API_KEY env var required")
        sys.exit(1)

    token = args.key.strip()
    print(f"\n=== Testing API key across regions ===")
    region = find_working_region(token)
    if not region:
        print("\n⚠ All regions returned 401-invalid token.")
        print("Your API key is not valid. Please regenerate it at:")
        print("  eu1.make.com → Profile → Integrations → API")
        print("OR")
        print("  us1.make.com → Profile → Integrations → API")
        sys.exit(1)

    print(f"\n=== Found working region: {region}.make.com ===")

    print("\n=== Listing existing scenarios ===")
    result = make_api("GET", "/scenarios", token=token)
    if result:
        scenarios = result.get("data", [])
        print(f"Found {len(scenarios)} existing scenarios:")
        for s in scenarios[:5]:
            print(f"  - {s.get('name','unnamed')} (id={s.get('id')})")

    print("\n=== Deploying SME Lead Capture scenario ===")
    deployed = make_api("POST", "/scenarios", data=SCENARIO_PAYLOAD, token=token)
    if deployed:
        print("\n✓ Scenario deployed successfully!")
        print(json.dumps(deployed, indent=2))
    else:
        print("\n✗ Deployment failed. Check Make.com plan limits (free tier has limited API calls).")

if __name__ == "__main__":
    import os
    main()
