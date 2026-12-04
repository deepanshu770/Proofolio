import math
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from app.schemas.portfolio import CandidatePortfolioSchema, ExperienceItem
from app.services.parser import ParsedPage

_HEADING_RE = re.compile(r"^(#{1,3})\s+(.+?)\s*$")
_FENCE_RE = re.compile(r"^\s*(```|~~~)")
_WORD_RE = re.compile(r"\w+")


@dataclass(frozen=True)
class ChunkPayload:
    """Normalized chunk ready for embedding and insertion into PostgreSQL."""

    source_type: str
    section_label: str
    page_number: int | None
    content: str
    token_count: int
    metadata_json: dict[str, Any] = field(default_factory=dict)


def estimate_tokens(text: str) -> int:
    """Estimate token count deterministically without external tokenizer downloads."""
    words = text.split()
    if not words:
        return 0
    return max(1, math.ceil(len(words) * 1.3))


def _truncate_label(label: str, limit: int = 255) -> str:
    return label.strip()[:limit]


def _split_atomic_blocks(text: str) -> list[str]:
    """Split Markdown text into paragraphs/blocks while keeping fenced code blocks intact."""
    lines = text.splitlines()
    blocks: list[str] = []
    current: list[str] = []
    in_fence = False
    fence_marker = ""

    for line in lines:
        fence_match = _FENCE_RE.match(line)
        if fence_match:
            marker = fence_match.group(1)
            if not in_fence:
                if current:
                    block_str = "\n".join(current).strip()
                    if block_str:
                        blocks.append(block_str)
                    current = []
                in_fence = True
                fence_marker = marker
                current.append(line)
                continue
            if line.strip().startswith(fence_marker):
                current.append(line)
                block_str = "\n".join(current).strip()
                if block_str:
                    blocks.append(block_str)
                current = []
                in_fence = False
                fence_marker = ""
                continue

        if not in_fence and not line.strip():
            if current:
                block_str = "\n".join(current).strip()
                if block_str:
                    blocks.append(block_str)
                current = []
        else:
            current.append(line)

    if current:
        block_str = "\n".join(current).strip()
        if block_str:
            blocks.append(block_str)

    return blocks


def _split_long_plain_block(block: str, max_tokens: int, overlap_tokens: int) -> list[str]:
    """Sub-split a single non-code text block by words if it exceeds max_tokens."""
    if estimate_tokens(block) <= max_tokens or _FENCE_RE.match(block.lstrip()):
        return [block]

    words = block.split()
    max_words = max(20, int(max_tokens / 1.3))
    overlap_words = min(max_words // 2, max(0, int(overlap_tokens / 1.3)))
    step = max(1, max_words - overlap_words)

    parts: list[str] = []
    for start in range(0, len(words), step):
        slice_words = words[start : start + max_words]
        if not slice_words:
            break
        parts.append(" ".join(slice_words))
        if start + max_words >= len(words):
            break
    return parts


def _window_blocks(text: str, max_tokens: int, overlap_tokens: int) -> list[str]:
    """Split text into chunks up to max_tokens with overlap, preserving code fences."""
    raw_blocks = _split_atomic_blocks(text)
    atomic_blocks: list[str] = []
    for block in raw_blocks:
        atomic_blocks.extend(_split_long_plain_block(block, max_tokens, overlap_tokens))

    if not atomic_blocks:
        return []

    chunks: list[str] = []
    current_blocks: list[str] = []
    current_tokens = 0

    for block in atomic_blocks:
        block_tokens = estimate_tokens(block)
        if current_blocks and current_tokens + block_tokens > max_tokens:
            chunks.append("\n\n".join(current_blocks))

            # Build overlap tail from trailing blocks up to overlap_tokens
            overlap_blocks: list[str] = []
            overlap_sum = 0
            for prev in reversed(current_blocks):
                prev_tok = estimate_tokens(prev)
                if overlap_blocks and overlap_sum + prev_tok > overlap_tokens:
                    break
                if prev_tok <= overlap_tokens or not overlap_blocks:
                    overlap_blocks.insert(0, prev)
                    overlap_sum += prev_tok
                if overlap_sum >= overlap_tokens:
                    break

            # Only keep overlap if adding the new block stays clean or starts fresh
            if overlap_sum + block_tokens <= max_tokens:
                current_blocks = overlap_blocks
                current_tokens = overlap_sum
            else:
                current_blocks = []
                current_tokens = 0

        current_blocks.append(block)
        current_tokens += block_tokens

    if current_blocks:
        chunks.append("\n\n".join(current_blocks))

    return chunks


_MONTH_MAP = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}
_DATE_TOKEN_RE = re.compile(
    r"\b(?:(jan|january|feb|february|mar|march|apr|april|may|jun|june|"
    r"jul|july|aug|august|sep|sept|september|oct|october|nov|november|dec|december)\s+)?(19\d{2}|20\d{2})\b",
    re.IGNORECASE,
)
_PRESENT_RE = re.compile(r"\b(?:present|current|now|till\s+date|ongoing)\b", re.IGNORECASE)


