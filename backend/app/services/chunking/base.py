"""Base chunking strategy contract and token estimation helpers."""

import math
from abc import ABC, abstractmethod
from typing import Any

from app.domain.models import ChunkPayload

# Conservative English-prose multiplier converting whitespace-delimited words to tokens.
TOKENS_PER_WORD = 1.3
MAX_SECTION_LABEL_LENGTH = 255


def estimate_tokens(text: str) -> int:
    """Estimate tokens conservatively using both word and character density."""
    if not text or not text.strip():
        return 0

    # The word formula handles normal prose, while characters-per-token catches
    # dense code/URLs that contain few whitespace-delimited words.
    word_estimate = math.ceil(len(text.split()) * TOKENS_PER_WORD)
    character_estimate = math.ceil(len(text) / 3.5)
    return max(1, word_estimate, character_estimate)


def truncate_label(label: str, limit: int = MAX_SECTION_LABEL_LENGTH) -> str:
    """Strip whitespace and clamp a section label to the database column limit."""
    return label.strip()[:limit]


class ChunkingStrategy(ABC):
    """Abstract base strategy for turning parsed candidate artifacts into `ChunkPayload` items."""

    @abstractmethod
    def chunk(self, *args: Any, **kwargs: Any) -> list[ChunkPayload]:
        """Split a source artifact into normalized `ChunkPayload` instances."""

    @staticmethod
    def _build_payload(
        *,
        source_type: str,
        section_label: str,
        content: str,
        page_number: int | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> ChunkPayload:
        """Create a normalized `ChunkPayload` with clamped label and estimated token count."""
        return ChunkPayload(
            source_type=source_type,
            section_label=truncate_label(section_label),
            page_number=page_number,
            content=content,
            token_count=estimate_tokens(content),
            metadata_json=metadata or {},
        )
