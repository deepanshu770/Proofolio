"""PDF parsing with scanned-page OCR fallback and dual-layer injection sanitization."""

import asyncio
from typing import Any

from app.domain.models import ParsedPage
from app.domain.ports import ObjectStoragePort, PdfOcrPort
from app.services.parser import PDFValidationError, parse_pdf_bytes, render_pdf_pages_png
from app.services.sanitizer import sanitize_text

OCR_MAX_PAGES = 10


def _has_ocr_capability(gemini: Any) -> bool:
    """Determine whether an OCR provider has a configured API key or client double."""
    if hasattr(gemini, "is_configured"):
        return bool(gemini.is_configured)
    settings = getattr(gemini, "_settings", None)
    client = getattr(gemini, "_client", None)
    return bool((settings and getattr(settings, "GEMINI_API_KEY", "")) or client is not None)


async def parse_pdf_with_ocr_fallback(
    pdf_bytes: bytes,
    *,
    content_type: str | None,
    filename: str | None,
    gemini: PdfOcrPort,
) -> list[ParsedPage]:
    """Parse selectable PDF text first; fall back to Gemini vision OCR for scanned PDFs."""
    try:
        return await asyncio.to_thread(
            parse_pdf_bytes,
            pdf_bytes,
            content_type=content_type,
            filename=filename,
        )
    except PDFValidationError as exc:
        if "no extractable text" not in str(exc).lower():
            raise
        if not _has_ocr_capability(gemini):
            raise

        page_images = await asyncio.to_thread(render_pdf_pages_png, pdf_bytes, OCR_MAX_PAGES)
        ocr_pages = await gemini.ocr_pdf_page_images(page_images)
        parsed_pages = [
            ParsedPage(page_number=page_number, text=page_text, raw_text=page_text)
            for page_number, page_text in ocr_pages
            if page_text.strip()
        ]
        if not parsed_pages:
            raise
        return parsed_pages


def sanitize_pages(
    pages: list[ParsedPage],
    source_type: str = "resume",
) -> tuple[list[ParsedPage], list[dict[str, Any]]]:
    """Run prompt-injection sanitization on both Markdown and raw PDF text layers."""
    sanitized_pages: list[ParsedPage] = []
    collected_flags: list[dict[str, Any]] = []

    for page in pages:
        cleaned_markdown, page_flags = sanitize_text(page.text, source_type=source_type)
        seen_flag_keys = {(flag.get("type"), flag.get("excerpt")) for flag in page_flags}
        for flag in page_flags:
            collected_flags.append({**flag, "page_number": page.page_number})

        # Audit the raw PDF text stream separately because layout parsers can drop hidden
        # white-on-white or tiny-font prompt injections from the rendered Markdown text.
        if page.raw_text:
            _, raw_layer_flags = sanitize_text(page.raw_text, source_type=source_type)
            for raw_flag in raw_layer_flags:
                flag_key = (raw_flag.get("type"), raw_flag.get("excerpt"))
                if flag_key not in seen_flag_keys:
                    seen_flag_keys.add(flag_key)
                    collected_flags.append(
                        {**raw_flag, "page_number": page.page_number, "hidden_layer": True}
                    )

        if cleaned_markdown:
            sanitized_pages.append(ParsedPage(page_number=page.page_number, text=cleaned_markdown))

    return sanitized_pages, collected_flags


async def download_parse_and_sanitize_pdf(
    *,
    s3_service: ObjectStoragePort,
    s3_key: str,
    source_type: str,
    content_type: str | None,
    filename: str | None,
    gemini: PdfOcrPort,
) -> tuple[list[ParsedPage], list[dict[str, Any]]]:
    """Download a PDF from S3, extract text (with OCR fallback), and sanitize every page."""
    pdf_bytes = await s3_service.download_bytes(s3_key)
    raw_pages = await parse_pdf_with_ocr_fallback(
        pdf_bytes,
        content_type=content_type,
        filename=filename,
        gemini=gemini,
    )
    return sanitize_pages(raw_pages, source_type=source_type)
