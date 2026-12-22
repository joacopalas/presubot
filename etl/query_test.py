import argparse
import sqlite3

import chromadb

from etl.jina_embeddings import embed_query, get_embedder


def format_pesos(centavos: int) -> str:
    pesos = centavos / 100
    return f"${pesos:,.2f}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--query", required=True)
    ap.add_argument("--db", default="data/presupuesto2027.db")
    ap.add_argument("--chroma-path", default="data/chroma")
    ap.add_argument("--collection", default="presupuesto2027_form7")
    ap.add_argument("--top-k", type=int, default=30)
    args = ap.parse_args()

    # 1. Conectar a Chroma SIN embedding_function custom
    client = chromadb.PersistentClient(path=args.chroma_path)
    collection = client.get_collection(name=args.collection)

    # 2. Generar el embedding de la query con Jina (task=retrieval.query)
    query_embedding = embed_query(args.query)
    embedder = get_embedder()

    print(f"[DEBUG] Query embebida con: {embedder.model_name}")
    print(f"[DEBUG] Dimensión del embedding: {len(query_embedding)}")
    print(f"[DEBUG] Documentos en colección: {collection.count()}")

    # 3. Buscar usando el embedding directamente (NO query_texts)
    results = collection.query(
        query_embeddings=[query_embedding],
        n_results=args.top_k,
        include=["distances", "metadatas"],
    )

    ids = results["ids"][0]
    distances = results["distances"][0]

    if not ids:
        print("No se encontraron resultados.")
        return

    # 4. Obtener montos exactos de SQLite
    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row
    # Los IDs de la colección pueden incluir prefijos/chunks; usamos ref_id si existe.
    metadatas = results.get("metadatas") or [[]]
    raw_ids = []
    for idx, result_id in enumerate(ids):
        meta = metadatas[0][idx] if metadatas and idx < len(metadatas[0]) else {}
        raw_ids.append((meta or {}).get("ref_id") or result_id)
    placeholders = ",".join("?" * len(raw_ids))
    rows = conn.execute(
        f"SELECT * FROM form7_items WHERE id IN ({placeholders})", raw_ids
    ).fetchall()
    conn.close()

    # Ordenar por distancia (menor = más relevante)
    id_to_dist = {raw_id: dist for raw_id, dist in zip(raw_ids, distances)}
    rows_sorted = sorted(rows, key=lambda r: id_to_dist.get(r["id"], 999))

    # 5. Agregar
    total_costo = sum(r["costo_c"] for r in rows_sorted)
    por_entidad = {}
    for r in rows_sorted:
        ent = r["entidad"] or "N/A"
        por_entidad[ent] = por_entidad.get(ent, 0) + r["costo_c"]

    # 6. Imprimir
    print(f"\nConsulta: \"{args.query}\"")
    print(f"Resultados: {len(rows_sorted)} ítems")
    print(f"Costo total: {format_pesos(total_costo)}")

    print(f"\nPor entidad:")
    for ent, cost in sorted(por_entidad.items(), key=lambda x: -x[1]):
        print(f"  {ent:30} {format_pesos(cost):>20}")

    print(f"\nDetalle (top 15):")
    print(f"{'Dist':>6} {'Entidad':12} {'Programa':30} {'Descripción':40} {'Costo':>16}")
    print("-" * 112)
    for r in rows_sorted[:15]:
        dist = id_to_dist.get(r["id"], 0)
        print(
            f"{dist:6.3f} "
            f"{(r['entidad'] or 'N/A')[:12]:12} "
            f"{(r['programa'] or 'N/A')[:30]:30} "
            f"{r['descripcion'][:40]:40} "
            f"{format_pesos(r['costo_c']):>16}"
        )


if __name__ == "__main__":
    main()
