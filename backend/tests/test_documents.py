"""Document parsing and export tests (TXT / DOCX / PDF)."""
from __future__ import annotations

import io

import pytest

from app.services.documents.exporter import build_docx, build_pdf, render_resume_text
from app.services.documents.parsers import DocumentParseError, parse_document
from app.services.resume.extractor import extract_resume

from conftest import fixture_text, make_docx_from_text, make_pdf_from_text


def test_parse_txt_basic():
    text = fixture_text("nurse_resume.txt")
    parsed = parse_document(text.encode("utf-8"), "nurse.txt")
    assert parsed.file_type == "txt"
    assert "JORDAN AVERY" in parsed.text
    assert "PROFESSIONAL EXPERIENCE" in parsed.text


def test_parse_txt_handles_bom_and_cp1252():
    raw = "JANE DOE\njane@example.com\n" + "Registered Nurse with patient care experience. " * 3 + "\nCafé unit"
    parsed = parse_document(raw.encode("cp1252"), "legacy.txt")
    assert "Café" in parsed.text
    parsed_utf16 = parse_document(raw.encode("utf-16"), "utf16.txt")
    assert "JANE DOE" in parsed_utf16.text


def test_parse_docx_with_headings_bullets_and_glyph_lists():
    text = fixture_text("nurse_resume.txt")
    data = make_docx_from_text(text)
    parsed = parse_document(data, "nurse_resume.docx")
    assert parsed.file_type == "docx"
    assert "JORDAN AVERY" in parsed.text
    extracted = extract_resume(parsed.text)
    assert extracted["stats"]["role_count"] == 2
    assert extracted["experience"][0]["employer"] == "St. Example Regional Hospital"
    assert extracted["experience"][0]["bullets"], "DOCX list bullets must be preserved"
    assert any(s["name"] == "Patient Assessment" for s in extracted["skills"])
    assert extracted["certifications"], "certificates section must survive DOCX round trip"


def test_parse_pdf_text_extraction_and_extractor():
    text = fixture_text("accountant_resume.txt")
    data = make_pdf_from_text(text)
    parsed = parse_document(data, "accountant_resume.pdf")
    assert parsed.file_type == "pdf"
    assert parsed.page_count >= 1
    extracted = extract_resume(parsed.text)
    assert extracted["experience"][0]["employer"] == "Example Logistics Corp"
    assert extracted["experience"][0]["title"] == "Senior Accountant"
    assert len(extracted["experience"][0]["bullets"]) == 4


def test_reject_unsupported_extension():
    with pytest.raises(DocumentParseError) as exc:
        parse_document(b"hello world", "resume.exe")
    assert "Unsupported file type" in exc.value.message


def test_reject_fake_pdf_extension():
    with pytest.raises(DocumentParseError) as exc:
        parse_document(b"this is not a pdf at all", "fake.pdf")
    assert "not a valid PDF" in exc.value.message


def test_reject_fake_docx_extension():
    with pytest.raises(DocumentParseError) as exc:
        parse_document(b"PK but not really a zip", "fake.docx")
    assert "not a valid DOCX" in exc.value.message


def test_reject_docx_zip_without_document_body():
    buf = io.BytesIO()
    import zipfile

    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("hello.txt", "not a docx")
    with pytest.raises(DocumentParseError) as exc:
        parse_document(buf.getvalue(), "fake.docx")
    assert "document body" in exc.value.message


def test_reject_empty_and_too_short_files():
    with pytest.raises(DocumentParseError):
        parse_document(b"", "empty.txt")
    with pytest.raises(DocumentParseError):
        parse_document(b"short", "short.txt")


def test_reject_scanned_pdf_without_text():
    import pymupdf

    doc = pymupdf.open()
    page = doc.new_page()
    page.draw_rect(pymupdf.Rect(72, 72, 300, 200), color=(0, 0, 0), fill=(0.5, 0.5, 0.5))  # image-like blank page
    data = doc.tobytes()
    doc.close()
    with pytest.raises(DocumentParseError) as exc:
        parse_document(data, "scan.pdf")
    assert "No extractable text" in exc.value.message


def test_reject_corrupt_pdf():
    with pytest.raises(DocumentParseError):
        parse_document(b"%PDF-1.7\nthis is corrupt garbage", "corrupt.pdf")


def test_reject_oversized_upload():
    with pytest.raises(DocumentParseError) as exc:
        parse_document(b"x" * 5000, "big.txt", max_bytes=1024)
    assert "upload limit" in exc.value.message


def test_truncates_long_documents_with_warning():
    long_text = ("Professional with experience. " * 400)
    parsed = parse_document(long_text.encode("utf-8"), "long.txt", max_chars=500)
    assert len(parsed.text) <= 500
    assert any("truncated" in w.lower() for w in parsed.warnings)


def test_render_text_roundtrips_through_extractor():
    text = fixture_text("marketing_resume.txt")
    extracted = extract_resume(text)
    rendered = render_resume_text(extracted)
    re_extracted = extract_resume(rendered)
    assert re_extracted["experience"][0]["title"] == extracted["experience"][0]["title"]
    assert re_extracted["stats"]["bullet_count"] == extracted["stats"]["bullet_count"]
    assert re_extracted["contact"]["email"]["value"] == "riley.chen@example.com"


def test_docx_export_is_valid_and_reparseable():
    extracted = extract_resume(fixture_text("teacher_resume.txt"))
    data = build_docx(extracted)
    assert data[:2] == b"PK"
    parsed = parse_document(data, "export.docx")
    assert "TAYLOR MORGAN" in parsed.text
    assert "4th Grade Teacher" in parsed.text
    assert "Google Classroom" in parsed.text


def test_pdf_export_is_valid_and_reparseable():
    extracted = extract_resume(fixture_text("production_supervisor_resume.txt"))
    data = build_pdf(extracted)
    assert data[:5] == b"%PDF-"
    parsed = parse_document(data, "export.pdf")
    assert "CAMERON REYES" in parsed.text
    assert "Production Supervisor" in parsed.text
    assert "Lean Six Sigma" in parsed.text


def test_generated_edits_flow_into_exports():
    extracted = extract_resume(fixture_text("nurse_resume.txt"))
    extracted["summary"]["text"] = "UNIQUE SUMMARY SENTENCE for export verification."
    extracted["experience"][0]["bullets"][0]["text"] = "UNIQUE BULLET TEXT for export verification."
    docx_text = parse_document(build_docx(extracted), "x.docx").text
    pdf_text = parse_document(build_pdf(extracted), "x.pdf").text
    for blob in (docx_text, pdf_text):
        assert "UNIQUE SUMMARY SENTENCE" in blob
        assert "UNIQUE BULLET TEXT" in blob
