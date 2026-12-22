import argparse
import json
import os
import sqlite3
from typing import Any, Dict, List, Optional, Sequence, Tuple
from urllib.parse import urlparse

import chromadb

from etl.chunking import (
    DEFAULT_CHUNK_OVERLAP_TOKENS,
    DEFAULT_CHUNK_SIZE_TOKENS,
    split_document,
    validate_chunk_settings,
)
from etl.jina_embeddings import JinaEmbeddingFunction


def build_form7_doc(row):
    parts = []
    for k in ("descripcion", "programa", "cat_programatica", "entidad"):
        if row.get(k):
            parts.append(row[k])
    if row.get("partida"):
        parts.append(f"partida {row['partida']}")
    return " | ".join(parts)


def build_form12_doc(row):
    parts = []
    if row.get("denominacion"):
        parts.append(row["denominacion"])
    if row.get("inciso"):
        parts.append(f"inciso {row['inciso']}")
    if row.get("fuente"):
        parts.append(row["fuente"])
    for k in ("subjurisdiccion", "jurisdiccion", "entidad"):
        if row.get(k):
            parts.append(row[k])
    return " | ".join(parts)


def build_gasto_doc(row):
    parts = []
    if row.get("denominacion"):
        parts.append(row["denominacion"])
    if row.get("codigo"):
        parts.append(row["codigo"])
    if row.get("programa"):
        parts.append(row["programa"])
    if row.get("fuente"):
        parts.append(row["fuente"])
    for k in ("jurisdiccion", "entidad"):
        if row.get(k):
            parts.append(row[k])
    return " | ".join(parts)


def collect_form7(conn):
    rows = conn.execute("SELECT * FROM form7_items").fetchall()
    ids, docs, metas = [], [], []
    for r in rows:
        r = dict(r)
        ids.append(f"form7_{r['id']}")
        docs.append(build_form7_doc(r))
        metas.append({
            "record_type": "form7_item",
            "table": "form7_items",
            "ref_id": r["id"],
            "entidad": r.get("entidad") or "",
            "denominacion": r.get("descripcion") or "",
            "is_total": 0,
        })
    return ids, docs, metas


def collect_form12(conn):
    rows = conn.execute(
        "SELECT * FROM form12_resumen WHERE is_total = 0"
    ).fetchall()
    ids, docs, metas = [], [], []
    for r in rows:
        r = dict(r)
        ids.append(f"form12_{r['id']}")
        docs.append(build_form12_doc(r))
        metas.append({
            "record_type": "form12_item",
            "table": "form12_resumen",
            "ref_id": r["id"],
            "entidad": r.get("entidad") or "",
            "denominacion": r.get("denominacion") or "",
            "is_total": 0,
        })
    return ids, docs, metas


def collect_gastos(conn):
    rows = conn.execute(
        "SELECT * FROM gasto_jurisdiccion WHERE is_total = 0"
    ).fetchall()
    ids, docs, metas = [], [], []
    for r in rows:
        r = dict(r)
        ids.append(f"gasto_{r['id']}")
        docs.append(build_gasto_doc(r))
        metas.append({
            "record_type": r.get("nivel") or "gasto_objeto",
            "table": "gasto_jurisdiccion",
            "ref_id": r["id"],
            "entidad": r.get("entidad") or "",
            "denominacion": r.get("denominacion") or "",
            "is_total": 0,
        })
    return ids, docs, metas


def prepare_chunked_records(
    ids: Sequence[str],
    docs: Sequence[str],
    metas: Sequence[Dict[str, Any]],
    chunk_size_tokens: int,
    chunk_overlap_tokens: int,
) -> Tuple[List[str], List[str], List[Dict[str, Any]], int]:
    """Descarta documentos vacíos y divide en chunks seguros con solapamiento."""
    out_ids: List[str] = []
    out_docs: List[str] = []
    out_metas: List[Dict[str, Any]] = []
    skipped = 0

    for record_id, doc, meta in zip(ids, docs, metas):
        chunks = split_document(
            doc,
            chunk_size_tokens=chunk_size_tokens,
            chunk_overlap_tokens=chunk_overlap_tokens,
        )
        if not chunks:
            skipped += 1
            continue

        for chunk_index, chunk in enumerate(chunks):
            chunk_id = (
                record_id
                if len(chunks) == 1
                else f"{record_id}__chunk_{chunk_index:03d}"
            )
            chunk_meta = dict(meta)
            chunk_meta["chunk_index"] = chunk_index
            if len(chunks) > 1:
                chunk_meta["chunk_count"] = len(chunks)

            out_ids.append(chunk_id)
            out_docs.append(chunk)
            out_metas.append(chunk_meta)

    return out_ids, out_docs, out_metas, skipped


def _metadata_dict(metadata: Any) -> Dict[str, Any]:
    if isinstance(metadata, dict):
        return dict(metadata)
    if isinstance(metadata, str):
        try:
            parsed = json.loads(metadata)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass
    return {}


def _resolve_chunk_settings(
    args: argparse.Namespace, model: str
) -> Tuple[int, int]:
    chunk_size = args.chunk_size_tokens
    if chunk_size is None:
        chunk_size = int(
            os.getenv("CHUNK_SIZE_TOKENS", str(DEFAULT_CHUNK_SIZE_TOKENS))
        )
    chunk_overlap = args.chunk_overlap_tokens
    if chunk_overlap is None:
        chunk_overlap = int(
            os.getenv(
                "CHUNK_OVERLAP_TOKENS", str(DEFAULT_CHUNK_OVERLAP_TOKENS)
            )
        )

    validate_chunk_settings(model, chunk_size, chunk_overlap)
    return chunk_size, chunk_overlap


