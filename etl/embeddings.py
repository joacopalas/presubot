from __future__ import annotations

from typing import Any, Dict, List

from .jina_embeddings import (
    DEFAULT_EMBEDDING_DIMENSIONS,
    DEFAULT_EMBEDDING_MODEL,
    JinaEmbedder,
    JinaEmbeddingFunction,
    embed_documents,
    embed_query,
)


def embedding_text(item: Dict[str, Any]) -> str:
    """
    Texto que se va a embeddear.

    Importante: no incluimos montos aquí.
    Los montos quedan en SQLite como fuente de verdad.
    """
    parts = []

    if item.get("descripcion"):
        parts.append(item["descripcion"])

    if item.get("cat_programatica"):
        parts.append(item["cat_programatica"])

    if item.get("subjurisdiccion"):
        parts.append(item["subjurisdiccion"])

    if item.get("entidad"):
        parts.append(item["entidad"])

    if item.get("partida"):
        parts.append(f"partida {item['partida']}")

    return " | ".join(parts)


def embed_texts(texts: List[str]) -> List[List[float]]:
    """Compatibilidad con el ETL histórico: embebe documentos con Jina AI."""
    return embed_documents(texts)


__all__ = [
    "DEFAULT_EMBEDDING_DIMENSIONS",
    "DEFAULT_EMBEDDING_MODEL",
    "JinaEmbedder",
    "JinaEmbeddingFunction",
    "embed_documents",
    "embed_query",
    "embed_texts",
    "embedding_text",
]
