from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE
from pptx.oxml.ns import nsmap

INDIGO = RGBColor(79, 70, 229)
GRAY = RGBColor(107, 114, 128)
WHITE = RGBColor(255, 255, 255)
DARK = RGBColor(17, 24, 39)

prs = Presentation()
prs.slide_width = Inches(13.33)
prs.slide_height = Inches(7.5)

def add_bg(slide, color=DARK):
    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = color

def add_rect(slide, l, t, w, h, color):
    shape = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(l), Inches(t), Inches(w), Inches(h))
    shape.fill.solid()
    shape.fill.fore_color.rgb = color
    shape.line.fill.background()
    return shape

def add_text_box(slide, text, l, t, w, h, size=18, bold=False, color=WHITE, align=PP_ALIGN.LEFT):
    txBox = slide.shapes.add_textbox(Inches(l), Inches(t), Inches(w), Inches(h))
    tf = txBox.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.alignment = align
    run = p.add_run()
    run.text = text
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = color
    return txBox

def add_bullet(slide, items, l, t, w, h, size=16, color=WHITE):
    txBox = slide.shapes.add_textbox(Inches(l), Inches(t), Inches(w), Inches(h))
    tf = txBox.text_frame
    tf.word_wrap = True
    for i, item in enumerate(items):
        if i == 0:
            p = tf.paragraphs[0]
        else:
            p = tf.add_paragraph()
        p.space_before = Pt(6)
        run = p.add_run()
        run.text = f"• {item}"
        run.font.size = Pt(size)
        run.font.color.rgb = color

# ─── SLIDE 1: COVER ─────────────────────────────────────────────────────────
s1 = prs.slides.add_slide(prs.slide_layouts[6])
add_bg(s1, DARK)
add_rect(s1, 0, 0, 13.33, 0.15, INDIGO)
add_rect(s1, 0, 7.35, 13.33, 0.15, INDIGO)
add_text_box(s1, "AI OPPORTUNITY AUDIT", 1, 1.5, 11, 1.5, size=48, bold=True, color=WHITE, align=PP_ALIGN.CENTER)
add_text_box(s1, "Partner Program", 1, 3.0, 11, 1, size=36, bold=False, color=INDIGO, align=PP_ALIGN.CENTER)
add_text_box(s1, "agentcraftconsultency.com", 1, 4.2, 11, 0.8, size=22, color=GRAY, align=PP_ALIGN.CENTER)
add_text_box(s1, "Turn your clients' system bottlenecks into measurable revenue", 1, 5.3, 11, 0.8, size=18, color=GRAY, align=PP_ALIGN.CENTER)

# ─── SLIDE 2: THE PROBLEM ────────────────────────────────────────────────────
s2 = prs.slides.add_slide(prs.slide_layouts[6])
add_bg(s2, DARK)
add_rect(s2, 0, 0, 0.25, 7.5, INDIGO)
add_text_box(s2, "THE PROBLEM", 0.6, 0.4, 12, 0.8, size=14, bold=True, color=INDIGO)
add_text_box(s2, "Cash Leakage in SMEs", 0.6, 0.9, 12, 1.0, size=38, bold=True, color=WHITE)
add_text_box(s2, "SMEs with 10–50 employees lose 15–30% of revenue to operational inefficiency.", 0.6, 2.1, 12, 0.8, size=22, color=WHITE)
add_bullet(s2, [
    "Most business diagnostics focus on revenue gaps — not process waste",
    "System-generated bottlenecks accumulate silently in tools already in use",
    "Business owners don't have frameworks to see their own process friction",
    "Without quantification, improvement ROI is impossible to justify",
    "Every week of delay compounds the cost"
], 0.6, 3.0, 12, 4, size=18)

