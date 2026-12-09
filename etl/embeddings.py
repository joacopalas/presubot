from __future__ import annotations

import json
import os
import time
from typing import Any, Dict, List

import requests

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


NIM_BASE_URL = os.getenv("NIM_BASE_URL", "http://localhost:8000/v1").rstrip("/")
NIM_API_KEY = os.getenv("NIM_API_KEY", "")
NIM_EMBED_MODEL = os.getenv("NIM_EMBED_MODEL", "nvidia/nv-embedqa-mistral-7b-v2")
EMBED_BATCH_SIZE = int(os.getenv("EMBED_BATCH_SIZE", "8"))

# Algunos modelos de NVIDIA NIM requieren campos extra como input_type.
# Para indexar documentos: passage.
# Para consultas: query.
_extra = os.getenv("NIM_EMBED_EXTRA_BODY", '{"input_type":"passage"}')
try:
    NIM_EMBED_EXTRA_BODY = json.loads(_extra)
except Exception:
    NIM_EMBED_EXTRA_BODY = {}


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
    if not texts:
        return []

    url = f"{NIM_BASE_URL}/embeddings"

    headers = {
        "Content-Type": "application/json",
    }

    if NIM_API_KEY:
        headers["Authorization"] = f"Bearer {NIM_API_KEY}"

    all_embeddings: List[List[float]] = []

    for i in range(0, len(texts), EMBED_BATCH_SIZE):
        batch = texts[i : i + EMBED_BATCH_SIZE]

        payload = {
            "model": NIM_EMBED_MODEL,
            "input": batch,
            **NIM_EMBED_EXTRA_BODY,
        }

        last_error = None

        for attempt in range(3):
            try:
                resp = requests.post(url, json=payload, headers=headers, timeout=180)
                resp.raise_for_status()
                data = resp.json()

                # Formato OpenAI:
                # {"data": [{"embedding": [...], "index": 0}, ...]}
                if "data" in data:
                    rows = sorted(data["data"], key=lambda x: x.get("index", 0))
                    embeddings = []
                    for row in rows:
                        emb = row.get("embedding") or row.get("vector")
                        if emb is None:
                            raise ValueError("Embedding vacío en respuesta NIM")
                        embeddings.append(emb)

                    all_embeddings.extend(embeddings)
                    break

                # Algunos endpoints pueden devolver:
                # {"embeddings": [[...], [...]]}
                if "embeddings" in data:
                    all_embeddings.extend(data["embeddings"])
                    break

                raise ValueError(f"Respuesta inesperada de NIM: {list(data.keys())}")

            except Exception as e:
                last_error = e
                if attempt < 2:
                    time.sleep(2 ** attempt)
                else:
                    raise RuntimeError(f"Error llamando a NIM embeddings: {last_error}")

    return all_embeddings