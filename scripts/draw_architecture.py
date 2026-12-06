"""Draws docs/diagrams/architecture.svg, the solution architecture.

Layout follows the course's canonical "(6) Case and Workflow Intelligence"
diagram, with the extraction step borrowed from "(1) Document Intelligence".
Run: python scripts/draw_architecture.py
"""
from pathlib import Path

W, H = 1280, 720
NAVY, TEAL, PURPLE, RED, GRAY = "#1f4e79", "#0f766e", "#6b3fa0", "#b3261e", "#5b6672"
out = []


def box(x, y, w, h, title, sub="", color=NAVY, num=None, fill="#ffffff", dash=False):
    d = ' stroke-dasharray="6 4"' if dash else ""
    out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="{fill}" stroke="{color}" stroke-width="2"{d}/>')
    ty = y + 28
    if num:
        out.append(f'<circle cx="{x+2}" cy="{y+2}" r="12" fill="{color}" stroke="#fff" stroke-width="2"/>'
                   f'<text x="{x+2}" y="{y+6.5}" font-size="12.5" font-weight="700" fill="#fff" text-anchor="middle">{num}</text>')
    for i, line in enumerate(title.split("|")):
        out.append(f'<text x="{x+w/2}" y="{ty+i*17}" font-size="14.5" font-weight="700" fill="{color}" text-anchor="middle">{line}</text>')
    for i, line in enumerate(sub.split("|") if sub else []):
        out.append(f'<text x="{x+w/2}" y="{ty+len(title.split("|"))*17+6+i*15}" font-size="12" fill="#33404d" text-anchor="middle">{line}</text>')


def arrow(x1, y1, x2, y2, color="#33404d", label="", lx=None, ly=None, dash=False, both=False, anchor="middle"):
    d = ' stroke-dasharray="5 4"' if dash else ""
    s = ' marker-start="url(#a)"' if both else ""
    out.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="2"{d} marker-end="url(#a)"{s}/>')
    if label:
        lx = lx if lx is not None else (x1 + x2) / 2
        ly = ly if ly is not None else (y1 + y2) / 2 - 6
        for i, line in enumerate(label.split("|")):
            out.append(f'<text x="{lx}" y="{ly+i*13}" font-size="11.5" fill="{color}" text-anchor="{anchor}">{line}</text>')


