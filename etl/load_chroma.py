import argparse
import json
import sqlite3
from pathlib import Path

import chromadb

from etl.nim_embeddings import NIMEmbeddingFunction


def build_embedding_text(row: dict) -> str:
    """Texto para embeddear: descriptivo, sin montos."""
    parts = []
    if row.get("descripcion"):
        parts.append(row["descripcion"])
    if row.get("programa"):
        parts.append(row["programa"])
    if row.get("cat_programatica"):
        parts.append(row["cat_programatica"])
    if row.get("entidad"):
        parts.append(row["entidad"])
    if row.get("partida"):
        parts.append(f"partida {row['partida']}")
    return " | ".join(parts)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="data/presupuesto2027.db")
    ap.add_argument("--chroma-path", default="data/chroma")
    ap.add_argument("--collection", default="presupuesto2027_form7")
    ap.add_argument("--batch-size", type=int, default=64)
    args = ap.parse_args()

    # leer de SQLite
    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row
    rows = conn.execute("SELECT * FROM form7_items").fetchall()
    conn.close()

    print(f"Items a embeddear: {len(rows)}")

    # ChromaDB con NIM
    client = chromadb.PersistentClient(path=args.chroma_path)

    # borrar colección si existe (recarga limpia)
    try:
        client.delete_collection(args.collection)
    except Exception:
        pass

    # Crear embedding function para indexación (passage)
    embedding_fn = NIMEmbeddingFunction(input_type="passage")

    collection = client.get_or_create_collection(
        name=args.collection,
        embedding_function=embedding_fn,
        metadata={"hnsw:space": "cosine"},
    )

    # cargar en batches
    ids = []
    documents = []
    metadatas = []

    for row in rows:
        row_dict = dict(row)
        ids.append(row_dict["id"])
        documents.append(build_embedding_text(row_dict))
        metadatas.append({
            "entidad": row_dict.get("entidad") or "",
            "programa": row_dict.get("programa") or "",
            "cat_programatica": row_dict.get("cat_programatica") or "",
            "partida": row_dict.get("partida") or "",
            "descripcion": row_dict.get("descripcion") or "",
        })

    for i in range(0, len(ids), args.batch_size):
        batch_ids = ids[i : i + args.batch_size]
        batch_docs = documents[i : i + args.batch_size]
        batch_meta = metadatas[i : i + args.batch_size]

        # ChromaDB automáticamente llama a embedding_fn(documents)
        collection.add(
            ids=batch_ids,
            documents=batch_docs,
            metadatas=batch_meta,
        )

        if (i + args.batch_size) % 500 == 0 or i + args.batch_size >= len(ids):
            print(f"  ...{min(i + args.batch_size, len(ids))}/{len(ids)}")

    print(f"\nColección: {args.collection}")
    print(f"Documentos: {collection.count()}")
    print(f"ChromaDB path: {args.chroma_path}")
    print(f"Modelo de embedding: {embedding_fn.model_name}")


if __name__ == "__main__":
    main()