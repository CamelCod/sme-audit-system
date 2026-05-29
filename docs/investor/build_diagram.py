#!/usr/bin/env python3
"""Build SME Audit System architecture diagram SVG."""

svg_content = '''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 700" width="1200" height="700">
  <defs>
    <style>
      @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700&display=swap');
      * { font-family: 'Inter', system-ui, sans-serif; }
      text { fill: #e2e8f0; }
      .title { font-size: 22px; font-weight: 700; fill: #f8fafc; }
      .subtitle { font-size: 13px; fill: #94a3b8; }
      .box-label { font-size: 11px; font-weight: 600; }
      .box-sub { font-size: 10px; fill: #94a3b8; }
      .arrow { stroke: #6366f1; stroke-width: 2; fill: none; marker-end: url(#arrowhead); }
      .arrow-feedback { stroke: #22d3ee; stroke-width: 1.8; fill: none; stroke-dasharray: 6,4; marker-end: url(#arrowhead-cyan); }
      .arrow-delivery { stroke: #a78bfa; stroke-width: 2; fill: none; marker-end: url(#arrowhead-purple); }
    </style>
    <marker id="arrowhead" markerWidth="10" markerHeight="7" refX="9" refY="3.5" orient="auto">
      <polygon points="0 0, 10 3.5, 0 7" fill="#6366f1"/>
    </marker>
    <marker id="arrowhead-cyan" markerWidth="10" markerHeight="7" refX="9" refY="3.5" orient="auto">
      <polygon points="0 0, 10 3.5, 0 7" fill="#22d3ee"/>
    </marker>
    <marker id="arrowhead-purple" markerWidth="10" markerHeight="7" refX="9" refY="3.5" orient="auto">
      <polygon points="0 0, 10 3.5, 0 7" fill="#a78bfa"/>
    </marker>
    <linearGradient id="bg-grad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#0f172a"/>
      <stop offset="100%" stop-color="#1e293b"/>
    </linearGradient>
    <linearGradient id="box-lead" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="#1e293b"/>
      <stop offset="100%" stop-color="#0f172a"/>
    </linearGradient>
    <linearGradient id="box-relay" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="#312e81"/>
      <stop offset="100%" stop-color="#1e1b4b"/>
    </linearGradient>
    <linearGradient id="box-langgraph" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="#3730a3"/>
      <stop offset="100%" stop-color="#312e81"/>
    </linearGradient>
    <linearGradient id="box-heart" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="#0f172a"/>
      <stop offset="100%" stop-color="#1a1a2e"/>
    </linearGradient>
    <filter id="glow">
      <feGaussianBlur stdDeviation="3" result="blur"/>
      <feComposite in="SourceGraphic" in2="blur" operator="over"/>
    </filter>
  </defs>

  <!-- Background -->
  <rect width="1200" height="700" fill="url(#bg-grad)" rx="12"/>

  <!-- Grid dots -->
'''

# Add subtle grid dots
for x in range(20, 1200, 40):
    for y in range(20, 700, 40):
        svg_content += f'  <circle cx="{x}" cy="{y}" r="0.8" fill="#334155" opacity="0.6"/>\n'

