"""Reindexa por completo Chroma con el pipeline de embeddings de Jina AI.

Uso:
    python -m etl.reindex_chroma --db data/presupuesto2027.db \
        --chroma-url http://127.0.0.1:8000 --collection presupuesto2027_all

Este comando fuerza --recreate: borra la colección (un espacio vectorial de otro
proveedor es incompatible con el de Jina) y vuelve a embeber todos los documentos.
"""
from __future__ import annotations

import sys

from .load_chroma import main as load_chroma_main


def main() -> None:
    args = [arg for arg in sys.argv[1:] if arg != "--recreate"]
    load_chroma_main(["--recreate", *args])


if __name__ == "__main__":
    main()