# ─── SLIDE 3: THE INSIGHT ────────────────────────────────────────────────────
s3 = prs.slides.add_slide(prs.slide_layouts[6])
add_bg(s3, DARK)
add_rect(s3, 0, 0, 0.25, 7.5, INDIGO)
add_text_box(s3, "THE INSIGHT", 0.6, 0.4, 12, 0.8, size=14, bold=True, color=INDIGO)
add_text_box(s3, "System-Generated Bottlenecks", 0.6, 0.9, 12, 1.0, size=38, bold=True, color=WHITE)
add_text_box(s3, "Most bottlenecks are created by the tools and processes SMEs already use.", 0.6, 2.1, 12, 0.8, size=20, color=WHITE)
add_text_box(s3, "They're invisible until quantified — and then they're actionable.", 0.6, 2.8, 12, 0.8, size=20, color=WHITE)
add_rect(s3, 0.6, 3.8, 11.5, 2.8, RGBColor(30, 35, 60))
add_text_box(s3, '"Every tool creates its own bottleneck."', 1.2, 4.1, 10.5, 2.2, size=26, bold=True, color=INDIGO, align=PP_ALIGN.CENTER)
add_text_box(s3, "— AgentCraft Operatioal Diagnostics Methodology", 1.2, 5.8, 10.5, 0.6, size=14, color=GRAY, align=PP_ALIGN.CENTER)

# ─── SLIDE 4: OUR SOLUTION ───────────────────────────────────────────────────
s4 = prs.slides.add_slide(prs.slide_layouts[6])
add_bg(s4, DARK)
add_rect(s4, 0, 0, 0.25, 7.5, INDIGO)
add_text_box(s4, "OUR SOLUTION", 0.6, 0.4, 12, 0.8, size=14, bold=True, color=INDIGO)
add_text_box(s4, "The 6-Module Operational Audit", 0.6, 0.9, 12, 1.0, size=38, bold=True, color=WHITE)

modules = ["INTAKE", "WORKFLOW\nMAPPING", "BOTTLENECK\nANALYSIS", "LEAKAGE\nSCORING", "OPPORTUNITY\nIDENTIFICATION", "REPORT\nGENERATION"]
box_w = 1.8
gap = 0.2
start_x = 0.6
for i, mod in enumerate(modules):
    x = start_x + i * (box_w + gap)
    add_rect(s4, x, 2.4, box_w, 1.6, INDIGO)
    add_text_box(s4, mod, x, 2.6, box_w, 1.2, size=14, bold=True, color=WHITE, align=PP_ALIGN.CENTER)
    if i < 5:
        add_text_box(s4, "→", x + box_w + 0.02, 2.9, 0.2, 0.8, size=20, bold=True, color=GRAY, align=PP_ALIGN.CENTER)

add_text_box(s4, "+ Implementation Roadmap", 0.6, 4.3, 12, 0.7, size=18, bold=True, color=INDIGO, align=PP_ALIGN.CENTER)
add_text_box(s4, "Operational diagnostics and quantified bottlenecks must precede automation.", 0.6, 5.1, 12, 0.8, size=16, color=GRAY, align=PP_ALIGN.CENTER)
add_text_box(s4, "No audit, no automation. That's the methodology.", 0.6, 5.7, 12, 0.7, size=14, color=GRAY, align=PP_ALIGN.CENTER)

# ─── SLIDE 5: HOW IT WORKS ──────────────────────────────────────────────────
s5 = prs.slides.add_slide(prs.slide_layouts[6])
add_bg(s5, DARK)
add_rect(s5, 0, 0, 0.25, 7.5, INDIGO)
add_text_box(s5, "HOW IT WORKS", 0.6, 0.4, 12, 0.8, size=14, bold=True, color=INDIGO)
add_text_box(s5, "From Lead to Recurring Revenue", 0.6, 0.9, 12, 1.0, size=38, bold=True, color=WHITE)

