"""Resume rendering and export to DOCX / PDF / plain text.

Rendering works from the structured resume content so that accepted Studio
edits are reflected in every export. PDF generation uses PyMuPDF's HTML/CSS
Story engine; DOCX generation uses python-docx. Nothing leaves the machine.
"""
from __future__ import annotations

import html
import io
import re
from typing import Any

from ...core.utils import AppError


class ExportError(AppError):
    def __init__(self, message: str):
        super().__init__(message, status_code=500, code="export_error")


ACCENT = "#4338CA"
INK = "#101828"
MUTED = "#475467"
LINE = "#D0D5DD"


def _val(field: Any) -> str | None:
    if isinstance(field, dict):
        value = field.get("value")
        return str(value).strip() if value else None
    return str(field).strip() if field else None


def _contact_parts(content: dict) -> tuple[str, list[str]]:
    contact = content.get("contact") or {}
    name = _val(contact.get("name")) or "Your Name"
    parts: list[str] = []
    for key in ("email", "phone", "location", "linkedin", "website"):
        v = _val(contact.get(key))
        if v:
            parts.append(v)
    for url in contact.get("websites") or []:
        if url and url not in parts:
            parts.append(url)
    return name, parts


def _date_line(start: str | None, end: str | None, is_current: bool = False) -> str:
    if not start and not end:
        return ""
    if is_current or (end and end.lower() == "present"):
        return f"{start or ''} – Present".strip(" –")
    if start and end:
        return f"{start} – {end}"
    return start or end or ""


def _group_skills(content: dict) -> list[tuple[str, list[str]]]:
    groups: dict[str, list[str]] = {}
    seen: set[str] = set()
    for item in (content.get("skills") or []) + (content.get("tools") or []):
        name = (item.get("name") or "").strip() if isinstance(item, dict) else str(item).strip()
        if not name:
            continue
        key = name.lower()
        if key in seen:
            continue
        seen.add(key)
        category = (item.get("category") if isinstance(item, dict) else None) or "Skills"
        groups.setdefault(category, []).append(name)
    return list(groups.items())


def _role_bullet_groups(role: dict) -> list[tuple[dict | None, list[dict]]]:
    """Group bullets by assignment (labelled sub-role) in original order."""
    groups: list[tuple[dict | None, list[dict]]] = []
    assignments = {a.get("label"): a for a in (role.get("assignments") or [])}
    index: dict[str | None, int] = {}
    for bullet in role.get("bullets") or []:
        label = bullet.get("assignment")
        if label not in index:
            index[label] = len(groups)
            groups.append((assignments.get(label) if label else None, []))
        groups[index[label]][1].append(bullet)
    return groups


def render_resume_text(content: dict) -> str:
    """Plain-text rendering that round-trips cleanly through the extractor."""
    name, parts = _contact_parts(content)
    lines: list[str] = [name]
    if parts:
        lines.append(" | ".join(parts))
    lines.append("")

    summary = content.get("summary")
    if isinstance(summary, dict):
        summary = summary.get("text")
    if summary:
        lines += ["PROFESSIONAL SUMMARY", str(summary).strip(), ""]

    groups = _group_skills(content)
    if groups:
        lines.append("SKILLS & TOOLS")
        for category, items in groups:
            lines.append(f"{category}: {', '.join(items)}")
        lines.append("")

    roles = content.get("experience") or []
    if roles:
        lines.append("PROFESSIONAL EXPERIENCE")
        for role in roles:
            header_bits = [b for b in [role.get("title"), role.get("employer"), role.get("location")] if b]
            if header_bits:
                lines.append(" | ".join(header_bits))
            dates = _date_line(role.get("start_date"), role.get("end_date"), bool(role.get("is_current")))
            if dates:
                lines.append(dates)
            if role.get("context"):
                lines.append(f"Project: {role['context']}")
            for assignment, bullets in _role_bullet_groups(role):
                if assignment:
                    a_dates = _date_line(assignment.get("start_date"), assignment.get("end_date"), bool(assignment.get("is_current")))
                    lines.append(f"{assignment.get('label', 'Assignment')} | {a_dates}".strip(" |"))
                for bullet in bullets:
                    lines.append(f"• {bullet.get('text', '').strip()}")
            lines.append("")

    education = content.get("education") or []
    if education:
        lines.append("EDUCATION")
        for edu in education:
            bits = [b for b in [edu.get("degree"), edu.get("institution"), edu.get("location")] if b]
            line = " – ".join(bits[:2]) if bits else ""
            if len(bits) > 2:
                line = f"{bits[0]} – {bits[1]}, {bits[2]}"
            if edu.get("year"):
                line = f"{line} | {edu['year']}" if line else str(edu["year"])
            if line:
                lines.append(line)
        lines.append("")

    certifications = content.get("certifications") or []
    if certifications:
        lines.append("CERTIFICATIONS")
        for cert in certifications:
            text = cert.get("name") or ""
            if cert.get("issuer"):
                text += f" – {cert['issuer']}"
            if cert.get("year"):
                text += f" ({cert['year']})"
            lines.append(f"• {text}")
        lines.append("")

    projects = content.get("projects") or []
    if projects:
        lines.append("PROJECTS")
        for project in projects:
            head = project.get("name") or "Project"
            if project.get("description"):
                lines.append(f"{head} – {project['description']}")
            else:
                lines.append(head)
            for bullet in project.get("bullets") or []:
                lines.append(f"• {bullet.get('text', '').strip()}")
        lines.append("")

    for extra in content.get("additional_sections") or []:
        heading = (extra.get("heading") or "ADDITIONAL").upper()
        lines += [heading, (extra.get("text") or "").strip(), ""]

    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip() + "\n"


