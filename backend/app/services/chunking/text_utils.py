"""Code-fence-safe Markdown section splitting and token-bounded block windowing."""

import re

from app.services.chunking.base import TOKENS_PER_WORD, estimate_tokens

_MIN_SPLIT_WORDS = 20
_HEADING_PATTERN = re.compile(r"^(#{1,3})\s+(.+?)\s*$")
_FENCE_MARKER_PATTERN = re.compile(r"^\s*(?P<fence>`{3,}|~{3,})(?P<rest>.*)$")
_CODE_FENCE_PATTERN = re.compile(r"^\s*(?:`{3,}|~{3,})")
_SENTENCE_BOUNDARY_PATTERN = re.compile(r"(?<=[.!?])(?:[ \t]+|\n+)|\n+")


def _flush_lines(pending_lines: list[str], blocks: list[str]) -> None:
    """Join accumulated lines into a stripped block, append if non-empty, and clear buffer."""
    if not pending_lines:
        return
    joined_block = "\n".join(pending_lines).strip()
    if joined_block:
        blocks.append(joined_block)
    pending_lines.clear()


def _next_fence_marker(line: str, active_fence: str) -> str:
    """Track the exact opening fence and only close it with a compatible bare marker."""
    fence_match = _FENCE_MARKER_PATTERN.match(line)
    if not fence_match:
        return active_fence

    marker = fence_match.group("fence")
    rest = fence_match.group("rest")
    if not active_fence:
        # Any 3+ backtick or tilde run opens a fence; the rest may contain its language.
        return marker

    # Closing markers must use the opener's character and be at least as long;
    # trailing whitespace is allowed, but language text is not.
    if marker[0] == active_fence[0] and len(marker) >= len(active_fence) and not rest.strip():
        return ""
    return active_fence


def split_atomic_blocks(text: str) -> list[str]:
    """Split text into blank-line paragraphs while keeping fenced code blocks intact."""
    blocks: list[str] = []
    current_lines: list[str] = []
    active_fence = ""

    for line in text.splitlines():
        next_fence = _next_fence_marker(line, active_fence)

        # Entering a code fence flushes prose and starts an atomic code block.
        if not active_fence and next_fence:
            _flush_lines(current_lines, blocks)
            current_lines.append(line)
            active_fence = next_fence
            continue

        # Leaving a fence appends the closing marker, then flushes the complete block.
        if active_fence and not next_fence:
            current_lines.append(line)
            _flush_lines(current_lines, blocks)
            active_fence = ""
            continue

        if active_fence:
            current_lines.append(line)
        elif not line.strip():
            _flush_lines(current_lines, blocks)
        else:
            current_lines.append(line)

    _flush_lines(current_lines, blocks)
    return blocks


def _split_code_fence(block: str, max_tokens: int, overlap_tokens: int) -> list[str]:
    """Split fenced code by lines and reapply the original opening/closing fence."""
    lines = block.strip().splitlines()
    if len(lines) < 2:
        return [block]

    opening_match = re.match(r"^(\s*)(`{3,}|~{3,})(.*)$", lines[0])
    if not opening_match:
        return [block]

    opening_fence = opening_match.group(2)
    fence_language = opening_match.group(3)
    opening_line = lines[0].strip()
    code_lines = lines[1:-1] if lines[-1].strip() else lines[1:] 

    pieces: list[str] = []
    current: list[str] = []
    current_tokens = 0

    for line in code_lines:
        line_tokens = estimate_tokens(line)
        if current and current_tokens + line_tokens > max_tokens:
            pieces.append(opening_line + "\n" + "\n".join(current) + "\n" + opening_fence)

            # Carry a few trailing lines of overlap, bounded by the requested token budget.
            overlap: list[str] = []
            overlap_total = 0
            for previous_line in reversed(current):
                previous_tokens = estimate_tokens(previous_line)
                if overlap and overlap_total + previous_tokens > overlap_tokens:
                    break
                overlap.insert(0, previous_line)
                overlap_total += previous_tokens
                if overlap_total >= overlap_tokens:
                    break
            current = overlap
            current_tokens = overlap_total

        current.append(line)
        current_tokens += line_tokens

    if current:
        pieces.append(opening_line + "\n" + "\n".join(current) + "\n" + opening_fence)

    return pieces or [block]