steps = [
    ("01", "Lead Capture", "LinkedIn outreach or web form.\nPartner sends client intro email."),
    ("02", "2-Week Automated Audit", "Our coordinator run executes the full\n6-module audit stack automatically."),
    ("03", "DOCX Report Delivered", "Branded boardroom-ready report\nsent directly to the client."),
    ("04", "Consultant Reviews", "Partner reviews report with client,\nbuilds trust and authority."),
    ("05", "Implementation Upsell", "Client engages partner for\nimplementation retainer ($15K–$50K)."),
]

for i, (num, title, body) in enumerate(steps):
    y = 2.2 + i * 1.0
    add_rect(s5, 0.6, y, 0.7, 0.7, INDIGO)
    add_text_box(s5, num, 0.6, y + 0.1, 0.7, 0.5, size=18, bold=True, color=WHITE, align=PP_ALIGN.CENTER)
    add_text_box(s5, title, 1.5, y, 4, 0.5, size=18, bold=True, color=WHITE)
    add_text_box(s5, body, 1.5, y + 0.4, 10, 0.5, size=14, color=GRAY)

# ─── SLIDE 6: WHAT CLIENTS RECEIVE ─────────────────────────────────────────
s6 = prs.slides.add_slide(prs.slide_layouts[6])
add_bg(s6, DARK)
add_rect(s6, 0, 0, 0.25, 7.5, INDIGO)
add_text_box(s6, "CLIENT DELIVERABLE", 0.6, 0.4, 12, 0.8, size=14, bold=True, color=INDIGO)
add_text_box(s6, "What Your Clients Receive", 0.6, 0.9, 12, 1.0, size=38, bold=True, color=WHITE)

items = [
    "Brand-styled executive summary (1-page brief for leadership)",
    "Bottleneck map with severity ratings (color-coded by impact)",
    "Cash leakage score (0–100) with financial quantification",
    "Top 10 ranked automation opportunities with estimated ROI",
    "Implementation roadmap with priority sequencing",
    "Full DOCX report — ready to present to management or board",
]
add_bullet(s6, items, 0.6, 2.1, 12, 4.5, size=20)

# ─── SLIDE 7: CASE STUDY ─────────────────────────────────────────────────────
s7 = prs.slides.add_slide(prs.slide_layouts[6])
add_bg(s7, DARK)
add_rect(s7, 0, 0, 0.25, 7.5, INDIGO)
add_text_box(s7, "CASE STUDY", 0.6, 0.4, 12, 0.8, size=14, bold=True, color=INDIGO)
add_text_box(s7, "Acme Manufacturing Co.", 0.6, 0.9, 12, 1.0, size=38, bold=True, color=WHITE)

# Metrics row
metrics = [("65/100", "Leakage Score"), ("7", "Bottlenecks"), ("10", "Opportunities"), ("75%", "Confidence")]
for i, (val, lbl) in enumerate(metrics):
    x = 0.6 + i * 3.1
    add_rect(s7, x, 2.0, 2.8, 1.4, RGBColor(30, 35, 60))
    add_text_box(s7, val, x, 2.1, 2.8, 0.9, size=36, bold=True, color=INDIGO, align=PP_ALIGN.CENTER)
    add_text_box(s7, lbl, x, 2.9, 2.8, 0.5, size=14, color=GRAY, align=PP_ALIGN.CENTER)

add_text_box(s7, "TOP OPPORTUNITY", 0.6, 3.7, 12, 0.6, size=14, bold=True, color=INDIGO)
add_text_box(s7, "Automated Invoice Processing", 0.6, 4.2, 12, 0.8, size=24, bold=True, color=WHITE)
add_bullet(s7, [
    "Annual savings identified: $47,000",
    "Implementation cost: $8,400",
    "Payback period: 2.1 months",
    "12-month ROI: 460%",
], 0.6, 5.0, 12, 2.2, size=16)

