import json
import os
import time
from typing import List

import requests
from chromadb.api.types import Documents, EmbeddingFunction, Embeddings


class NIMEmbeddingFunction(EmbeddingFunction):
    """
    Embedding function que usa NVIDIA NIM (OpenAI-compatible API).
    
    Para indexar documentos: input_type="passage"
    Para queries: input_type="query"
    """
        
    def __init__(self, api_key=None, base_url=None, model_name=None, input_type="passage"):
        # Cargar .env explícitamente
        try:
            from dotenv import load_dotenv
            load_dotenv()
        except ImportError:
            pass

        self.api_key = api_key or os.getenv("NIM_API_KEY", "")
        self.base_url = (base_url or os.getenv("NIM_BASE_URL", "http://localhost:8000/v1")).rstrip("/")
        self.model_name = model_name or os.getenv("NIM_EMBED_MODEL", "nvidia/nv-embedqa-mistral-7b-v2")
        self.input_type = input_type

        # DEBUG: imprimir configuración
        print(f"[NIM] base_url: {self.base_url}")
        print(f"[NIM] model: {self.model_name}")
        print(f"[NIM] api_key: {'cargada (' + self.api_key[:8] + '...)' if self.api_key else 'VACÍA'}")
        
    def __call__(self, input: Documents) -> Embeddings:
        """Genera embeddings para una lista de documentos."""
        if not input:
            return []
        
        url = f"{self.base_url}/embeddings"
        headers = {"Content-Type": "application/json"}
        
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        
        payload = {
            "model": self.model_name,
            "input": input,
            "input_type": self.input_type,  # passage o query
        }
        
        all_embeddings = []
        batch_size = 32
        
        for i in range(0, len(input), batch_size):
            batch = input[i : i + batch_size]
            payload["input"] = batch
            
            last_error = None
            for attempt in range(3):
                try:
                    resp = requests.post(url, json=payload, headers=headers, timeout=180)
                    resp.raise_for_status()
                    data = resp.json()
                    
                    # Formato OpenAI: {"data": [{"embedding": [...], "index": 0}, ...]}
                    if "data" in data:
                        rows = sorted(data["data"], key=lambda x: x.get("index", 0))
                        embeddings = [row["embedding"] for row in rows]
                        all_embeddings.extend(embeddings)
                        break
                    
                    raise ValueError(f"Respuesta inesperada: {list(data.keys())}")
                    
                except Exception as e:
                    last_error = e
                    if attempt < 2:
                        time.sleep(2 ** attempt)
                    else:
                        raise RuntimeError(f"Error en NIM embeddings: {last_error}")
        
        return all_embeddings