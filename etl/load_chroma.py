import argparse
import sqlite3
from urllib.parse import urlparse

import chromadb

from etl.nim_embeddings import NIMEmbeddingFunction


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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="data/presupuesto2027.db")
    ap.add_argument("--chroma-url", default="http://127.0.0.1:8000")
    ap.add_argument("--collection", default="presupuesto2027_all")
    ap.add_argument("--batch-size", type=int, default=64)
    ap.add_argument("--recreate", action="store_true")
    args = ap.parse_args()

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

    total = len(all_ids)
    print(f"\nTotal a embeddear: {total}")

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

    embedding_fn = NIMEmbeddingFunction(input_type="passage")

    collection = client.get_or_create_collection(
        name=args.collection,
        embedding_function=embedding_fn,
        metadata={"hnsw:space": "cosine"},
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


if __name__ == "__main__":
    main()