def _split_sentences_and_words(text: str, max_tokens: int) -> list[str]:
    """Pack sentence-sized units; only slice a unit to words when it is one oversized sentence."""
    paragraphs = [part.strip() for part in re.split(r"\n\s*\n", text) if part.strip()]
    pieces: list[str] = []

    for paragraph in paragraphs:
        sentence_parts = [part.strip() for part in _SENTENCE_BOUNDARY_PATTERN.split(paragraph) if part.strip()]
        sentence_parts = sentence_parts or [paragraph]
        current: list[str] = []
        current_tokens = 0

        for sentence in sentence_parts:
            sentence_tokens = estimate_tokens(sentence)
            if sentence_tokens > max_tokens:
                if current:
                    pieces.append(" ".join(current))
                    current = []
                    current_tokens = 0

                words = sentence.split()
                max_words = max(_MIN_SPLIT_WORDS, int(max_tokens / TOKENS_PER_WORD))
                for start in range(0, len(words), max_words):
                    pieces.append(" ".join(words[start:start + max_words]))
                continue

            if current and current_tokens + sentence_tokens > max_tokens:
                pieces.append(" ".join(current))
                current = []
                current_tokens = 0
            current.append(sentence)
            current_tokens += sentence_tokens

        if current:
            pieces.append(" ".join(current))

    return pieces or [text]


def split_long_plain_block(
    block: str,
    max_tokens: int,
    overlap_tokens: int,
) -> list[str]:
    """Sub-split oversized prose by sentences, or fenced code by code lines."""
    if estimate_tokens(block) <= max_tokens:
        return [block]

    if _CODE_FENCE_PATTERN.match(block.lstrip()):
        return _split_code_fence(block, max_tokens, overlap_tokens)

    pieces = _split_sentences_and_words(block, max_tokens)

    # Add bounded sentence/word overlap between pieces to preserve retrieval continuity.
    if overlap_tokens <= 0 or len(pieces) <= 1:
        return pieces

    overlapped: list[str] = []
    previous_tail = ""
    for index, piece in enumerate(pieces):
        if index and previous_tail:
            # The overlap is prepended only when it leaves room for the new piece.
            candidate = previous_tail + "\n\n" + piece
            if estimate_tokens(candidate) <= max_tokens:
                piece = candidate
        overlapped.append(piece)

        if estimate_tokens(piece) > overlap_tokens:
            tail_units = [unit.strip() for unit in _SENTENCE_BOUNDARY_PATTERN.split(piece) if unit.strip()]
        else:
            tail_units = [piece]

        tail = ""
        tail_tokens = 0
        for unit in reversed(tail_units):
            unit_tokens = estimate_tokens(unit)
            if tail and tail_tokens + unit_tokens > overlap_tokens:
                break
            tail = (unit + (" " if tail else "") + tail)
            tail_tokens += unit_tokens
            if tail_tokens >= overlap_tokens:
                break
        previous_tail = tail

    return overlapped


def _truncate_overlap_tail(block: str, target_tokens: int) -> str:
    """Take only the tail of a block that fits the remaining overlap budget."""
    units = [unit.strip() for unit in _SENTENCE_BOUNDARY_PATTERN.split(block) if unit.strip()] or [block]
    if len(units) == 1:
        words = units[0].split()
        kept: list[str] = []
        kept_tokens = 0
        for word in reversed(words):
            unit = word
            unit_tokens = estimate_tokens(unit)
            if kept and kept_tokens + unit_tokens > target_tokens:
                break
            kept.insert(0, unit)
            kept_tokens += unit_tokens
            if kept_tokens >= target_tokens:
                break
        return " ".join(kept)

    kept_units: list[str] = []
    kept_tokens = 0
    for unit in reversed(units):
        unit_tokens = estimate_tokens(unit)
        if kept_units and kept_tokens + unit_tokens > target_tokens:
            break
        kept_units.insert(0, unit)
        kept_tokens += unit_tokens
        if kept_tokens >= target_tokens:
            break
    return " ".join(kept_units)