def _parse_period_months(period: str) -> int | None:
    """Compute inclusive month duration for an experience Period string when unambiguous."""
    if not period:
        return None
    matches = list(_DATE_TOKEN_RE.finditer(period))
    if not matches:
        return None

    start_m = _MONTH_MAP.get((matches[0].group(1) or "").lower(), 1)
    start_y = int(matches[0].group(2))
    start_idx = start_y * 12 + (start_m - 1)

    if len(matches) >= 2:
        end_m = _MONTH_MAP.get((matches[1].group(1) or "").lower(), 12)
        end_y = int(matches[1].group(2))
        end_idx = end_y * 12 + (end_m - 1)
    elif _PRESENT_RE.search(period):
        now = datetime.now(UTC)
        end_idx = now.year * 12 + (now.month - 1)
    else:
        return None

    if end_idx < start_idx:
        return None
    return (end_idx - start_idx) + 1


def _summarize_experience_timeline(experience: list[ExperienceItem]) -> str:
    """Render a deterministic work-experience timeline & duration summary for RAG."""
    if not experience:
        return ""
    lines = ["Work Experience Timeline:"]
    total_months = 0
    parsed_all = True
    for exp in experience:
        months = _parse_period_months(exp.period)
        if months is not None:
            total_months += months
            lines.append(f"- {exp.role} at {exp.company} ({exp.period}, ~{months} months)")
        else:
            parsed_all = False
            lines.append(f"- {exp.role} at {exp.company} ({exp.period})")

    if parsed_all and total_months > 0:
        years = total_months / 12.0
        lines.append(
            f"Total Listed Work Experience Duration ({len(experience)} "
            f"{'role' if len(experience) == 1 else 'roles'}): "
            f"~{total_months} months (~{years:.1f} years)"
        )
    return "\n".join(lines)


