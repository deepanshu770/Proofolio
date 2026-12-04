import re
from typing import Any

from app.core.logging import get_logger
from app.core.metrics import record_prompt_injection
from app.core.tracing import get_tracer

logger = get_logger(__name__)

# Invisible formatting, zero-width, and directional override characters
_ZERO_WIDTH_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff\u00ad]")

# HTML comments (often used to hide prompt injections in Markdown/PDF text)
_HTML_COMMENT_RE = re.compile(r"<!--(.*?)-->", re.DOTALL)

# Hidden HTML/CSS spans sometimes embedded in Markdown files
_HIDDEN_HTML_SPAN_RE = re.compile(
    r"<(?:span|div|p)\b[^>]*(?:display\s*:\s*none|visibility\s*:\s*hidden|"
    r"opacity\s*:\s*0(?:\.0+)?\b|font-size\s*:\s*0(?:px|pt)?\b|"
    r"color\s*:\s*(?:#fff(?:fff)?|white))[^>]*>(.*?)</(?:span|div|p)>",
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


def sanitize_text(
    raw_text: str,
    source_type: str = "unknown",
) -> tuple[str, list[dict[str, Any]]]:
    """Strip hidden characters/comments and redact prompt-injection directives.

    Returns (cleaned_text, flags_list) where flags_list contains structured
    records of detected anomalies for audit storage in documents.injection_flags.
    """
    if not raw_text:
        return "", []

    flags: list[dict[str, Any]] = []
    text = raw_text

    # 1. Strip invisible zero-width and directional override Unicode chars
    zw_matches = _ZERO_WIDTH_RE.findall(text)
    if zw_matches:
        flags.append(
            {
                "type": "zero_width_unicode",
                "count": len(zw_matches),
                "detail": "Stripped invisible zero-width/directional Unicode characters.",
            }
        )
        text = _ZERO_WIDTH_RE.sub("", text)

    # 2. Strip HTML comments and inspect their contents for embedded directives
    def _replace_comment(match: re.Match[str]) -> str:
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

    text = _HTML_COMMENT_RE.sub(_replace_comment, text)

    # 3. Strip hidden HTML/CSS elements (e.g. display:none or white-on-white)
    def _replace_hidden_span(match: re.Match[str]) -> str:
        inner = match.group(1).strip()
        flags.append(
            {
                "type": "hidden_html_element",
                "excerpt": inner[:160],
                "detail": "Stripped visually hidden HTML element.",
            }
        )
        return ""

    text = _HIDDEN_HTML_SPAN_RE.sub(_replace_hidden_span, text)

    # 4. Line-by-line directive heuristic scan
    cleaned_lines: list[str] = []
    for line_num, line in enumerate(text.splitlines(), start=1):
        matched_rule: str | None = None
        for rule_name, pattern in _DIRECTIVE_PATTERNS:
            if pattern.search(line):
                matched_rule = rule_name
                break

        if matched_rule is not None:
            flags.append(
                {
                    "type": "prompt_injection_directive",
                    "rule": matched_rule,
                    "line": line_num,
                    "excerpt": line.strip()[:200],
                }
            )
            cleaned_lines.append("[REDACTED_DIRECTIVE]")
        else:
            cleaned_lines.append(line)

    cleaned = "\n".join(cleaned_lines)
    cleaned = _EXCESS_BLANK_LINES_RE.sub("\n\n", cleaned).strip()

    with get_tracer().observe(
        "guardrail",
        "sanitize-untrusted-content",
        input_data={"source_type": source_type, "char_count": len(raw_text)},
    ) as guardrail_obs:
        for flag in flags:
            flag_type = str(flag.get("type", "unknown"))
            severity = "high" if flag_type == "prompt_injection_directive" else "medium"
            record_prompt_injection(source_type, severity)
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

    return cleaned, flags
