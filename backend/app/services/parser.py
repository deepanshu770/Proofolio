from dataclasses import dataclass

import pymupdf
import pymupdf4llm

MAX_PDF_SIZE_BYTES = 15 * 1024 * 1024
ALLOWED_PDF_MIME_TYPES = frozenset({"application/pdf", "application/x-pdf"})


class PDFValidationError(ValueError):
    """Raised when an uploaded file fails PDF size, MIME, or parsing checks."""


@dataclass(frozen=True)
class ParsedPage:
    """Single parsed PDF page preserving 1-based page number, Markdown, and raw audit text."""

    page_number: int
    text: str
    raw_text: str = ""


def validate_pdf_bytes(
    data: bytes,
    content_type: str | None = None,
    filename: str | None = None,
) -> None:
    """Validate uploaded PDF bytes against size, MIME type, and magic header rules."""
    if not data:
        raise PDFValidationError("Uploaded PDF file is empty.")

    if len(data) > MAX_PDF_SIZE_BYTES:
        raise PDFValidationError("PDF exceeds maximum allowed size of 15 MB.")

    if content_type:
        normalized_mime = content_type.split(";")[0].strip().lower()
        if normalized_mime and normalized_mime not in ALLOWED_PDF_MIME_TYPES:
            raise PDFValidationError(
                f"Unsupported MIME type '{normalized_mime}'. Only PDF is allowed."
            )

    if filename and not filename.lower().endswith(".pdf"):
        raise PDFValidationError("Uploaded file must have a .pdf extension.")

    if not data.lstrip().startswith(b"%PDF-"):
        raise PDFValidationError("File content is not a valid PDF document.")


def parse_pdf_bytes(
    data: bytes,
    content_type: str | None = None,
    filename: str | None = None,
) -> list[ParsedPage]:
    """Parse PDF bytes in-memory using PyMuPDF4LLM preserving reading order & page numbers."""
    validate_pdf_bytes(data, content_type=content_type, filename=filename)

    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception as exc:
        raise PDFValidationError(f"Failed to open PDF stream: {exc}") from exc

    try:
        raw_pages = pymupdf4llm.to_markdown(doc, page_chunks=True)
        raw_text_by_page = {
            idx + 1: doc[idx].get_text("text").strip()
            for idx in range(len(doc))
        }
    finally:
        doc.close()

    pages: list[ParsedPage] = []
    for idx, page_item in enumerate(raw_pages, start=1):
        metadata = page_item.get("metadata") or {}
        page_num = int(metadata.get("page_number") or idx)
        text = (page_item.get("text") or "").strip()
        raw_text = raw_text_by_page.get(page_num, "")
        if text or raw_text:
            pages.append(
                ParsedPage(
                    page_number=page_num,
                    text=text or raw_text,
                    raw_text=raw_text,
                )
            )

    if not pages:
        raise PDFValidationError("PDF contains no extractable text.")

    return pages