def poly(points, color="#33404d", label="", lx=0, ly=0, dash=False):
    d = ' stroke-dasharray="5 4"' if dash else ""
    pts = " ".join(f"{x},{y}" for x, y in points)
    out.append(f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="2"{d} marker-end="url(#a)"/>')
    for i, line in enumerate(label.split("|") if label else []):
        out.append(f'<text x="{lx}" y="{ly+i*13}" font-size="11.5" fill="{color}" text-anchor="middle">{line}</text>')


out.append(f'<rect width="{W}" height="{H}" fill="#ffffff"/>')
out.append(f'<text x="40" y="40" font-size="22" font-weight="800" fill="{NAVY}">CaseSort AI — Solution Architecture</text>')
out.append(f'<text x="40" y="62" font-size="13" fill="{GRAY}">Canonical pattern: (6) Case and Workflow Intelligence Agentic AI Pipeline, with the extraction step from (1) Document Intelligence</text>')

# pipeline container
W, H = 1280, 775
CY = 170
out[0] = f'<rect width="{W}" height="{H}" fill="#ffffff"/>'
out.append(f'<rect x="190" y="{CY}" width="900" height="470" rx="14" fill="#f3f7fb" stroke="{NAVY}" stroke-width="2.5"/>')
out.append(f'<rect x="190" y="{CY}" width="900" height="34" rx="14" fill="{NAVY}"/><rect x="190" y="{CY+20}" width="900" height="14" fill="{NAVY}"/>')
out.append(f'<text x="790" y="{CY+23}" font-size="15" font-weight="700" fill="#fff" text-anchor="middle">CASESORT AI PIPELINE  (Python · Flask · SQLite)</text>')

# outside: trigger, output, external dependency, people
box(30, 280, 135, 120, "Case trigger", "New document:|scan, portal upload,|intake form, email", GRAY, fill="#f6f7f9")
box(1115, 245, 145, 185, "Outcome", "Who comes in first,|files ready|Cases + documents|by priority|Owned tasks|Attorney escalation", TEAL, fill="#eef8f6")
box(370, 84, 195, 58, "Anthropic Claude API", "optional · synthetic data only", GRAY, fill="#f6f7f9", dash=True)
box(790, 700, 300, 60, "People", "Paralegal · Office admin · Attorney", PURPLE, fill="#f5f0fb")

# top row
y, h, w = 235, 125, 155
xs = [215, 390, 565, 740, 915]
box(xs[0], y, w, h, "Case Intake|Service", "registers file under|a matter, reads text|(PDF, text, OCR)", NAVY, 1)
box(xs[1], y, w, h, "GenAI Extraction|Service", "proposes facts and|dates, each with an|exact source quote", NAVY, 2)
box(xs[2], y, w, h, "Case Record +|State Store", "matters, documents,|names, dates, flags,|tasks; search (SQLite)", NAVY, 3)
box(xs[3], y, w, h, "Workflow|Orchestrator", "runs the pipeline,|applies review|actions + rules", NAVY, 4)
box(xs[4], y, w, h, "Task + Queue|Service", "owned tasks; Coming|in list; case and|document priority", NAVY, 5)

# bottom row
by = 470
box(565, by, w, h, "Deadline +|SLA Monitor", "missing date,|date conflict,|overdue tasks", NAVY, 6)
box(815, by, 135, h, "Human|Workbench", "Coming in · search|confirm · correct|override · decide", PURPLE, 7, fill="#faf7fd")
box(963, by, 112, h, "Outcome +|Audit Record", "every action,|who + when", NAVY, 8)

# control gate (applies on the 2 -> 3 arrow, marked C)
out.append(f'<rect x="215" y="378" width="330" height="62" rx="8" fill="#fff4f2" stroke="{RED}" stroke-width="1.6"/>')
out.append(f'<text x="380" y="398" font-size="12.5" font-weight="700" fill="{RED}" text-anchor="middle">(C) CONTROL: checks before anything is stored</text>')
out.append(f'<text x="380" y="415" font-size="11.5" fill="#5a1d18" text-anchor="middle">quote must appear in the document · date must parse</text>')
out.append(f'<text x="380" y="430" font-size="11.5" fill="#5a1d18" text-anchor="middle">no advice / case-value language · else dropped + logged</text>')
out.append(f'<circle cx="555" cy="279" r="9" fill="{RED}"/><text x="555" y="283" font-size="11" font-weight="700" fill="#fff" text-anchor="middle">C</text>')

# human authority note
out.append(f'<rect x="215" y="455" width="330" height="140" rx="8" fill="#ffffff" stroke="{PURPLE}" stroke-width="1.6" stroke-dasharray="5 4"/>')
notes = ["HUMAN AUTHORITY + BOUNDARIES",
         "• Nothing is confirmed without staff review",
         "• Conflicting dates are flagged, never guessed",
         "• Hearing / deadline conflicts: attorney decides",
         "• No legal advice or case value shown",
         "• No outside contact · role-based matter access"]
for i, n in enumerate(notes):
    out.append(f'<text x="230" y="{480+i*20}" font-size="12.5" font-weight="{700 if i == 0 else 400}" fill="{PURPLE if i == 0 else "#33404d"}">{n}</text>')

# arrows
arrow(165, 340, 213, 340)
for a, b in zip(xs, xs[1:]):
    arrow(a + w, 297, b - 2, 297)
arrow(915 + w, 297, 1113, 297, TEAL)

arrow(467, 144, 467, 233, GRAY, dash=True, both=True)
out.append(f'<text x="575" y="108" font-size="11.5" fill="{GRAY}">document text out, JSON candidates in</text>')
out.append(f'<text x="575" y="123" font-size="11.5" fill="{GRAY}">if the call fails: offline rules are used</text>')
arrow(642, 362, 642, 468, NAVY, "dates", 652, 420, both=True, anchor="start")
poly([(720, 530), (790, 530), (790, 362)], RED, "", 0, 0)
out.append(f'<text x="745" y="410" font-size="11.5" fill="{RED}" text-anchor="middle">flags:</text>')
out.append(f'<text x="745" y="424" font-size="11.5" fill="{RED}" text-anchor="middle">missing /</text>')
out.append(f'<text x="745" y="438" font-size="11.5" fill="{RED}" text-anchor="middle">conflict /</text>')
out.append(f'<text x="745" y="452" font-size="11.5" fill="{RED}" text-anchor="middle">overdue</text>')
poly([(840, 468), (840, 400), (815, 400), (815, 364)], PURPLE)
out.append(f'<text x="848" y="432" font-size="11.5" fill="{PURPLE}" text-anchor="start">review</text>')
out.append(f'<text x="848" y="446" font-size="11.5" fill="{PURPLE}" text-anchor="start">actions</text>')
arrow(925, 362, 925, 468, PURPLE, "queue +|tasks", 933, 410, both=True, anchor="start")
arrow(950, 532, 961, 532, NAVY, both=True)
out.append(f'<text x="1019" y="625" font-size="11" fill="{GRAY}" text-anchor="middle">every step logs here</text>')
arrow(882, 698, 882, 597, PURPLE, both=True)

svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="Helvetica, Arial, sans-serif">'
       '<defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
       '<path d="M0,0 L10,5 L0,10 z" fill="context-stroke"/></marker></defs>' + "".join(out) + "</svg>")
p = Path(__file__).resolve().parents[1] / "docs" / "diagrams" / "architecture.svg"
p.write_text(svg)
print("wrote", p)
