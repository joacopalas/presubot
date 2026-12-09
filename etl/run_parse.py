from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from .parse_form7 import parse_pdf
from .embeddings import embed_texts, embedding_text


def make_id(item: dict) -> str:
    """
    ID determinístico para el ítem.

    No incluimos la página para ayudar a deduplicar repeticiones exactas,
    pero sí incluimos partida, descripción, categoría y costo.
    """
    key = "|".join(
        str(item.get(k, "") or "")
        for k in [
            "partida",
            "fuente",
            "descripcion",
            "costo_total_c",
            "cat_programatica",
            "entidad",
        ]
    )
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:32]


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Parsea ítems Form. 7 del Presupuesto 2027"
    )

    parser.add_argument("--pdf", required=True, help="Ruta al PDF")
    parser.add_argument("--out", required=True, help="Archivo JSONL de salida")
    parser.add_argument("--max-pages", type=int, default=None)
    parser.add_argument(
        "--parse-all-pages",
        action="store_true",
        help="No exigir contexto Form.7 para parsear líneas tipo ítem",
    )
    parser.add_argument(
        "--embed",
        action="store_true",
        help="Genera embeddings con NVIDIA NIM",
    )
    parser.add_argument(
        "--embed-out",
        default=None,
        help="Archivo JSONL de salida para embeddings",
    )

    args = parser.parse_args()

    items = parse_pdf(
        pdf_path=args.pdf,
        max_pages=args.max_pages,
        require_context=not args.parse_all_pages,
    )

    # Deduplicar por ID.
    seen = set()
    unique_items = []

    for item in items:
        item["id"] = make_id(item)
        if item["id"] not in seen:
            seen.add(item["id"])
            unique_items.append(item)

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    with out_path.open("w", encoding="utf-8") as f:
        for item in unique_items:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")

    warnings = sum(1 for item in unique_items if item.get("validacion"))

    print(f"Páginas máximas: {args.max_pages or 'todas'}")
    print(f"Items crudos: {len(items)}")
    print(f"Items únicos: {len(unique_items)}")
    print(f"Items con warning de validación: {warnings}")
    print(f"Salida: {out_path}")

    if args.embed:
        texts = [embedding_text(item) for item in unique_items]
        vectors = embed_texts(texts)

        if len(vectors) != len(unique_items):
            raise RuntimeError(
                f"NIM devolvió {len(vectors)} embeddings para {len(unique_items)} textos"
            )

        embed_out = args.embed_out or str(
            out_path.with_suffix(".embeddings.jsonl")
        )
        embed_out_path = Path(embed_out)

        with embed_out_path.open("w", encoding="utf-8") as f:
            for item, text, vector in zip(unique_items, texts, vectors):
                record = {
                    "id": item["id"],
                    "text": text,
                    "embedding": vector,
                    "metadata": item,
                }
                f.write(json.dumps(record, ensure_ascii=False) + "\n")

        print(f"Embeddings generados: {len(vectors)}")
        print(f"Salida embeddings: {embed_out_path}")


if __name__ == "__main__":
    main()