svg_content += '''
  <!-- Title -->
  <text x="600" y="38" text-anchor="middle" class="title">SME AI Audit System — Architecture</text>
  <line x1="340" y1="50" x2="860" y2="50" stroke="#6366f1" stroke-width="1.5" stroke-opacity="0.4"/>

  <!-- ===================== LEAD SOURCES ===================== -->
  <rect x="80" y="70" width="1040" height="70" rx="8" fill="#0f172a" stroke="#334155" stroke-width="1"/>
  <text x="100" y="85" class="subtitle" font-size="11" fill="#6366f1" font-weight="600" letter-spacing="1">LEAD SOURCES</text>

  <!-- LinkedIn Ad -->
  <rect x="110" y="95" width="120" height="36" rx="6" fill="#1e293b" stroke="#6366f1" stroke-width="1.5" stroke-opacity="0.7"/>
  <text x="170" y="112" text-anchor="middle" class="box-label" fill="#e2e8f0">LinkedIn Ad</text>
  <text x="170" y="124" text-anchor="middle" class="box-sub">Paid Traffic</text>

  <!-- Arrow -->
  <line x1="230" y1="113" x2="270" y2="113" class="arrow"/>
  <polygon points="268,109 280,113 268,117" fill="#6366f1"/>

  <!-- Landing Page Form -->
  <rect x="285" y="95" width="130" height="36" rx="6" fill="#1e293b" stroke="#6366f1" stroke-width="1.5" stroke-opacity="0.7"/>
  <text x="350" y="112" text-anchor="middle" class="box-label">Landing Page</text>
  <text x="350" y="124" text-anchor="middle" class="box-sub">Form Capture</text>

  <!-- Arrow -->
  <line x1="415" y1="113" x2="455" y2="113" class="arrow"/>
  <polygon points="453,109 465,113 453,117" fill="#6366f1"/>

  <!-- OpnForm -->
  <rect x="470" y="95" width="100" height="36" rx="6" fill="#1e293b" stroke="#6366f1" stroke-width="1.5" stroke-opacity="0.7"/>
  <text x="520" y="112" text-anchor="middle" class="box-label">OpnForm</text>
  <text x="520" y="124" text-anchor="middle" class="box-sub">Forms</text>

  <!-- Arrow -->
  <line x1="570" y1="113" x2="610" y2="113" class="arrow"/>
  <polygon points="608,109 620,113 608,117" fill="#6366f1"/>

  <!-- Lead Capture Relay -->
  <rect x="625" y="88" width="160" height="50" rx="8" fill="#312e81" stroke="#6366f1" stroke-width="2"/>
  <text x="705" y="108" text-anchor="middle" class="box-label" fill="#f8fafc">Lead Capture Relay</text>
  <text x="705" y="122" text-anchor="middle" class="box-sub">:3002</text>

  <!-- ===================== LEAD CAPTURE RELAY → backend ===================== -->
  <!-- Arrow Relay → Directus -->
  <line x1="705" y1="138" x2="705" y2="168" class="arrow"/>
  <polygon points="701,166 705,178 709,166" fill="#6366f1"/>

  <!-- Arrow Relay → PostgreSQL label -->
  <line x1="785" y1="138" x2="870" y2="138" class="arrow"/>
  <polygon points="868,134 880,138 868,142" fill="#6366f1"/>

  <!-- ===================== DATA LAYER ===================== -->
  <rect x="80" y="185" width="1040" height="95" rx="8" fill="#0f172a" stroke="#334155" stroke-width="1"/>
  <text x="100" y="200" class="subtitle" font-size="11" fill="#6366f1" font-weight="600" letter-spacing="1">DATA LAYER</text>

  <!-- Directus box -->
  <rect x="110" y="210" width="200" height="58" rx="8" fill="#1e293b" stroke="#6366f1" stroke-width="1.5" stroke-opacity="0.7"/>
  <text x="210" y="232" text-anchor="middle" class="box-label" fill="#f8fafc">Directus</text>
  <text x="210" y="246" text-anchor="middle" class="box-sub">Admin UI (:3020)</text>

  <!-- PostgreSQL box -->
  <rect x="485" y="210" width="220" height="58" rx="8" fill="#1e293b" stroke="#6366f1" stroke-width="1.5" stroke-opacity="0.7"/>
  <text x="595" y="232" text-anchor="middle" class="box-label" fill="#f8fafc">PostgreSQL</text>
  <text x="595" y="246" text-anchor="middle" class="box-sub">sme_audit DB (:5432)</text>

  <!-- MinIO box -->
  <rect x="870" y="210" width="210" height="58" rx="8" fill="#1e293b" stroke="#6366f1" stroke-width="1.5" stroke-opacity="0.7"/>
  <text x="975" y="232" text-anchor="middle" class="box-label" fill="#f8fafc">MinIO</text>
  <text x="975" y="246" text-anchor="middle" class="box-sub">Object Storage (:3030)</text>

  <!-- ===================== LANGGRAPH COORDINATOR ===================== -->
  <rect x="80" y="295" width="1040" height="115" rx="8" fill="#0f172a" stroke="#6366f1" stroke-width="1.5" stroke-opacity="0.6"/>
  <text x="100" y="310" class="subtitle" font-size="11" fill="#6366f1" font-weight="600" letter-spacing="1">LANGGRAPH COORDINATOR</text>

  <!-- Module boxes - 6 in a horizontal flow -->
  <!-- Each box: 130x62 -->
  <!-- Start x=110, spacing=155 -->
'''

modules = [
    ("INTAKE", "Lead Processing"),
    ("WORKFLOW\nMAPPING", "Route Audit Path"),
    ("BOTTLENECK\nANALYSIS", "Find Gaps"),
    ("LEAKAGE\nSCORING", "Score Revenue Loss"),
    ("OPPORTUNITY\nID", "Spot Opportunities"),
    ("REPORT\nGENERATION", "Build Report"),
]