def chunk_resume(
    profile: CandidatePortfolioSchema,
    sanitized_pages: list[ParsedPage] | None = None,
) -> list[ChunkPayload]:
    """Strategy 1: Entity-level resume chunks + fallback raw page chunks."""
    chunks: list[ChunkPayload] = []

    # 1. Summary + Skills chunk
    summary_parts: list[str] = [
        f"Name: {profile.full_name}",
        f"Headline: {profile.headline}",
    ]
    if profile.location:
        summary_parts.append(f"Location: {profile.location}")
    if profile.summary:
        summary_parts.append(f"Summary: {profile.summary}")

    timeline_text = _summarize_experience_timeline(profile.experience)
    if timeline_text:
        summary_parts.append(timeline_text)

    link_items = [
        f"{k}: {v}"
        for k, v in profile.links.model_dump(exclude_none=True).items()
        if v
    ]
    if link_items:
        summary_parts.append("Links: " + ", ".join(link_items))

    if profile.skill_groups:
        skill_lines = [
            f"- {grp.domain}: {', '.join(grp.skills)}"
            for grp in profile.skill_groups
            if grp.skills
        ]
        if skill_lines:
            summary_parts.append("Skills:\n" + "\n".join(skill_lines))

    summary_text = "\n".join(summary_parts).strip()
    if summary_text:
        chunks.append(
            ChunkPayload(
                source_type="resume",
                section_label="Resume: Summary & Skills",
                page_number=1 if sanitized_pages else None,
                content=summary_text,
                token_count=estimate_tokens(summary_text),
                metadata_json={"entity_type": "summary_skills"},
            )
        )

    # 2. One chunk per Experience item
    for exp in profile.experience:
        lines = [
            f"Company: {exp.company}",
            f"Role: {exp.role}",
            f"Period: {exp.period}",
        ]
        if exp.location:
            lines.append(f"Location: {exp.location}")
        if exp.highlights:
            lines.append("Highlights:\n" + "\n".join(f"- {h}" for h in exp.highlights))
        if exp.technologies:
            lines.append("Technologies: " + ", ".join(exp.technologies))
        content = "\n".join(lines)
        chunks.append(
            ChunkPayload(
                source_type="resume",
                section_label=_truncate_label(f"Resume: Experience - {exp.company} ({exp.role})"),
                page_number=None,
                content=content,
                token_count=estimate_tokens(content),
                metadata_json={"entity_type": "experience", "company": exp.company, "role": exp.role},
            )
        )

    # 3. One chunk per Project item
    for proj in profile.projects:
        lines = [
            f"Project: {proj.name}",
            f"Tagline: {proj.tagline}",
        ]
        if proj.period:
            lines.append(f"Period: {proj.period}")
        if proj.repo_url:
            lines.append(f"Repository: {proj.repo_url}")
        if proj.live_url:
            lines.append(f"Live URL: {proj.live_url}")
        if proj.highlights:
            lines.append("Highlights:\n" + "\n".join(f"- {h}" for h in proj.highlights))
        if proj.technologies:
            lines.append("Technologies: " + ", ".join(proj.technologies))
        content = "\n".join(lines)
        chunks.append(
            ChunkPayload(
                source_type="resume",
                section_label=_truncate_label(f"Resume: Project - {proj.name}"),
                page_number=None,
                content=content,
                token_count=estimate_tokens(content),
                metadata_json={"entity_type": "project", "project_name": proj.name},
            )
        )

    # 4. Education + Publications/Achievements chunk
    edu_lines: list[str] = []
    for edu in profile.education:
        edu_lines.append(f"{edu.degree} — {edu.institution} ({edu.period})")
        for detail in edu.details:
            edu_lines.append(f"- {detail}")
    if profile.publications_or_achievements:
        edu_lines.append("Publications & Achievements:")
        for pub in profile.publications_or_achievements:
            edu_lines.append(f"- {pub}")

    if edu_lines:
        edu_text = "\n".join(edu_lines)
        chunks.append(
            ChunkPayload(
                source_type="resume",
                section_label="Resume: Education",
                page_number=None,
                content=edu_text,
                token_count=estimate_tokens(edu_text),
                metadata_json={"entity_type": "education"},
            )
        )

    # 5. Fallback raw page chunks for lines/tokens not represented in entity chunks
    if sanitized_pages:
        covered_tokens = {w.lower() for c in chunks for w in _WORD_RE.findall(c.content)}
        for page in sanitized_pages:
            uncovered_lines: list[str] = []
            for line in page.text.splitlines():
                stripped = line.strip()
                if not stripped or stripped == "[REDACTED_DIRECTIVE]":
                    continue
                line_words = [w.lower() for w in _WORD_RE.findall(stripped) if len(w) > 2]
                if not line_words:
                    continue
                unseen = [w for w in line_words if w not in covered_tokens]
                if len(unseen) / len(line_words) >= 0.45:
                    uncovered_lines.append(stripped)

            if uncovered_lines:
                fallback_text = "\n".join(uncovered_lines)
                for part in _window_blocks(fallback_text, max_tokens=450, overlap_tokens=80):
                    chunks.append(
                        ChunkPayload(
                            source_type="resume",
                            section_label=_truncate_label(f"Resume: Page {page.page_number} (Additional)"),
                            page_number=page.page_number,
                            content=part,
                            token_count=estimate_tokens(part),
                            metadata_json={"entity_type": "fallback_page"},
                        )
                    )

    return chunks


