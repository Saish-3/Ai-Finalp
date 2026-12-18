from pathlib import Path
from typing import Optional
from xml.sax.saxutils import escape
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, ListFlowable, ListItem
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from backend.config import OUTPUT_DIR
from backend.schemas import AnalysisResult, HumanVerification

_CATEGORY_LABELS = {
    "unreadable_text": "Unreadable text",
    "uncertain_arrow": "Uncertain arrow",
    "missing_connection": "Missing connection",
    "potentially_incorrect": "Potentially incorrect interpretation",
}


def _format_flag(flag) -> str:
    label = _CATEGORY_LABELS.get(flag.category, flag.category)
    target = f" ({flag.target_id})" if flag.target_id else ""
    return f"[{flag.source} | {flag.severity} | {label}{target}] {flag.message}"


def write_markdown(
    analysis_id: int,
    filename: str,
    prompt_type: str,
    result: AnalysisResult,
    verification: Optional[HumanVerification] = None,
):
    Path(OUTPUT_DIR).mkdir(exist_ok=True)
    path = Path(OUTPUT_DIR) / f"analysis_{analysis_id}.md"
    lines = [
        f"# VisioAI Analysis #{analysis_id}", "",
        f"- **Image:** {filename}",
        f"- **Prompt mode:** {prompt_type}",
        f"- **Image type:** {result.image_type}", "",
        "## Description", result.description, "", "## Components"
    ]
    for c in result.components:
        line = f"- **{c.id} — {c.label}** ({c.type}; confidence: {c.confidence})"
        if c.description:
            line += f": {c.description}"
        lines.append(line)
    lines += ["", "## Relationships"]
    for r in result.relationships:
        line = f"- {r.source} → {r.target} ({r.type}; confidence: {r.confidence})"
        if r.label:
            line += f": {r.label}"
        lines.append(line)

    lines += [
        "", "## Confidence & Error Detection",
        f"> {result.confidence_disclaimer}",
    ]
    if result.flags:
        lines.extend(f"- {_format_flag(f)}" for f in result.flags)
    else:
        lines.append("- No issues flagged.")

    ver = verification or HumanVerification()
    lines += [
        "", "## Human Verification",
        f"- **Status:** {ver.status}",
        f"- **Verified at:** {ver.verified_at or 'Not yet verified'}",
        f"- **Notes:** {ver.notes or 'None'}",
    ]

    for title, values in [
        ("Step-by-step explanation", result.steps),
        ("Observations", result.observations),
        ("Uncertainties", result.uncertainties),
        ("Limitations", result.limitations),
    ]:
        lines += ["", f"## {title}"] + ([f"- {v}" for v in values] or ["- None reported."])
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def write_pdf(
    analysis_id: int,
    filename: str,
    prompt_type: str,
    result: AnalysisResult,
    verification: Optional[HumanVerification] = None,
):
    Path(OUTPUT_DIR).mkdir(exist_ok=True)
    path = Path(OUTPUT_DIR) / f"analysis_{analysis_id}.pdf"
    styles = getSampleStyleSheet()
    ver = verification or HumanVerification()
    story = [
        Paragraph("VisioAI — Visual Interpretation Report", styles["Title"]),
        Spacer(1, 4 * mm),
        Paragraph(f"Analysis #{analysis_id} | Image: {escape(filename)} | Prompt: {escape(prompt_type)}", styles["Normal"]),
        Spacer(1, 4 * mm),
        Paragraph("Image classification", styles["Heading2"]),
        Paragraph(escape(result.image_type), styles["BodyText"]),
        Paragraph("Description", styles["Heading2"]),
        Paragraph(escape(result.description), styles["BodyText"]),
        Paragraph("Confidence note", styles["Heading2"]),
        Paragraph(escape(result.confidence_disclaimer), styles["BodyText"]),
    ]
    sections = [
        ("Components", [f"{c.id}: {c.label} ({c.type}; {c.confidence} confidence)" for c in result.components]),
        (
            "Relationships",
            [
                f"{r.source} to {r.target}: {r.type} ({r.confidence} confidence)"
                + (f" — {r.label}" if r.label else "")
                for r in result.relationships
            ],
        ),
        ("Detected flags", [_format_flag(f) for f in result.flags]),
        (
            "Human verification",
            [
                f"Status: {ver.status}",
                f"Verified at: {ver.verified_at or 'Not yet verified'}",
                f"Notes: {ver.notes or 'None'}",
            ],
        ),
        ("Step-by-step explanation", result.steps),
        ("Observations", result.observations),
        ("Uncertainties", result.uncertainties),
        ("Limitations", result.limitations),
    ]
    for heading, items in sections:
        story.append(Paragraph(heading, styles["Heading2"]))
        if items:
            story.append(ListFlowable([ListItem(Paragraph(escape(str(x)), styles["BodyText"])) for x in items], bulletType="bullet"))
        else:
            story.append(Paragraph("None reported.", styles["BodyText"]))
    SimpleDocTemplate(str(path), pagesize=A4, rightMargin=18 * mm, leftMargin=18 * mm).build(story)
    return path