for i, (name, sub) in enumerate(modules):
    x = 110 + i * 155
    svg_content += f'''  <!-- Module {i+1}: {name.replace(chr(10), ' ')} -->
  <rect x="{x}" y="320" width="130" height="78" rx="8" fill="#312e81" stroke="#6366f1" stroke-width="1.5"/>
  <text x="{x+65}" y="348" text-anchor="middle" class="box-label" fill="#f8fafc" font-size="11">{name.replace(chr(10), ' ')}</text>
  <text x="{x+65}" y="363" text-anchor="middle" class="box-sub">{sub}</text>
'''
    if i < 5:
        # Arrow between modules
        ax = x + 130
        ay = 359
        svg_content += f'''  <rect x="{ax}" y="{ay-4}" width="25" height="8" rx="3" fill="#6366f1" stroke="none"/>
  <polygon points="{ax+23},{ay-4} {ax+30},{ay} {ax+23},{ay+4}" fill="#6366f1"/>
  <line x1="{ax+2}" y1="{ay}" x2="{ax+23}" y2="{ay}" stroke="#1e1b4b" stroke-width="1.5"/>
'''

svg_content += '''
  <!-- ===================== ECHO + DARWIN HEART ===================== -->
  <rect x="370" y="425" width="460" height="95" rx="10" fill="#0f172a" stroke="#22d3ee" stroke-width="2"/>
  <text x="600" y="443" text-anchor="middle" class="box-label" fill="#22d3ee" font-size="13">ECHO + DARWIN HEART</text>
  <text x="600" y="458" text-anchor="middle" class="box-sub" fill="#67e8f9" font-size="11">Self-Improvement Loop — feedback from coordinator adapts future cycles</text>

  <!-- Feedback loop: coordinator bottom → ECHO/DARWIN -->
  <!-- Arrow going from LangGraph bottom center (600, 395+115=510) up to ECHO top -->
  <path d="M600,510 C600,540 600,555 600,460" class="arrow-feedback"/>
  <polygon points="596,464 600,452 604,464" fill="#22d3ee"/>

  <!-- Feedback loop back: ECHO/DARWIN → LangGraph modules (via re-ingestion) -->
  <path d="M370,472 C280,472 200,472 120,480 C100,484 80,490 80,515" class="arrow-feedback" stroke-dasharray="6,4"/>
  <polygon points="80,511 74,520 86,520" fill="#22d3ee"/>

  <!-- Re-ingest arrow from ECHO/DARWIN back to Lead Capture Relay -->
  <path d="M830,472 C920,472 980,472 1010,340 C1020,310 1020,250 800,250" class="arrow-feedback" stroke-dasharray="6,4"/>

  <!-- ===================== REPORT DELIVERY ===================== -->
  <rect x="80" y="535" width="1040" height="108" rx="8" fill="#0f172a" stroke="#334155" stroke-width="1"/>
  <text x="100" y="550" class="subtitle" font-size="11" fill="#a78bfa" font-weight="600" letter-spacing="1">REPORT DELIVERY</text>

  <!-- Reports/generate_report.py -->
  <rect x="110" y="565" width="180" height="58" rx="8" fill="#1e293b" stroke="#a78bfa" stroke-width="1.5" stroke-opacity="0.7"/>
  <text x="200" y="587" text-anchor="middle" class="box-label" fill="#f8fafc">reports/</text>
  <text x="200" y="601" text-anchor="middle" class="box-label" fill="#f8fafc">generate_report.py</text>
  <text x="200" y="615" text-anchor="middle" class="box-sub">DOCX Builder</text>

  <!-- Arrow to n8n -->
  <rect x="295" y="585" width="55" height="8" rx="3" fill="#a78bfa"/>
  <polygon points="348,585 360,589 348,593" fill="#a78bfa"/>
  <line x1="305" y1="589" x2="348" y2="589" stroke="#1e1b4b" stroke-width="1.5"/>
  <line x1="295" y1="582" x2="350" y2="582" class="arrow-delivery" stroke-dasharray="none" stroke="#a78bfa"/>
  <line x1="295" y1="589" x2="350" y2="589" class="arrow-delivery" stroke-dasharray="none" stroke="#a78bfa"/>
  <line x1="295" y1="596" x2="350" y2="596" class="arrow-delivery" stroke-dasharray="none" stroke="#a78bfa"/>

  <!-- Generic connector arrow -->
  <line x1="290" y1="594" x2="340" y2="594" class="arrow-delivery"/>
  <polygon points="338,590 350,594 338,598" fill="#a78bfa"/>

  <!-- n8n -->
  <rect x="355" y="565" width="160" height="58" rx="8" fill="#1e293b" stroke="#a78bfa" stroke-width="1.5" stroke-opacity="0.7"/>
  <text x="435" y="587" text-anchor="middle" class="box-label" fill="#f8fafc">n8n</text>
  <text x="435" y="601" text-anchor="middle" class="box-sub">Workflow (:5678)</text>

  <!-- Arrow to Resend -->
  <line x1="515" y1="594" x2="570" y2="594" class="arrow-delivery"/>
  <polygon points="568,590 580,594 568,598" fill="#a78bfa"/>

  <!-- Resend -->
  <rect x="585" y="565" width="150" height="58" rx="8" fill="#1e293b" stroke="#a78bfa" stroke-width="1.5" stroke-opacity="0.7"/>
  <text x="660" y="587" text-anchor="middle" class="box-label" fill="#f8f8f8">Resend</text>
  <text x="660" y="601" text-anchor="middle" class="box-sub">Email API</text>

  <!-- Arrow to Client -->
  <line x1="735" y1="594" x2="800" y2="594" class="arrow-delivery"/>
  <polygon points="798,590 810,594 798,598" fill="#a78bfa"/>

  <!-- Client box -->
  <rect x="815" y="565" width="160" height="58" rx="8" fill="#1e293b" stroke="#a78bfa" stroke-width="1.5" stroke-opacity="0.7"/>
  <text x="895" y="587" text-anchor="middle" class="box-label" fill="#f8fafc">Client</text>
  <text x="895" y="601" text-anchor="middle" class="box-sub">Receives DOCX Report</text>

  <!-- ===================== EXTERNAL SERVICES ===================== -->
  <rect x="995" y="535" width="125" height="108" rx="6" fill="#0f172a" stroke="#334155" stroke-width="1" opacity="0"/>
  <!-- OpenRouter & Resend & Make.com as small pills top-right -->
  <rect x="990" y="420" width="130" height="75" rx="6" fill="#0f172a" stroke="#334155" stroke-width="1"/>
  <text x="1005" y="435" font-size="10" fill="#6366f1" font-weight="600" letter-spacing="0.5">EXTERNAL APIs</text>

  <rect x="1000" y="445" width="110" height="22" rx="11" fill="#312e81" stroke="#6366f1" stroke-width="1" stroke-opacity="0.6"/>
  <text x="1055" y="460" text-anchor="middle" class="box-label" font-size="10">OpenRouter</text>

  <rect x="1000" y="472" width="110" height="22" rx="11" fill="#1e293b" stroke="#a78bfa" stroke-width="1" stroke-opacity="0.6"/>
  <text x="1055" y="487" text-anchor="middle" class="box-sub" font-size="10">Resend Email</text>

  <!-- ===================== LEGEND ===================== -->
  <rect x="80" y="655" width="1040" height="35" rx="6" fill="#0f172a" stroke="#334155" stroke-width="1" opacity="0.8"/>
  <text x="100" y="675" class="box-sub" font-size="10">LEGEND:</text>

  <!-- Indigo arrow -->
  <line x1="170" y1="672" x2="210" y2="672" stroke="#6366f1" stroke-width="2"/>
  <polygon points="208,668 218,672 208,676" fill="#6366f1"/>
  <text x="225" y="675" class="box-sub" font-size="10">Data Flow</text>

  <!-- Cyan dashed -->
  <line x1="310" y1="672" x2="360" y2="672" stroke="#22d3ee" stroke-width="1.8" stroke-dasharray="6,4"/>
  <polygon points="358,668 368,672 358,676" fill="#22d3ee"/>
  <text x="375" y="675" class="box-sub" font-size="10" fill="#67e8f9">Self-Improvement Loop</text>

  <!-- Purple arrow -->
  <line x1="525" y1="672" x2="565" y2="672" stroke="#a78bfa" stroke-width="2"/>
  <polygon points="563,668 573,672 563,676" fill="#a78bfa"/>
  <text x="580" y="675" class="box-sub" font-size="10">Report Delivery</text>

  <!-- Port labels -->
  <text x="680" y="675" class="box-sub" font-size="10" fill="#475569">Ports: :3002 Lead Relay | :3020 Directus | :3030 MinIO | :5432 PostgreSQL | :5678 n8n</text>

</svg>'''

with open('/Users/root1/sme-audit-system/docs/investor/architecture-diagram.svg', 'w') as f:
    f.write(svg_content)

print(f"SVG written: {len(svg_content)} chars")
