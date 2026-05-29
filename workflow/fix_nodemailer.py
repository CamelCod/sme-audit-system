#!/usr/bin/env python3
"""
Fix n8n workflow: replace broken email HTTP node with nodemailer Code node.
nodemailer is pre-installed in the n8n container.
"""
import json, urllib.request

API_KEY = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJlZGJmMDEyOC05ZjlkLTRkNzItYjZkOS04N2JiZTBmMWFiMTYiLCJpc3MiOiJuOG4iLCJhdWQiOiJwdWJsaWMtYXBpIiwianRpIjoiNjVmMjY2MGUtOWUyNi00MzI5LWJlMGItMjEwYTU5YzJlMDJmIiwiaWF0IjoxNzc5OTgzODE2fQ.CDj2RYAxxTn7aGR_T65UVsR7pktjyEMKU2EzVt8_mxU"
WF_ID   = "U2LRvPNrhIiGKwFM"

# ── Fetch current workflow ────────────────────────────────────────────────────
req = urllib.request.Request(
    f"http://localhost:5678/api/v1/workflows/{WF_ID}",
    headers={"X-N8N-API-KEY": API_KEY}
)
with urllib.request.urlopen(req) as r:
    wf = json.loads(r.read())

print(f"Loaded: {wf['name']} | {len(wf['nodes'])} nodes | active={wf['active']}")

# ── Deactivate first (required before updating nodes) ────────────────────────
deact_req = urllib.request.Request(
    f"http://localhost:5678/api/v1/workflows/{WF_ID}/deactivate",
    data=b"{}",
    headers={"X-N8N-API-KEY": API_KEY, "Content-Type": "application/json"},
    method="POST"
)
try:
    with urllib.request.urlopen(deact_req) as r:
        print("Deactivated OK")
except Exception as e:
    print(f"Deactivate: {e}")

# ── Replace email node with nodemailer Code node ─────────────────────────────
new_nodes = []
for n in wf["nodes"]:
    if n["type"] == "n8n-nodes-base.httpRequest" and "email" in n["name"].lower():
        # Replace with nodemailer Code node
        new_nodes.append({
            "id": "nodemailer-send-confirm",
            "name": "Send Confirmation Email",
            "type": "n8n-nodes-base.code",
            "typeVersion": 2,
            "position": n["position"],
            "parameters": {
                "code": """
// Send confirmation email via Gmail SMTP using nodemailer (built-in)
const nodemailer = require('nodemailer');

const item = $input.item.json;
const body = item.body || {};

const toEmail  = (body.work_email || body.email || '').trim();
const fullName = (body.full_name   || body.name   || 'there').trim();
const company  = (body.company_name || '').trim();

if (!toEmail) {
  return [ { json: { skipped: true, reason: 'no email address' } } ];
}

// Format greeting
const firstName = fullName.split(' ')[0];
const greeting  = firstName !== 'there' ? firstName : 'there';

const htmlBody = `
<div style=\"font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto; padding: 20px;\">
  <h2 style=\"color: #1a56db;\">✓ Your SME AI Audit Request is Confirmed</h2>
  <p>Hi <strong>${greeting}</strong>,</p>
  <p>Thank you for starting your SME AI Opportunity Audit${company ? ' for <strong>' + company + '</strong>' : ''}.</p>
  <p>We have received your information and our team will begin the assessment within <strong>2 business days</strong>.</p>
  <hr style=\"border: none; border-top: 1px solid #e5e7eb; margin: 20px 0;\">
  <h3 style=\"color: #374151;\">What happens next:</h3>
  <ol style=\"color: #4b5563; line-height: 1.8;\">
    <li><strong>Within 24 hours:</strong> You will receive a secondary intake form to help us understand your operations in detail.</li>
    <li><strong>Day 2–3:</strong> We will schedule a 45-minute discovery call to walk through your key workflows.</li>
    <li><strong>Day 14:</strong> You will receive your full written audit report with automation opportunities ranked by ROI.</li>
  </ol>
  <p>If you have any documents, process maps, or system access credentials that would help us build a thorough picture of your operations, please reply to this email and attach them.</p>
  <p>We look forward to helping you find the cash leakage hiding in your business.</p>
  <p style=\"color: #6b7280; font-size: 12px; margin-top: 30px;\">
    SME AI Opportunity Audit System<br>
    AgentCraft Consultancy<br>
    This email was sent automatically from our audit platform.
  </p>
</div>
`;

const transporter = nodemailer.createTransport({
  host: 'smtp.gmail.com',
  port: 587,
  secure: false,
  requireTLS: true,
  auth: {
    user: 'aihamalhawar@gmail.com',
    pass: 'ynep epcs fbym bxao'
  }
});

const mailOptions = {
  from: '"SME AI Audit" <aihamalhawar@gmail.com>',
  to: toEmail,
  subject: 'Your SME Audit is Confirmed — What Happens Next',
  html: htmlBody
};

const info = await transporter.sendMail(mailOptions);
console.log('Email sent:', info.messageId, 'to:', toEmail);

return [ { json: {
  email_sent: true,
  to: toEmail,
  message_id: info.messageId
} } ];
"""
            },
            "notes": "Sends confirmation email via nodemailer using Gmail SMTP. nodemailer is pre-installed in n8n."
        })
        print(f"  Replaced: {n['name']} → nodemailer Code node")
    else:
        new_nodes.append(n)

wf["nodes"] = new_nodes

# ── Update workflow (PUT with nodes + connections + settings) ─────────────────
update_body = json.dumps({
    "name": wf["name"],
    "nodes": wf["nodes"],
    "connections": wf.get("connections", {}),
    "settings": wf.get("settings", {"executionOrder": "v1"})
}).encode()

req2 = urllib.request.Request(
    f"http://localhost:5678/api/v1/workflows/{WF_ID}",
    data=update_body,
    headers={"X-N8N-API-KEY": API_KEY, "Content-Type": "application/json"},
    method="PUT"
)
try:
    with urllib.request.urlopen(req2) as r:
        result = json.loads(r.read())
        print(f"Updated: {result.get('name')} | {len(result.get('nodes',[]))} nodes")
except Exception as e:
    print(f"Update failed: {e}")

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
    print(f"Activate failed: {e}")