"""Verificación rápida del pipeline de embeddings Jina AI + Chroma.

Requiere JINA_API_KEY configurada. Hace llamadas reales a la API de Jina.

Uso:
    python -m etl.verify_jina_embeddings
"""
from __future__ import annotations

import math
import tempfile

import chromadb

from etl.chunking import max_safe_chunk_tokens
from etl.jina_embeddings import (
    JinaEmbeddingFunction,
    embed_documents,
    embed_query,
    get_embedder,
)


def _validate_vector(vector, expected_dimensions, require_unit_norm):
    assert len(vector) == expected_dimensions, (
        f"dimensión {len(vector)} != {expected_dimensions}"
    )
    assert all(math.isfinite(v) for v in vector), "vector contiene NaN/Inf"
    norm = math.sqrt(sum(v * v for v in vector))
    assert norm > 1e-6, "vector nulo"
    if require_unit_norm:
        assert abs(norm - 1.0) < 1e-3, f"norma {norm} no es ~1.0"
    return norm


def main():
    embedder = get_embedder()
    expected_dimensions = embedder.dimensions

    docs = [
        "Compra de artículos de librería y papelería para establecimientos educativos",
        "Servicio de recolección de residuos sólidos y limpieza urbana",
        "Mantenimiento de espacios verdes, plazas y arbolado público",
        "Obra de pavimentación y repavimentación de calles municipales",
    ]
    ids = ["libreria", "residuos", "espacios_verdes", "pavimento"]
    query = "¿Dónde se compran útiles de librería y papelería?"

    doc_vectors = embed_documents(docs)
    assert len(doc_vectors) == len(docs)
    doc_norms = [
        _validate_vector(v, expected_dimensions, require_unit_norm=True)
        for v in doc_vectors
    ]

    query_vector = embed_query(query)
    query_norm = _validate_vector(
        query_vector, expected_dimensions, require_unit_norm=True
    )

    # Documentos vacíos se descartan.
    assert embed_documents(["   ", ""]) == []

    with tempfile.TemporaryDirectory(prefix="presubot-jina-verify-") as tmpdir:
        client = chromadb.PersistentClient(path=tmpdir)
        embedding_fn = JinaEmbeddingFunction(embedder=embedder)
        collection = client.create_collection(
            name="verify_jina",
            embedding_function=embedding_fn,
            metadata={
                "hnsw:space": "cosine",
                "embedding_provider": "jina-ai",
                "embedding_model": embedder.model_name,
                "embedding_dimensions": embedder.dimensions,
            },
        )
        collection.add(ids=ids, documents=docs)

        results = collection.query(
            query_embeddings=[query_vector],
            n_results=2,
            include=["distances", "documents"],
        )

        top_id = results["ids"][0][0]
        top_distance = results["distances"][0][0]
        assert top_id == "libreria", (
            f"se esperaba 'libreria' como resultado más cercano, llegó {top_id!r}"
        )

    print("Verificación Jina OK")
    print(f"  Modelo: {embedder.model_name}")
    print(f"  Dimensiones: {expected_dimensions}")
    print(
        f"  Normas documentos: min={min(doc_norms):.6f} max={max(doc_norms):.6f}"
    )
    print(f"  Norma query: {query_norm:.6f}")
    print(f"  Max safe chunk tokens: {max_safe_chunk_tokens(embedder.model_name)}")
    print(f"  Top hit: {top_id} (distance={top_distance:.6f})")


if __name__ == "__main__":
    main()
