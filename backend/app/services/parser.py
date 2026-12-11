"""In-memory PDF validation, Markdown extraction, and PNG page rendering."""

from dataclasses import dataclass

import pymupdf
import pymupdf4llm

from app.core.exceptions import BadRequestError
from app.core.logging import get_logger

logger = get_logger(__name__)

MAX_PDF_SIZE_BYTES = 15 * 1024 * 1024
ALLOWED_PDF_MIME_TYPES = frozenset(
    {
        "application/pdf",
        "application/x-pdf",
        "application/octet-stream",
        "binary/octet-stream",
    }
)


class PDFValidationError(BadRequestError, ValueError):
    """Raised when an uploaded file fails PDF size, MIME, or parsing checks."""

    default_status_code = 400
    default_error_code = "pdf_validation_error"


@dataclass(frozen=True)
class ParsedPage:
    """Single parsed PDF page preserving 1-based page number, Markdown, and raw audit text."""

    page_number: int
    text: str
    raw_text: str = ""


def _clean_pdf_text(value: str) -> str:
    """Strip NUL bytes and invalid UTF-8 surrogates that PostgreSQL UTF-8 rejects."""
    if not value:
        return ""
    no_nul = value.replace("\x00", "")
    return no_nul.encode("utf-8", errors="ignore").decode("utf-8").strip()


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
        if normalized_mime in {"application/octet-stream", "binary/octet-stream"} and not (
            filename and filename.strip().lower().endswith(".pdf")
        ):
            raise PDFValidationError(
                "Generic binary MIME type requires a .pdf filename."
            )

    if filename and not filename.strip().lower().endswith(".pdf"):
        raise PDFValidationError("Uploaded file must have a .pdf extension.")

    if not data.lstrip().startswith(b"%PDF-"):
        raise PDFValidationError("File content is not a valid PDF document.")


def parse_pdf_bytes(
    data: bytes,
    content_type: str | None = None,
    filename: str | None = None,
) -> list[ParsedPage]:
    """Parse PDF bytes in-memory using PyMuPDF4LLM with plain-text fallback."""
    validate_pdf_bytes(data, content_type=content_type, filename=filename)

    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception as exc:
        raise PDFValidationError(f"Failed to open PDF stream: {exc}") from exc

    try:
        raw_text_by_page = {
            idx + 1: _clean_pdf_text(doc[idx].get_text("text"))
            for idx in range(len(doc))
        }
        try:
            raw_pages = pymupdf4llm.to_markdown(doc, page_chunks=True)
        except Exception as exc:  # noqa: BLE001
            logger.warning("pymupdf4llm_fallback_to_plain_text", error=str(exc))
            raw_pages = [
                {"metadata": {"page": page_num}, "text": text}
                for page_num, text in raw_text_by_page.items()
            ]
    finally:
        doc.close()

    pages: list[ParsedPage] = []
    for idx, page_item in enumerate(raw_pages, start=1):
        metadata = page_item.get("metadata") or {}
        page_num = int(metadata.get("page_number") or metadata.get("page") or idx)
        text = _clean_pdf_text(page_item.get("text") or "")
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


def render_pdf_pages_png(
    data: bytes,
    max_pages: int = 10,
    dpi: int = 144,
) -> list[tuple[int, bytes]]:
    """Render PDF pages to in-memory PNG bytes for scanned-PDF OCR fallback."""
    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception as exc:
        raise PDFValidationError(f"Failed to open PDF stream: {exc}") from exc
    rendered: list[tuple[int, bytes]] = []
    try:
        limit = min(len(doc), max(1, max_pages))
        for idx in range(limit):
            pix = doc[idx].get_pixmap(dpi=dpi, alpha=False)
            rendered.append((idx + 1, pix.tobytes("png")))
    finally:
        doc.close()
    return rendered