def _validate_existing_collection(
    client: chromadb.ClientAPI,
    collection_name: str,
    embedding_fn: JinaEmbeddingFunction,
) -> None:
    try:
        existing = client.get_collection(name=collection_name)
    except Exception:
        return

    metadata = _metadata_dict(existing.metadata)
    space = metadata.get("hnsw:space")
    configured_model = metadata.get("embedding_model")
    configured_dimensions = metadata.get("embedding_dimensions")

    if space is not None and str(space).lower() != "cosine":
        raise SystemExit(
            f"La colección '{collection_name}' usa distancia '{space}', pero se "
            "requiere 'cosine'. Reindexá con --recreate."
        )

    if (
        str(configured_model) != embedding_fn.model_name
        or str(configured_dimensions) != str(embedding_fn.dimensions)
    ):
        raise SystemExit(
            f"La colección '{collection_name}' fue creada con "
            f"modelo={configured_model!r}, dimensiones={configured_dimensions!r}; "
            f"la configuración actual es modelo={embedding_fn.model_name!r}, "
            f"dimensiones={embedding_fn.dimensions}. Los embeddings de proveedores "
            "distintos son incompatibles: reindexá con --recreate (o usá "
            "python -m etl.reindex_chroma)."
        )


def main(argv: Optional[Sequence[str]] = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="data/presupuesto2027.db")
    ap.add_argument("--chroma-url", default="http://127.0.0.1:8000")
    ap.add_argument("--collection", default="presupuesto2027_all")
    ap.add_argument("--batch-size", type=int, default=64)
    ap.add_argument("--recreate", action="store_true")
    ap.add_argument("--chunk-size-tokens", type=int, default=None)
    ap.add_argument("--chunk-overlap-tokens", type=int, default=None)
    args = ap.parse_args(argv)

    embedding_fn = JinaEmbeddingFunction()
    chunk_size_tokens, chunk_overlap_tokens = _resolve_chunk_settings(
        args, embedding_fn.model_name
    )

    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row

    all_ids, all_docs, all_metas = [], [], []

    ids, docs, metas = collect_form7(conn)
    all_ids += ids; all_docs += docs; all_metas += metas
    print(f"Form.7: {len(ids)} registros")

    ids, docs, metas = collect_form12(conn)
    all_ids += ids; all_docs += docs; all_metas += metas
    print(f"Form.12: {len(ids)} registros")

    ids, docs, metas = collect_gastos(conn)
    all_ids += ids; all_docs += docs; all_metas += metas
    print(f"Gastos jurisdicción: {len(ids)} registros")

    conn.close()

    source_total = len(all_ids)
    all_ids, all_docs, all_metas, skipped_empty = prepare_chunked_records(
        all_ids,
        all_docs,
        all_metas,
        chunk_size_tokens=chunk_size_tokens,
        chunk_overlap_tokens=chunk_overlap_tokens,
    )

    total = len(all_ids)
    print(
        f"\nRegistros fuente: {source_total} | vacíos descartados: "
        f"{skipped_empty} | chunks a embeber: {total}"
    )
    print(
        f"Embedding: {embedding_fn.model_name} | dimensiones: "
        f"{embedding_fn.dimensions} | chunk_size_tokens: {chunk_size_tokens} | "
        f"chunk_overlap_tokens: {chunk_overlap_tokens}"
    )

    if total == 0:
        print("Nada para cargar. Saliendo.")
        return

    # Usar cliente HTTP en lugar de PersistentClient.
    # --chroma-url permite apuntar al servicio "chroma" dentro de Docker.
    url = urlparse(args.chroma_url)
    try:
        client = chromadb.HttpClient(
            host=url.hostname or "127.0.0.1",
            port=url.port or (443 if url.scheme == "https" else 8000),
            ssl=url.scheme == "https",
        )
        client.heartbeat()
    except Exception as e:
        raise SystemExit(
            f"No se pudo conectar a Chroma en {args.chroma_url}: {e}"
        )

    if args.recreate:
        try:
            client.delete_collection(args.collection)
            print(f"Colección '{args.collection}' borrada.")
        except Exception:
            pass
    else:
        _validate_existing_collection(client, args.collection, embedding_fn)

    collection = client.get_or_create_collection(
        name=args.collection,
        embedding_function=embedding_fn,
        metadata={
            "hnsw:space": "cosine",
            "embedding_provider": "jina-ai",
            "embedding_model": embedding_fn.model_name,
            "embedding_dimensions": embedding_fn.dimensions,
        },
    )

    for i in range(0, total, args.batch_size):
        collection.add(
            ids=all_ids[i : i + args.batch_size],
            documents=all_docs[i : i + args.batch_size],
            metadatas=all_metas[i : i + args.batch_size],
        )

        done = min(i + args.batch_size, total)
        if done % 500 == 0 or done == total:
            print(f"  ...{done}/{total}")

    print(f"\nColección: {args.collection}")
    print(f"Documentos totales: {collection.count()}")
    print(f"Modelo de embedding: {embedding_fn.model_name}")
    print(f"Dimensiones: {embedding_fn.dimensions}")
    print("Distancia: cosine")


if __name__ == "__main__":
    main()