# --------------------------------------------------------------------------- #
# HTML (used for PDF)
# --------------------------------------------------------------------------- #
def resume_to_html(content: dict) -> str:
    esc = html.escape
    name, parts = _contact_parts(content)
    out: list[str] = ["<html><body>"]
    out.append(f"<h1>{esc(name)}</h1>")
    if parts:
        out.append(f'<p class="contact">{esc("  •  ".join(parts))}</p>')

    summary = content.get("summary")
    if isinstance(summary, dict):
        summary = summary.get("text")
    if summary:
        out.append("<h2>Professional Summary</h2>")
        out.append(f"<p>{esc(str(summary).strip())}</p>")

    groups = _group_skills(content)
    if groups:
        out.append("<h2>Skills &amp; Tools</h2>")
        for category, items in groups:
            out.append(f'<p class="skill"><b>{esc(category)}:</b> {esc(", ".join(items))}</p>')

    roles = content.get("experience") or []
    if roles:
        out.append("<h2>Professional Experience</h2>")
        for role in roles:
            title = esc(role.get("title") or "")
            employer = esc(role.get("employer") or "")
            location = esc(role.get("location") or "")
            dates = esc(_date_line(role.get("start_date"), role.get("end_date"), bool(role.get("is_current"))))
            left = " — ".join(b for b in [f"<b>{title}</b>" if title else "", employer] if b)
            right = " | ".join(b for b in [location, dates] if b)
            out.append('<table class="role"><tr>'
                       f'<td class="left">{left}</td><td class="right">{esc(right)}</td></tr></table>')
            if role.get("context"):
                out.append(f'<p class="meta">Project: {esc(role["context"])}</p>')
            for assignment, bullets in _role_bullet_groups(role):
                if assignment:
                    a_dates = _date_line(assignment.get("start_date"), assignment.get("end_date"), bool(assignment.get("is_current")))
                    label = " | ".join(b for b in [assignment.get("label") or "", a_dates] if b)
                    out.append(f'<p class="assignment">{esc(label)}</p>')
                out.append("<ul>")
                for bullet in bullets:
                    out.append(f"<li>{esc((bullet.get('text') or '').strip())}</li>")
                out.append("</ul>")
            out.append('<div class="spacer"></div>')

    education = content.get("education") or []
    if education:
        out.append("<h2>Education</h2>")
        for edu in education:
            degree = esc(edu.get("degree") or "")
            inst = esc(edu.get("institution") or "")
            loc = esc(edu.get("location") or "")
            year = esc(str(edu.get("year") or ""))
            left = " — ".join(b for b in [f"<b>{degree}</b>" if degree else "", inst] if b)
            right = " | ".join(b for b in [loc, year] if b)
            out.append('<table class="role"><tr>'
                       f'<td class="left">{left}</td><td class="right">{esc(right)}</td></tr></table>')

    certifications = content.get("certifications") or []
    if certifications:
        out.append("<h2>Certifications</h2><ul>")
        for cert in certifications:
            text = esc(cert.get("name") or "")
            if cert.get("issuer"):
                text += f" — {esc(cert['issuer'])}"
            if cert.get("year"):
                text += f" ({esc(str(cert['year']))})"
            out.append(f"<li>{text}</li>")
        out.append("</ul>")

    projects = content.get("projects") or []
    if projects:
        out.append("<h2>Projects</h2>")
        for project in projects:
            pname = esc(project.get("name") or "Project")
            desc = esc(project.get("description") or "")
            out.append(f'<p class="skill"><b>{pname}</b>' + (f" — {desc}" if desc else "") + "</p>")
            bullets = project.get("bullets") or []
            if bullets:
                out.append("<ul>")
                for bullet in bullets:
                    out.append(f"<li>{esc((bullet.get('text') or '').strip())}</li>")
                out.append("</ul>")

    for extra in content.get("additional_sections") or []:
        heading = esc((extra.get("heading") or "Additional").strip())
        out.append(f"<h2>{heading}</h2>")
        for para in (extra.get("text") or "").split("\n"):
            if para.strip():
                out.append(f"<p>{esc(para.strip())}</p>")

    out.append("</body></html>")
    return "".join(out)


