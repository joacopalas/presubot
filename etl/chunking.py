from __future__ import annotations

import math
from typing import List

from .jina_embeddings import model_input_token_limit

# Estimación conservadora: 3 caracteres por token. Deja margen para no
# acercarse al límite del modelo y evitar truncamientos silenciosos.
CHARS_PER_TOKEN = 3
SAFETY_MARGIN_TOKENS = 128
DEFAULT_CHUNK_SIZE_TOKENS = 1600
DEFAULT_CHUNK_OVERLAP_TOKENS = 200


def max_safe_chunk_tokens(model: str) -> int:
    return model_input_token_limit(model) - SAFETY_MARGIN_TOKENS


def estimate_tokens(text: str) -> int:
    return max(1, math.ceil(len(text) / CHARS_PER_TOKEN))


def validate_chunk_settings(
    model: str,
    chunk_size_tokens: int,
    chunk_overlap_tokens: int,
) -> None:
    max_safe = max_safe_chunk_tokens(model)
    if chunk_size_tokens <= 0:
        raise ValueError("chunk_size_tokens debe ser mayor a 0")
    if chunk_size_tokens > max_safe:
        raise ValueError(
            f"chunk_size_tokens={chunk_size_tokens} supera el máximo seguro "
            f"({max_safe}) para {model} (límite del modelo: "
            f"{model_input_token_limit(model)}, margen: {SAFETY_MARGIN_TOKENS})"
        )
    if chunk_overlap_tokens < 0 or chunk_overlap_tokens >= chunk_size_tokens:
        raise ValueError(
            "chunk_overlap_tokens debe ser >= 0 y menor que chunk_size_tokens"
        )


def split_document(
    text: str,
    chunk_size_tokens: int = DEFAULT_CHUNK_SIZE_TOKENS,
    chunk_overlap_tokens: int = DEFAULT_CHUNK_OVERLAP_TOKENS,
) -> List[str]:
    """Divide un texto en chunks con solapamiento usando una estimación segura."""
    text = (text or "").strip()
    if not text:
        return []
    if chunk_size_tokens <= 0:
        raise ValueError("chunk_size_tokens debe ser mayor a 0")
    if chunk_overlap_tokens < 0 or chunk_overlap_tokens >= chunk_size_tokens:
        raise ValueError(
            "chunk_overlap_tokens debe ser >= 0 y menor que chunk_size_tokens"
        )

    max_chars = chunk_size_tokens * CHARS_PER_TOKEN
    overlap_chars = chunk_overlap_tokens * CHARS_PER_TOKEN

    if len(text) <= max_chars:
        return [text]

    separators = ("\n", " | ", ". ", "; ", ", ", " ")
    chunks: List[str] = []
    start = 0
    total = len(text)

    while start < total:
        end = min(start + max_chars, total)

        if end < total:
            window = text[start:end]
            min_cut = int(len(window) * 0.5)
            cut = -1
            for separator in separators:
                position = window.rfind(separator)
                if position >= min_cut:
                    cut = max(cut, position + len(separator))
            if cut > 0:
                end = start + cut

        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)

        if end >= total:
            break

        next_start = max(end - overlap_chars, start + 1)
        start = next_start

    return chunks