def chunk_career_insight(
    category: str,
    question_prompt: str,
    answer_text: str,
) -> list[ChunkPayload]:
    """Strategy 2: 1 chunk per Career Insight."""
    content = f"Category: {category}\nQuestion: {question_prompt}\nAnswer: {answer_text}".strip()
    return [
        ChunkPayload(
            source_type="career_insight",
            section_label=_truncate_label(f"Career Insight: {question_prompt}"),
            page_number=None,
            content=content,
            token_count=estimate_tokens(content),
            metadata_json={"category": category},
        )
    ]


def chunk_github_markdown(
    repo: str,
    file_path: str,
    markdown_text: str,
    source_url: str | None = None,
) -> list[ChunkPayload]:
    """Strategy 3: Split Markdown by headings (#, ##, ###) keeping code fences intact."""
    if not markdown_text.strip():
        return []

    sections: list[tuple[str, list[str]]] = []
    current_heading = "Overview"
    current_lines: list[str] = []
    in_fence = False
    fence_marker = ""

    for line in markdown_text.splitlines():
        fence_match = _FENCE_RE.match(line)
        if fence_match:
            marker = fence_match.group(1)
            if not in_fence:
                in_fence = True
                fence_marker = marker
            elif line.strip().startswith(fence_marker):
                in_fence = False
                fence_marker = ""
            current_lines.append(line)
            continue

        if not in_fence:
            heading_match = _HEADING_RE.match(line)
            if heading_match:
                if any(item.strip() for item in current_lines):
                    sections.append((current_heading, current_lines))
                current_heading = heading_match.group(2).strip()
                current_lines = [line]
                continue

        current_lines.append(line)

    if any(item.strip() for item in current_lines):
        sections.append((current_heading, current_lines))

    chunks: list[ChunkPayload] = []
    for heading, lines in sections:
        section_body = "\n".join(lines).strip()
        if not section_body:
            continue

        section_label = _truncate_label(f"GitHub: {repo}/{file_path} > {heading}")
        sub_chunks = (
            [section_body]
            if estimate_tokens(section_body) <= 600
            else _window_blocks(section_body, max_tokens=600, overlap_tokens=100)
        )

        for idx, part in enumerate(sub_chunks):
            chunks.append(
                ChunkPayload(
                    source_type="github_markdown",
                    section_label=section_label,
                    page_number=None,
                    content=part,
                    token_count=estimate_tokens(part),
                    metadata_json={
                        "repo": repo,
                        "file_path": file_path,
                        "heading": heading,
                        "part_index": idx,
                        **({"source_url": source_url} if source_url else {}),
                    },
                )
            )

    return chunks


def chunk_pdf_pages(
    source_type: str,
    doc_title: str,
    pages: list[ParsedPage],
) -> list[ChunkPayload]:
    """Strategy 4: Page-preserving chunks (~450 tokens max, 80-token overlap)."""
    chunks: list[ChunkPayload] = []

    for page in pages:
        if not page.text.strip():
            continue

        # Split page along Markdown headings first, then window blocks to <= 450 tokens
        heading_blocks: list[str] = []
        buf: list[str] = []
        for line in page.text.splitlines():
            if _HEADING_RE.match(line) and buf:
                heading_blocks.append("\n".join(buf).strip())
                buf = [line]
            else:
                buf.append(line)
        if buf:
            heading_blocks.append("\n".join(buf).strip())

        section_label = _truncate_label(f"{doc_title}, p.{page.page_number}")
        for block in heading_blocks:
            if not block:
                continue
            for part in _window_blocks(block, max_tokens=450, overlap_tokens=80):
                chunks.append(
                    ChunkPayload(
                        source_type=source_type,
                        section_label=section_label,
                        page_number=page.page_number,
                        content=part,
                        token_count=estimate_tokens(part),
                        metadata_json={"doc_title": doc_title},
                    )
                )

    return chunks