PDF_CSS = f"""
body {{ font-family: sans-serif; font-size: 9.4pt; line-height: 1.36; color: {INK}; }}
h1 {{ font-size: 20pt; margin: 0 0 2pt 0; color: {INK}; }}
p {{ margin: 0 0 4pt 0; }}
p.contact {{ font-size: 8.8pt; color: {MUTED}; margin-bottom: 6pt; }}
h2 {{ font-size: 10.2pt; color: {ACCENT}; margin: 12pt 0 4pt 0; padding-bottom: 2pt; border-bottom: 1px solid {LINE}; }}
p.skill {{ margin-bottom: 3pt; }}
p.meta {{ font-size: 8.8pt; color: {MUTED}; margin: 1pt 0 2pt 0; }}
p.assignment {{ font-weight: bold; font-size: 9.4pt; color: #344054; margin: 5pt 0 2pt 0; }}
table.role {{ width: 100%; border-collapse: collapse; margin-top: 6pt; }}
table.role td {{ padding: 0; vertical-align: bottom; }}
td.left {{ text-align: left; }}
td.right {{ text-align: right; color: {MUTED}; font-size: 8.8pt; }}
ul {{ margin: 2pt 0 2pt 0; padding-left: 13pt; }}
li {{ margin-bottom: 2.4pt; }}
div.spacer {{ height: 3pt; }}
"""


def build_pdf(content: dict) -> bytes:
    try:
        import pymupdf
    except ImportError as exc:  # pragma: no cover
        raise ExportError("PDF export is not available: PyMuPDF is not installed.") from exc
    html_doc = resume_to_html(content)
    try:
        story = pymupdf.Story(html=html_doc, user_css=PDF_CSS)
        buffer = io.BytesIO()
        writer = pymupdf.DocumentWriter(buffer)
        mediabox = pymupdf.paper_rect("letter")
        where = mediabox + (54, 50, -54, -50)
        more = True
        guard = 0
        while more and guard < 40:
            device = writer.begin_page(mediabox)
            more, _ = story.place(where)
            story.draw(device)
            writer.end_page()
            guard += 1
        writer.close()
        data = buffer.getvalue()
    except ExportError:
        raise
    except Exception as exc:
        raise ExportError(f"PDF export failed: {exc}") from exc
    if not data.startswith(b"%PDF"):
        raise ExportError("PDF export failed to produce a valid PDF document.")
    return data