def collect_overlap_blocks(
    chunk_blocks: list[str],
    overlap_tokens: int,
) -> tuple[list[str], int]:
    """Select trailing blocks and trim an oversized final block to the overlap budget."""
    if overlap_tokens <= 0:
        return [], 0

    selected_blocks: list[str] = []
    selected_tokens = 0
    for previous_block in reversed(chunk_blocks):
        previous_tokens = estimate_tokens(previous_block)
        remaining = overlap_tokens - selected_tokens

        if previous_tokens <= remaining:
            selected_blocks.append(previous_block)
            selected_tokens += previous_tokens
        else:
            tail = _truncate_overlap_tail(previous_block, remaining)
            tail_tokens = estimate_tokens(tail)
            if tail:
                selected_blocks.append(tail)
                selected_tokens += tail_tokens
        if selected_tokens >= overlap_tokens:
            break

    selected_blocks.reverse()
    return selected_blocks, selected_tokens


def window_blocks(text: str, max_tokens: int, overlap_tokens: int) -> list[str]:
    """Pack atomic blocks into chunks of at most `max_tokens` with bounded trailing overlap."""
    effective_overlap = max(0, min(overlap_tokens, max(0, max_tokens // 3)))
    prose_split_budget = (
        max(20, max_tokens - effective_overlap)
        if 0 < effective_overlap < max_tokens
        else max_tokens
    )

    atomic_blocks: list[tuple[str, bool]] = []
    for block in split_atomic_blocks(text):
        is_fence = bool(_CODE_FENCE_PATTERN.match(block.lstrip()))
        if estimate_tokens(block) <= max_tokens:
            atomic_blocks.append((block, is_fence))
        elif is_fence:
            for part in _split_code_fence(block, max_tokens, effective_overlap):
                atomic_blocks.append((part, True))
        else:
            for part in split_long_plain_block(block, prose_split_budget, 0):
                atomic_blocks.append((part, False))

    if not atomic_blocks:
        return []

    chunks: list[str] = []
    current_blocks: list[str] = []
    current_tokens = 0

    for block, is_fence in atomic_blocks:
        block_tokens = estimate_tokens(block)
        if current_blocks and current_tokens + block_tokens > max_tokens:
            chunks.append("\n\n".join(current_blocks))
            if is_fence:
                # Code fence splits already carry internal line overlap; avoid repeating prose/code outside.
                current_blocks, current_tokens = [], 0
            else:
                overlap_blocks, overlap_token_total = collect_overlap_blocks(
                    current_blocks, effective_overlap
                )
                if overlap_token_total + block_tokens <= max_tokens:
                    current_blocks, current_tokens = overlap_blocks, overlap_token_total
                else:
                    current_blocks, current_tokens = [], 0

        current_blocks.append(block)
        current_tokens += block_tokens

    if current_blocks:
        chunks.append("\n\n".join(current_blocks))

    return chunks


def split_markdown_sections(markdown_text: str) -> list[tuple[str, str]]:
    """Group Markdown by a heading breadcrumb stack and omit title-only sections."""
    raw_sections: list[tuple[str, list[str]]] = []
    heading_stack: dict[int, str] = {}
    current_heading = "Overview"
    current_lines: list[str] = []
    active_fence = ""

    for line in markdown_text.splitlines():
        next_fence = _next_fence_marker(line, active_fence)

        # Fence lines and all enclosed headings/comments remain section body text.
        if active_fence:
            current_lines.append(line)
            active_fence = next_fence
            continue
        if next_fence:
            current_lines.append(line)
            active_fence = next_fence
            continue

        heading_match = _HEADING_PATTERN.match(line)
        if heading_match:
            if any(item.strip() for item in current_lines):
                raw_sections.append((current_heading, current_lines))

            level = len(heading_match.group(1))
            heading_text = heading_match.group(2).strip()

            # Pop deeper headings, replace the current level, and build a breadcrumb.
            for stale_level in [key for key in heading_stack if key > level]:
                del heading_stack[stale_level]
            heading_stack[level] = heading_text
            current_heading = " > ".join(
                heading_stack[key] for key in sorted(heading_stack)
            )
            current_lines = []
            continue

        if line.strip() or current_lines:
            current_lines.append(line)

    if any(item.strip() for item in current_lines):
        raw_sections.append((current_heading, current_lines))

    return [
        (heading, "\n".join(lines).strip())
        for heading, lines in raw_sections
        if any(item.strip() for item in lines)
    ]
