"""Document parsing for TXT, DOCX and PDF uploads.

Parsing is deterministic, local and defensive: uploads are validated by
extension and magic bytes, text is extracted in memory, and no temporary files
are written to disk.
"""
from __future__ import annotations

import io
import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from ...core.utils import AppError, normalize_newlines

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt"}
MAX_UNCOMPRESSED_DOCX_BYTES = 100 * 1024 * 1024


class DocumentParseError(AppError):
    def __init__(self, message: str):
        super().__init__(message, status_code=422, code="document_parse_error")


@dataclass
class ParsedDocument:
    text: str
    file_type: str
    page_count: int | None = None
    warnings: list[str] = field(default_factory=list)
    char_count: int = 0


def detect_file_type(filename: str, data: bytes) -> str:
    ext = Path(filename or "").suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise DocumentParseError(
            f"Unsupported file type '{ext or 'unknown'}'. Upload a PDF, DOCX or TXT file."
        )
    if not data:
        raise DocumentParseError("The uploaded file is empty.")
    if ext == ".pdf":
        if not data.lstrip()[:5].startswith(b"%PDF"):
            raise DocumentParseError("This file has a .pdf extension but is not a valid PDF document.")
        return "pdf"
    if ext == ".docx":
        if not zipfile.is_zipfile(io.BytesIO(data)):
            raise DocumentParseError(
                "This file has a .docx extension but is not a valid DOCX document. "
                "Legacy .doc files are not supported — save it as .docx, PDF or TXT."
            )
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            names = set(zf.namelist())
            if "word/document.xml" not in names:
                raise DocumentParseError("This DOCX file does not contain a readable document body.")
            total = sum(info.file_size for info in zf.infolist())
            if total > MAX_UNCOMPRESSED_DOCX_BYTES:
                raise DocumentParseError("This DOCX file expands to an unsafe size and was rejected.")
        return "docx"
    # plain text: make sure it is decodable
    _decode_text(data)
    return "txt"


def _decode_text(data: bytes) -> tuple[str, str | None]:
    if data.startswith(b"\xff\xfe") or data.startswith(b"\xfe\xff"):
        return data.decode("utf-16"), None
    try:
        return data.decode("utf-8-sig"), None
    except UnicodeDecodeError:
        pass
    try:
        return data.decode("cp1252"), None
    except UnicodeDecodeError:
        return data.decode("latin-1", errors="replace"), "Some characters could not be decoded cleanly."


def _clean_extracted_text(text: str) -> str:
    text = normalize_newlines(text or "")
    text = text.replace("\u00a0", " ").replace("\t", " ").replace("\x0c", "\n")
    text = re.sub(r"[\u200b\u200e\u200f\ufeff]", "", text)
    lines = [re.sub(r"[ ]{2,}", "  ", ln).rstrip() for ln in text.split("\n")]
    text = "\n".join(lines)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _parse_pdf(data: bytes, max_chars: int) -> ParsedDocument:
    try:
        import pymupdf
    except ImportError as exc:  # pragma: no cover - dependency present in requirements
        raise DocumentParseError("PDF support is not installed on the server.") from exc
    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception as exc:
        raise DocumentParseError("The PDF could not be opened. It may be corrupted or password-protected.") from exc
    try:
        if doc.needs_pass and not doc.authenticate(""):
            raise DocumentParseError("This PDF is password-protected. Remove the password and upload it again.")
        pages: list[str] = []
        for page in doc:
            pages.append(page.get_text("text") or "")
        page_count = doc.page_count
    finally:
        doc.close()
    text = _clean_extracted_text("\n".join(pages))
    warnings: list[str] = []
    if len(text) < 20:
        raise DocumentParseError(
            "No extractable text was found in this PDF. It may be a scanned image; "
            "export a text-based PDF or upload a DOCX/TXT version."
        )
    if len(text) > max_chars:
        text = text[:max_chars]
        warnings.append("The document was longer than expected and was truncated for analysis.")
    # crude garbled-text detector: high share of replacement / control characters
    bad = len(re.findall(r"[\ufffd\x00-\x08\x0b\x0e-\x1f]", text))
    if bad / max(1, len(text)) > 0.02:
        warnings.append("PDF text extraction produced some unreadable characters; review the extracted content carefully.")
    return ParsedDocument(text=text, file_type="pdf", page_count=page_count, warnings=warnings, char_count=len(text))