# --------------------------------------------------------------------------- #
# DOCX
# --------------------------------------------------------------------------- #
def build_docx(content: dict) -> bytes:
    try:
        from docx import Document
        from docx.enum.text import WD_TAB_ALIGNMENT
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn
        from docx.shared import Inches, Pt, RGBColor
    except ImportError as exc:  # pragma: no cover
        raise ExportError("DOCX export is not available: python-docx is not installed.") from exc

    doc = Document()
    section = doc.sections[0]
    section.page_width = Inches(8.5)
    section.page_height = Inches(11)
    section.left_margin = Inches(0.8)
    section.right_margin = Inches(0.8)
    section.top_margin = Inches(0.7)
    section.bottom_margin = Inches(0.7)
    content_width_in = 8.5 - 1.6

    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(10)
    normal.paragraph_format.space_after = Pt(2)
    normal.paragraph_format.space_before = Pt(0)

    accent = RGBColor(0x43, 0x38, 0xCA)
    ink = RGBColor(0x10, 0x18, 0x28)
    muted = RGBColor(0x47, 0x54, 0x67)

    def add_bottom_border(paragraph) -> None:
        p_pr = paragraph._p.get_or_add_pPr()
        p_bdr = OxmlElement("w:pBdr")
        bottom = OxmlElement("w:bottom")
        bottom.set(qn("w:val"), "single")
        bottom.set(qn("w:sz"), "6")
        bottom.set(qn("w:space"), "1")
        bottom.set(qn("w:color"), "D0D5DD")
        p_bdr.append(bottom)
        p_pr.append(p_bdr)

    def heading(text: str) -> None:
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(11)
        p.paragraph_format.space_after = Pt(4)
        run = p.add_run(text.upper())
        run.bold = True
        run.font.size = Pt(10.5)
        run.font.color.rgb = accent
        run.font.name = "Calibri"
        add_bottom_border(p)

    def two_col(left_runs: list[tuple[str, bool]], right_text: str, space_before: float = 5, size: float = 10.2) -> None:
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(space_before)
        p.paragraph_format.space_after = Pt(1)
        p.paragraph_format.tab_stops.add_tab_stop(Inches(content_width_in), WD_TAB_ALIGNMENT.RIGHT)
        for text, bold in left_runs:
            if not text:
                continue
            run = p.add_run(text)
            run.bold = bold
            run.font.size = Pt(size)
            run.font.color.rgb = ink
        if right_text:
            run = p.add_run("\t" + right_text)
            run.font.size = Pt(8.8)
            run.font.color.rgb = muted

    def bullet(text: str) -> None:
        p = doc.add_paragraph(style="List Bullet")
        p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.left_indent = Inches(0.22)
        run = p.add_run(text)
        run.font.size = Pt(9.8)
        run.font.color.rgb = ink

    name, parts = _contact_parts(content)
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(1)
    run = p.add_run(name)
    run.bold = True
    run.font.size = Pt(20)
    run.font.color.rgb = ink
    if parts:
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(4)
        run = p.add_run("  •  ".join(parts))
        run.font.size = Pt(9)
        run.font.color.rgb = muted

    summary = content.get("summary")
    if isinstance(summary, dict):
        summary = summary.get("text")
    if summary:
        heading("Professional Summary")
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(3)
        run = p.add_run(str(summary).strip())
        run.font.size = Pt(9.8)

    groups = _group_skills(content)
    if groups:
        heading("Skills & Tools")
        for category, items in groups:
            p = doc.add_paragraph()
            p.paragraph_format.space_after = Pt(2.5)
            run = p.add_run(f"{category}: ")
            run.bold = True
            run.font.size = Pt(9.6)
            run2 = p.add_run(", ".join(items))
            run2.font.size = Pt(9.6)

    roles = content.get("experience") or []
    if roles:
        heading("Professional Experience")
        for role in roles:
            title = role.get("title") or ""
            employer = role.get("employer") or ""
            dates = _date_line(role.get("start_date"), role.get("end_date"), bool(role.get("is_current")))
            right = " | ".join(b for b in [role.get("location") or "", dates] if b)
            two_col([(title, True), (" — " + employer if employer else "", False)], right, space_before=6)
            if role.get("context"):
                p = doc.add_paragraph()
                p.paragraph_format.space_after = Pt(1)
                run = p.add_run(f"Project: {role['context']}")
                run.italic = True
                run.font.size = Pt(9.2)
                run.font.color.rgb = muted
            for assignment, bullets in _role_bullet_groups(role):
                if assignment:
                    a_dates = _date_line(assignment.get("start_date"), assignment.get("end_date"), bool(assignment.get("is_current")))
                    p = doc.add_paragraph()
                    p.paragraph_format.space_before = Pt(5)
                    p.paragraph_format.space_after = Pt(1)
                    run = p.add_run(" | ".join(b for b in [assignment.get("label") or "", a_dates] if b))
                    run.bold = True
                    run.font.size = Pt(9.6)
                    run.font.color.rgb = RGBColor(0x34, 0x40, 0x54)
                for b in bullets:
                    bullet((b.get("text") or "").strip())

    education = content.get("education") or []
    if education:
        heading("Education")
        for edu in education:
            right_bits = [edu.get("location") or "", str(edu.get("year") or "")]
            two_col([(edu.get("degree") or "", True), (" — " + (edu.get("institution") or "") if edu.get("institution") else "", False)],
                    " | ".join(b for b in right_bits if b), space_before=4, size=9.8)

    certifications = content.get("certifications") or []
    if certifications:
        heading("Certifications")
        for cert in certifications:
            text = cert.get("name") or ""
            if cert.get("issuer"):
                text += f" — {cert['issuer']}"
            if cert.get("year"):
                text += f" ({cert['year']})"
            bullet(text)

    projects = content.get("projects") or []
    if projects:
        heading("Projects")
        for project in projects:
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(4)
            p.paragraph_format.space_after = Pt(1)
            run = p.add_run(project.get("name") or "Project")
            run.bold = True
            run.font.size = Pt(9.8)
            if project.get("description"):
                run2 = p.add_run(" — " + project["description"])
                run2.font.size = Pt(9.8)
            for b in project.get("bullets") or []:
                bullet((b.get("text") or "").strip())

    for extra in content.get("additional_sections") or []:
        heading((extra.get("heading") or "Additional").strip())
        for para in (extra.get("text") or "").split("\n"):
            if para.strip():
                p = doc.add_paragraph()
                run = p.add_run(para.strip())
                run.font.size = Pt(9.8)

    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()