# ─── SLIDE 8: THE NUMBERS ───────────────────────────────────────────────────
s8 = prs.slides.add_slide(prs.slide_layouts[6])
add_bg(s8, DARK)
add_rect(s8, 0, 0, 0.25, 7.5, INDIGO)
add_text_box(s8, "ROI BREAKDOWN", 0.6, 0.4, 12, 0.8, size=14, bold=True, color=INDIGO)
add_text_box(s8, "The Numbers Don't Lie", 0.6, 0.9, 12, 1.0, size=38, bold=True, color=WHITE)

rows = [
    ("Productized audit fee", "$2,500–$7,500"),
    ("Implementation cost (Acme)", "$8,400"),
    ("Year-1 annual savings (Acme)", "$47,000"),
    ("Net year-1 ROI", "460%"),
    ("Typical payback period", "2–4 months"),
    ("Upsell implementation retainer", "$15,000–$50,000"),
]
for i, (label, val) in enumerate(rows):
    y = 2.2 + i * 0.82
    add_rect(s8, 0.6, y, 7.5, 0.72, RGBColor(30, 35, 60))
    add_rect(s8, 8.3, y, 4.4, 0.72, INDIGO)
    add_text_box(s8, label, 0.8, y + 0.1, 7.1, 0.55, size=18, color=WHITE)
    add_text_box(s8, val, 8.5, y + 0.1, 4.1, 0.55, size=18, bold=True, color=WHITE, align=PP_ALIGN.RIGHT)

# ─── SLIDE 9: PARTNER MODEL ─────────────────────────────────────────────────
s9 = prs.slides.add_slide(prs.slide_layouts[6])
add_bg(s9, DARK)
add_rect(s9, 0, 0, 0.25, 7.5, INDIGO)
add_text_box(s9, "PARTNER MODEL", 0.6, 0.4, 12, 0.8, size=14, bold=True, color=INDIGO)
add_text_box(s9, "For Industrial Engineering Firms", 0.6, 0.9, 12, 1.0, size=38, bold=True, color=WHITE)
add_text_box(s9, "Offer a high-value, productized audit to your existing SME manufacturing and logistics clients — with zero added headcount.", 0.6, 2.1, 12, 1.0, size=20, color=WHITE)
add_bullet(s9, [
    "Turn one-time consulting engagements into recurring value",
    "Use the audit as a lead qualifier before implementation retainers",
    "Reduce client churn — audit results create urgency for improvement",
    "Fully white-label; your brand, our methodology",
    "Revenue share available for high-volume partners",
], 0.6, 3.3, 12, 3.5, size=18)

# ─── SLIDE 10: PRICING ──────────────────────────────────────────────────────
s10 = prs.slides.add_slide(prs.slide_layouts[6])
add_bg(s10, DARK)
add_rect(s10, 0, 0, 0.25, 7.5, INDIGO)
add_text_box(s10, "PRICING", 0.6, 0.4, 12, 0.8, size=14, bold=True, color=INDIGO)
add_text_box(s10, "Productized, Predictable, Scalable", 0.6, 0.9, 12, 1.0, size=38, bold=True, color=WHITE)

tiers = [
    ("Starter Audit", "$2,500", ["Workflow mapping", "Leakage scoring", "Top 5 opportunities", "PDF report"]),
    ("Standard Audit", "$5,000", ["Full 6-module audit", "10 ranked opportunities", "DOCX boardroom report", "30-day follow-up call"]),
    ("Premium Audit", "$7,500", ["Everything in Standard", "Implementation roadmap", "2 consultant review sessions", "90-day support window"]),
]
for i, (name, price, features) in enumerate(tiers):
    x = 0.6 + i * 4.2
    add_rect(s10, x, 2.2, 3.8, 4.5, RGBColor(30, 35, 60))
    if i == 1:
        add_rect(s10, x, 2.2, 3.8, 0.6, INDIGO)
        add_text_box(s10, "MOST POPULAR", x, 2.3, 3.8, 0.5, size=12, bold=True, color=WHITE, align=PP_ALIGN.CENTER)
        y_name = 2.9
    else:
        y_name = 2.4
    add_text_box(s10, name, x, y_name, 3.8, 0.6, size=20, bold=True, color=WHITE, align=PP_ALIGN.CENTER)
    add_text_box(s10, price, x, y_name + 0.6, 3.8, 0.9, size=36, bold=True, color=INDIGO, align=PP_ALIGN.CENTER)
    for j, feat in enumerate(features):
        add_text_box(s10, f"✓  {feat}", x + 0.2, y_name + 1.7 + j * 0.5, 3.5, 0.5, size=14, color=WHITE)