def _parse_docx(data: bytes, max_chars: int) -> ParsedDocument:
    try:
        import docx
        from docx.table import Table
        from docx.text.paragraph import Paragraph
    except ImportError as exc:  # pragma: no cover
        raise DocumentParseError("DOCX support is not installed on the server.") from exc
    try:
        document = docx.Document(io.BytesIO(data))
    except Exception as exc:
        raise DocumentParseError("The DOCX file could not be read. It may be corrupted.") from exc

    lines: list[str] = []

    def paragraph_text(p: Paragraph) -> str | None:
        raw = p.text or ""
        if not raw.strip():
            return None
        style_name = (p.style.name if p.style is not None else "") or ""
        has_numbering = False
        try:
            pPr = p._p.pPr
            has_numbering = pPr is not None and pPr.numPr is not None
        except Exception:
            has_numbering = False
        stripped = raw.strip()
        already_bulleted = bool(re.match(r"^[•▪▸▹◦‣∙·\-–—*]\s+", stripped))
        if not already_bulleted and (has_numbering or style_name.lower().startswith("list")):
            return "• " + re.sub(r"\s+", " ", stripped)
        return re.sub(r"[ \t]+", " ", raw.rstrip())

    # Iterate body content in document order (paragraphs and tables).
    try:
        from docx.oxml.ns import qn

        body = document.element.body
        for child in body.iterchildren():
            if child.tag == qn("w:p"):
                line = paragraph_text(Paragraph(child, document))
                if line is not None:
                    lines.append(line)
            elif child.tag == qn("w:tbl"):
                table = Table(child, document)
                for row in table.rows:
                    cells: list[str] = []
                    for cell in row.cells:
                        cell_text = " ".join(
                            para_text for para_text in (c.text.strip() for c in cell.paragraphs) if para_text
                        )
                        if cell_text and (not cells or cells[-1] != cell_text):
                            cells.append(cell_text)
                    if cells:
                        lines.append(" | ".join(cells))
    except Exception:
        # Fallback: paragraphs then tables
        for p in document.paragraphs:
            line = paragraph_text(p)
            if line is not None:
                lines.append(line)
        for table in document.tables:
            for row in table.rows:
                seen: list[str] = []
                for cell in row.cells:
                    if cell.text.strip() and cell.text.strip() not in seen:
                        seen.append(cell.text.strip())
                if seen:
                    lines.append(" | ".join(seen))

    text = _clean_extracted_text("\n".join(lines))
    warnings: list[str] = []
    if len(text) < 20:
        raise DocumentParseError("This DOCX file appears to contain no readable text.")
    if len(text) > max_chars:
        text = text[:max_chars]
        warnings.append("The document was longer than expected and was truncated for analysis.")
    return ParsedDocument(text=text, file_type="docx", warnings=warnings, char_count=len(text))


def _parse_txt(data: bytes, max_chars: int) -> ParsedDocument:
    decoded, warning = _decode_text(data)
    text = _clean_extracted_text(decoded)
    warnings = [warning] if warning else []
    if len(text) < 20:
        raise DocumentParseError("This text file appears to be empty or too short to analyze.")
    if len(text) > max_chars:
        text = text[:max_chars]
        warnings.append("The document was longer than expected and was truncated for analysis.")
    return ParsedDocument(text=text, file_type="txt", warnings=warnings, char_count=len(text))


def parse_document(data: bytes, filename: str, max_bytes: int = 10 * 1024 * 1024, max_chars: int = 400_000) -> ParsedDocument:
    """Validate and extract text from an uploaded resume document."""
    if len(data) > max_bytes:
        raise DocumentParseError(
            f"The file is larger than the {max_bytes // (1024 * 1024)} MB upload limit."
        )
    file_type = detect_file_type(filename, data)
    if file_type == "pdf":
        return _parse_pdf(data, max_chars)
    if file_type == "docx":
        return _parse_docx(data, max_chars)
    return _parse_txt(data, max_chars)
