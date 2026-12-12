"""Code-fence-safe Markdown section splitting and token-bounded block windowing."""

import re

from app.services.chunking.base import TOKENS_PER_WORD, estimate_tokens

_MIN_SPLIT_WORDS = 20
_HEADING_PATTERN = re.compile(r"^(#{1,3})\s+(.+?)\s*$")
_CODE_FENCE_PATTERN = re.compile(r"^\s*(```|~~~)")


def _flush_lines(pending_lines: list[str], blocks: list[str]) -> None:
    """Join accumulated lines into a stripped block, append if non-empty, and clear buffer."""
    if not pending_lines:
        return
    joined_block = "\n".join(pending_lines).strip()
    if joined_block:
        blocks.append(joined_block)
    pending_lines.clear()


def _next_fence_marker(line: str, active_fence: str) -> str:
    """Track fenced code block state across lines so nested/comment `#` lines stay safe."""
    fence_match = _CODE_FENCE_PATTERN.match(line)
    if not fence_match:
        return active_fence
    if not active_fence:
        return fence_match.group(1)
    # Require the closing line to start with the same marker that opened the fence
    # so embedded alternate markers (e.g., ~~~ inside ```) do not close it prematurely.
    if line.strip().startswith(active_fence):
        return ""
    return active_fence


def split_atomic_blocks(text: str) -> list[str]:
    """Split text into blank-line paragraphs while keeping fenced code blocks intact."""
    blocks: list[str] = []
    current_lines: list[str] = []
    active_fence = ""

    for line in text.splitlines():
        next_fence = _next_fence_marker(line, active_fence)

        # Entering a code fence: flush preceding prose first so code stays an atomic block.
        if not active_fence and next_fence:
            _flush_lines(current_lines, blocks)
            current_lines.append(line)
            active_fence = next_fence
            continue

        # Leaving a code fence: append the closing marker before flushing the fenced block.
        if active_fence and not next_fence:
            current_lines.append(line)
            _flush_lines(current_lines, blocks)
            active_fence = ""
            continue

        if not active_fence and not line.strip():
            _flush_lines(current_lines, blocks)
        else:
            current_lines.append(line)

    _flush_lines(current_lines, blocks)
    return blocks


def split_long_plain_block(
    block: str,
    max_tokens: int,
    overlap_tokens: int,
) -> list[str]:
    """Sub-split an oversized non-code block into overlapping word windows."""
    if estimate_tokens(block) <= max_tokens or _CODE_FENCE_PATTERN.match(block.lstrip()):
        return [block]

    words = block.split()
    # Floor max_words at 20 and cap overlap at half a window so step size always advances.
    max_words = max(_MIN_SPLIT_WORDS, int(max_tokens / TOKENS_PER_WORD))
    overlap_words = min(max_words // 2, max(0, int(overlap_tokens / TOKENS_PER_WORD)))
    step_words = max(1, max_words - overlap_words)

    windows: list[str] = []
    for start_index in range(0, len(words), step_words):
        end_index = start_index + max_words
        windows.append(" ".join(words[start_index:end_index]))
        # Stop once the window reaches the end so we do not emit a redundant trailing subset.
        if end_index >= len(words):
            break
    return windows


def collect_overlap_blocks(
    chunk_blocks: list[str],
    overlap_tokens: int,
) -> tuple[list[str], int]:
    """Select trailing blocks from a completed chunk to carry over as context overlap."""
    if overlap_tokens <= 0:
        return [], 0

    selected_blocks: list[str] = []
    selected_tokens = 0
    for previous_block in reversed(chunk_blocks):
        previous_tokens = estimate_tokens(previous_block)
        if selected_blocks and selected_tokens + previous_tokens > overlap_tokens:
            break
        selected_blocks.append(previous_block)
        selected_tokens += previous_tokens
        if selected_tokens >= overlap_tokens:
            break

    selected_blocks.reverse()
    return selected_blocks, selected_tokens


def window_blocks(text: str, max_tokens: int, overlap_tokens: int) -> list[str]:
    """Pack atomic blocks into chunks of at most `max_tokens` with trailing block overlap."""
    atomic_blocks = [
        part
        for block in split_atomic_blocks(text)
        for part in split_long_plain_block(block, max_tokens, overlap_tokens)
    ]
    if not atomic_blocks:
        return []

    chunks: list[str] = []
    current_blocks: list[str] = []
    current_tokens = 0

    for block in atomic_blocks:
        block_tokens = estimate_tokens(block)
        if current_blocks and current_tokens + block_tokens > max_tokens:
            chunks.append("\n\n".join(current_blocks))
            overlap_blocks, overlap_token_total = collect_overlap_blocks(
                current_blocks,
                overlap_tokens,
            )
            # Only carry over overlap blocks if they still leave room for the incoming block.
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
    """Group Markdown lines into `(heading, body)` sections while keeping code fences intact."""
    raw_sections: list[tuple[str, list[str]]] = []
    current_heading = "Overview"
    current_lines: list[str] = []
    active_fence = ""

    for line in markdown_text.splitlines():
        next_fence = _next_fence_marker(line, active_fence)
        if next_fence != active_fence or active_fence:
            active_fence = next_fence
            current_lines.append(line)
            continue

        heading_match = _HEADING_PATTERN.match(line)
        if heading_match:
            if any(item.strip() for item in current_lines):
                raw_sections.append((current_heading, current_lines))
            current_heading = heading_match.group(2).strip()
            current_lines = [line]
            continue

        current_lines.append(line)

    if any(item.strip() for item in current_lines):
        raw_sections.append((current_heading, current_lines))

    return [
        (heading, "\n".join(lines).strip())
        for heading, lines in raw_sections
        if any(item.strip() for item in lines)
    ]