add_text_box(s10, "+ Implementation retainer upsell: $15,000–$50,000  |  Partner revenue share: 20–35%", 0.6, 6.7, 12, 0.6, size=14, color=GRAY, align=PP_ALIGN.CENTER)

# ─── SLIDE 11: TECH STACK ───────────────────────────────────────────────────
s11 = prs.slides.add_slide(prs.slide_layouts[6])
add_bg(s11, DARK)
add_rect(s11, 0, 0, 0.25, 7.5, INDIGO)
add_text_box(s11, "TECH STACK", 0.6, 0.4, 12, 0.8, size=14, bold=True, color=INDIGO)
add_text_box(s11, "Open-Source, Self-Hosted, LLM-Only Cost", 0.6, 0.9, 12, 1.0, size=38, bold=True, color=WHITE)
add_text_box(s11, "IT-compliant. No per-seat SaaS fees. No vendor lock-in.", 0.6, 2.1, 12, 0.8, size=20, color=WHITE)

stack = [
    ("LangGraph", "Agent orchestration & workflow state machine"),
    ("PostgreSQL", "Persistent storage for audit results & client data"),
    ("n8n", "Workflow automation (self-hosted)"),
    ("OpenRouter", "LLM abstraction — use any model, pay per token"),
]
for i, (tech, desc) in enumerate(stack):
    y = 3.0 + i * 1.0
    add_rect(s11, 0.6, y, 3.5, 0.8, INDIGO)
    add_text_box(s11, tech, 0.8, y + 0.15, 3.1, 0.55, size=18, bold=True, color=WHITE)
    add_text_box(s11, desc, 4.4, y + 0.15, 8, 0.55, size=18, color=GRAY)

add_text_box(s11, "No proprietary platform. No monthly SaaS minimums. Infrastructure costs under $200/month.", 0.6, 7.0, 12, 0.4, size=13, color=GRAY, align=PP_ALIGN.CENTER)

# ─── SLIDE 12: CTA ──────────────────────────────────────────────────────────
s12 = prs.slides.add_slide(prs.slide_layouts[6])
add_bg(s12, DARK)
add_rect(s12, 0, 0, 13.33, 0.15, INDIGO)
add_rect(s12, 0, 7.35, 13.33, 0.15, INDIGO)
add_text_box(s12, "LET'S RUN A PILOT", 1, 1.5, 11, 1.2, size=48, bold=True, color=INDIGO, align=PP_ALIGN.CENTER)
add_text_box(s12, "Give us one client.", 1, 2.9, 11, 0.9, size=32, bold=True, color=WHITE, align=PP_ALIGN.CENTER)
add_text_box(s12, "We'll show you the methodology works.", 1, 3.7, 11, 0.9, size=32, bold=True, color=WHITE, align=PP_ALIGN.CENTER)
add_text_box(s12, "Then scale.", 1, 4.5, 11, 0.9, size=32, bold=True, color=INDIGO, align=PP_ALIGN.CENTER)
add_rect(s12, 3.5, 5.6, 6.33, 1.0, INDIGO)
add_text_box(s12, "agentcraftconsultency.com", 3.5, 5.7, 6.33, 0.8, size=22, bold=True, color=WHITE, align=PP_ALIGN.CENTER)

prs.save("/Users/root1/sme-audit-system/docs/investor/SME-Audit-Partner-Deck.pptx")
print("PPTX saved.")
