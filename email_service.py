#!/usr/bin/env python3
"""Minimal email relay: receives HTTP POST, forwards via Gmail SMTP."""
from fastapi import FastAPI
from pydantic import BaseModel
import uvicorn, smtplib, os
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from dotenv import load_dotenv

load_dotenv()

app = FastAPI(title="SME Audit Email Relay")

GMAIL_EMAIL = os.environ.get("GMAIL_EMAIL")
GMAIL_APP_PASSWORD = os.environ.get("GMAIL_APP_PASSWORD")

if not GMAIL_EMAIL or not GMAIL_APP_PASSWORD:
    raise ValueError("GMAIL_EMAIL and GMAIL_APP_PASSWORD environment variables are required")

HTML_TEMPLATE = """
<h2>Your SME AI Opportunity Audit is Confirmed</h2>
<p>Hi <strong>{name}</strong>,</p>
<p>Thank you for starting your SME AI Opportunity Audit. We have received your information and our team will begin the assessment within <strong>2 business days</strong>.</p>
<h3>What happens next:</h3>
<ol>
<li><strong>Within 24 hours:</strong> You will receive a secondary intake form to help us understand your operations in detail.</li>
<li><strong>Day 2-3:</strong> We will schedule a 45-minute discovery call to walk through your key workflows.</li>
<li><strong>Day 14:</strong> You will receive your full written audit report with automation opportunities ranked by ROI.</li>
</ol>
<p>Questions? Reply to this email directly. We look forward to working with you.</p>
<hr>
<p style="color:#666;font-size:12px;">SME AI Opportunity Audit System<br>AgentCraft Consultancy</p>
"""

class SendRequest(BaseModel):
    to_email: str
    full_name: str = "there"
    subject: str = "Your SME Audit is Confirmed"

@app.post("/send")
async def send_email(req: SendRequest):
    msg = MIMEMultipart('html')
    msg['Subject'] = req.subject
    msg['From'] = f'SME Audit <{GMAIL_EMAIL}>'
    msg['To'] = req.to_email
    html = HTML_TEMPLATE.format(name=req.full_name)
    msg.attach(MIMEText(html, 'html'))
    try:
        with smtplib.SMTP('smtp.gmail.com', 587) as server:
            server.ehlo()
            server.starttls()
            server.ehlo()
            server.login(GMAIL_EMAIL, GMAIL_APP_PASSWORD)
            server.sendmail(GMAIL_EMAIL, [req.to_email], msg.as_string())
        return {"sent": True, "to": req.to_email}
    except Exception as e:
        return {"sent": False, "error": str(e), "to": req.to_email}

@app.get("/health")
async def health():
    return {"status": "ok"}

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=3001, log_level="error")
