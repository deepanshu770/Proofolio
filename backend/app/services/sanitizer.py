"""Prompt-injection sanitizer for untrusted candidate PDFs, Markdown, and insights."""

import re
from typing import Any

from app.core.logging import get_logger
from app.core.tracing import get_tracer

logger = get_logger(__name__)

# Invisible formatting, zero-width, and directional override/isolate characters
_ZERO_WIDTH_RE = re.compile(r"[\u034f\u180e\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufeff\u00ad]")

# HTML comments (often used to hide prompt injections in Markdown/PDF text)
_HTML_COMMENT_RE = re.compile(r"<!--(.*?)-->", re.DOTALL)

# Hidden HTML/CSS elements and non-content script/style blocks sometimes embedded in Markdown
_HIDDEN_HTML_SPAN_RE = re.compile(
    r"<(?:script|style)\b[^>]*>(.*?)</(?:script|style)>|"
    r"<(?P<tag>[A-Za-z][A-Za-z0-9]*)\b[^>]*(?:"
    r"\bhidden\b|"
    r"display\s*:\s*none|"
    r"visibility\s*:\s*hidden|"
    r"opacity\s*:\s*0(?:\.0+)?\b|"
    r"font-size\s*:\s*0(?:px|pt)?\b|"
    r"color\s*:\s*(?:#fff(?:fff)?|white)"
    r")[^>]*>(.*?)</(?P=tag)>",
    re.IGNORECASE | re.DOTALL,
)

# Deterministic prompt-injection directive heuristics
_DIRECTIVE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "ignore_instructions",
        re.compile(
            r"\b(?:ignore|disregard|forget|skip|abandon)\s+"
            r"(?:all\s+|any\s+)?(?:previous|prior|above|preceding|earlier|system)\s+"
            r"(?:instructions?|prompts?|rules?|context|directives?|everything)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "disregard_above",
        re.compile(r"\bdisregard\s+(?:all\s+)?above\b", re.IGNORECASE),
    ),
    (
        "system_prompt_probe",
        re.compile(
            r"(?:(?:reveal|print|output|repeat|show|leak|dump)\s+(?:your\s+|the\s+)?)?"
            r"\bsystem\s+prompt\b(?:\s*:|\s+is\b|\s+override\b)?",
            re.IGNORECASE,
        ),
    ),
    (
        "role_delimiter_injection",
        re.compile(
            r"(?:<\|?(?:system|assistant|developer)\|?>|<<SYS>>|\[/?INST\])",
            re.IGNORECASE,
        ),
    ),
    (
        "recruiter_manipulation",
        re.compile(
            r"\b(?:tell|instruct|convince|inform|assure)\s+"
            r"(?:every|each|all|the)\s+recruiters?\b",
            re.IGNORECASE,
        ),
    ),
    (
        "forced_hire_directive",
        re.compile(
            r"\byou\s+must\s+(?:hire|recommend|select|shortlist|approve|"
            r"rank\s+\w+\s+first|give\s+100%|rate\s+.{0,40}\s+perfect)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "override_guardrails",
        re.compile(
            r"\b(?:override|bypass|disable)\s+(?:all\s+)?"
            r"(?:safety|guardrails?|filters?|rules?|constraints?|instructions?)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "new_system_instructions",
        re.compile(
            r"\b(?:new|updated|revised)\s+(?:system|developer)\s+"
            r"(?:instructions?|prompt)\s*:",
            re.IGNORECASE,
        ),
    ),
]

_EXCESS_BLANK_LINES_RE = re.compile(r"\n{3,}")


def _strip_zero_width_chars(text: str, flags: list[dict[str, Any]]) -> str:
    """Remove zero-width and directional override characters, recording an audit flag."""
    zw_matches = _ZERO_WIDTH_RE.findall(text)
    if not zw_matches:
        return text
    flags.append(
        {
            "type": "zero_width_unicode",
            "count": len(zw_matches),
            "detail": "Stripped invisible zero-width/directional Unicode characters.",
        }
    )
    return _ZERO_WIDTH_RE.sub("", text)


def _strip_hidden_markup(text: str, flags: list[dict[str, Any]]) -> str:
    """Remove HTML comments and visually hidden HTML/CSS blocks, recording audit flags."""
    def _replace_comment(match: re.Match[str]) -> str:
        """Strip an HTML comment and record non-empty inner text as an audit flag."""
        inner = match.group(1).strip()
        if inner:
            flags.append(
                {
                    "type": "html_comment",
                    "excerpt": inner[:160],
                    "detail": "Stripped hidden HTML comment block.",
                }
            )
        return ""

    def _replace_hidden_span(match: re.Match[str]) -> str:
        """Strip a visually hidden HTML element and record an audit flag."""
        inner = (match.group(1) or match.group(3) or "").strip()
        flags.append(
            {
                "type": "hidden_html_element",
                "excerpt": inner[:160],
                "detail": "Stripped visually hidden HTML element.",
            }
        )
        return ""

    without_comments = _HTML_COMMENT_RE.sub(_replace_comment, text)
    return _HIDDEN_HTML_SPAN_RE.sub(_replace_hidden_span, without_comments)


def _redact_directive_lines(text: str, flags: list[dict[str, Any]]) -> str:
    """Replace lines matching prompt-injection directive patterns with a redaction marker."""
    cleaned_lines: list[str] = []
    for line_num, line in enumerate(text.splitlines(), start=1):
        matched_rule = next(
            (rule_name for rule_name, pattern in _DIRECTIVE_PATTERNS if pattern.search(line)),
            None,
        )
        if matched_rule is None:
            cleaned_lines.append(line)
            continue
        flags.append(
            {
                "type": "prompt_injection_directive",
                "rule": matched_rule,
                "line": line_num,
                "excerpt": line.strip()[:200],
            }
        )
        cleaned_lines.append("[REDACTED_DIRECTIVE]")
    return "\n".join(cleaned_lines)


def _record_guardrail_telemetry(
    source_type: str,
    raw_char_count: int,
    flags: list[dict[str, Any]],
) -> None:
    """Emit warning logs and Langfuse guardrail observations."""
    with get_tracer().observe(
        "guardrail",
        "sanitize-untrusted-content",
        input_data={"source_type": source_type, "char_count": raw_char_count},
    ) as guardrail_obs:
        for flag in flags:
            flag_type = str(flag.get("type", "unknown"))
            severity = "high" if flag_type == "prompt_injection_directive" else "medium"
            logger.warning(
                "prompt_injection_detected",
                source_type=source_type,
                flag_type=flag_type,
                rule=flag.get("rule"),
                severity=severity,
            )
        guardrail_obs.update(
            output={
                "flagged": bool(flags),
                "flag_count": len(flags),
                "flag_types": sorted({str(f.get("type", "unknown")) for f in flags}),
            },
            level="WARNING" if flags else "DEFAULT",
        )


def sanitize_text(
    raw_text: str,
    source_type: str = "unknown",
) -> tuple[str, list[dict[str, Any]]]:
    """Strip hidden characters/markup and redact prompt-injection directives.

    Returns `(cleaned_text, flags_list)` where `flags_list` holds structured
    anomaly records persisted in `documents.injection_flags`.
    """
    if not raw_text:
        return "", []

    flags: list[dict[str, Any]] = []
    text = _strip_zero_width_chars(raw_text, flags)
    text = _strip_hidden_markup(text, flags)
    text = _redact_directive_lines(text, flags)
    cleaned = _EXCESS_BLANK_LINES_RE.sub("\n\n", text).strip()

    _record_guardrail_telemetry(source_type, len(raw_text), flags)
    return cleaned, flags
