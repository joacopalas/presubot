from __future__ import annotations

import math
import os
import re
import time
from typing import Any, Dict, List, Optional, Sequence

import requests
from chromadb.api.types import Documents, EmbeddingFunction, Embeddings

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass


DEFAULT_EMBEDDING_MODEL = "jina-embeddings-v5-text-small"
DEFAULT_EMBEDDING_DIMENSIONS = 1024
SUPPORTED_EMBEDDING_DIMENSIONS = (32, 64, 128, 256, 512, 768, 1024)
SUPPORTED_EMBEDDING_MODELS = (
    "jina-embeddings-v5-text-small",
    "jina-embeddings-v5-text-nano",
)
DEFAULT_BASE_URL = "https://api.jina.ai/v1"

RETRIEVAL_DOCUMENT = "retrieval.passage"
RETRIEVAL_QUERY = "retrieval.query"

# Límites de entrada por modelo (tokens). Jina es una API compatible con OpenAI;
# enviamos `truncate=True`, pero validamos localmente para no desperdiciar tokens
# del free tier con textos demasiado largos.
MODEL_INPUT_TOKEN_LIMITS = {
    "jina-embeddings-v5-text-small": 32768,
    "jina-embeddings-v5-text-nano": 8192,
}


def _normalize_model_name(model: str) -> str:
    model = model.strip()
    if not model:
        raise ValueError("EMBEDDING_MODEL no puede estar vacío")
    if model not in SUPPORTED_EMBEDDING_MODELS:
        raise ValueError(
            f"EMBEDDING_MODEL='{model}' no soportado; usá "
            "jina-embeddings-v5-text-small o jina-embeddings-v5-text-nano"
        )
    return model


def _validate_dimensions(dimensions: int) -> int:
    if dimensions not in SUPPORTED_EMBEDDING_DIMENSIONS:
        raise ValueError(
            f"EMBEDDING_DIMENSIONS={dimensions} no soportado; "
            "valores permitidos: 32, 64, 128, 256, 512, 768 o 1024"
        )
    return dimensions


def model_input_token_limit(model: str) -> int:
    model = _normalize_model_name(model)
    return MODEL_INPUT_TOKEN_LIMITS[model]


def _status_code(exc: BaseException) -> Optional[int]:
    for attr in ("status_code", "code"):
        value = getattr(exc, attr, None)
        if isinstance(value, int):
            return value

    response = getattr(exc, "response", None)
    if response is not None:
        value = getattr(response, "status_code", None)
        if isinstance(value, int):
            return value

    match = re.search(r"\b(429|5\d\d)\b", str(exc))
    if match:
        return int(match.group(1))
    return None


def _is_retryable(exc: BaseException) -> bool:
    status = _status_code(exc)
    if status == 429 or (status is not None and 500 <= status <= 599):
        return True
    if isinstance(
        exc,
        (
            TimeoutError,
            ConnectionError,
            requests.Timeout,
            requests.ConnectionError,
        ),
    ):
        return True
    name = exc.__class__.__name__.lower()
    return "timeout" in name or "connect" in name


class JinaEmbedder:
    """Proveedor de embeddings de Jina AI con la interfaz del pipeline RAG."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
        dimensions: Optional[int] = None,
        batch_size: Optional[int] = None,
        max_retries: Optional[int] = None,
        retry_base_delay: Optional[float] = None,
        client: Optional[Any] = None,
    ) -> None:
        self.api_key = (api_key or os.getenv("JINA_API_KEY") or "").strip()
        if not self.api_key and client is None:
            raise RuntimeError(
                "Falta JINA_API_KEY: configurala en el entorno para generar "
                "embeddings con Jina AI"
            )

        self.base_url = (
            base_url
            or os.getenv("JINA_BASE_URL", DEFAULT_BASE_URL)
        ).strip().rstrip("/")
        if not self.base_url:
            raise ValueError("JINA_BASE_URL no puede estar vacío")

        self.model = _normalize_model_name(
            model or os.getenv("EMBEDDING_MODEL", DEFAULT_EMBEDDING_MODEL)
        )

        raw_dimensions = (
            dimensions
            if dimensions is not None
            else os.getenv("EMBEDDING_DIMENSIONS", str(DEFAULT_EMBEDDING_DIMENSIONS))
        )
        try:
            parsed_dimensions = int(raw_dimensions)
        except (TypeError, ValueError) as exc:
            raise ValueError(
                f"EMBEDDING_DIMENSIONS inválido: {raw_dimensions!r}"
            ) from exc
        self.dimensions = _validate_dimensions(parsed_dimensions)

        resolved_batch_size = (
            batch_size
            if batch_size is not None
            else os.getenv("EMBED_BATCH_SIZE", "32")
        )
        try:
            parsed_batch_size = int(resolved_batch_size)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"EMBED_BATCH_SIZE inválido: {resolved_batch_size!r}") from exc
        # Jina acepta lotes grandes, pero mantenemos lotes chicos para cuidar
        # el límite de tokens/requests del free tier.
        self.batch_size = max(1, min(parsed_batch_size, 100))

        resolved_retries = (
            max_retries
            if max_retries is not None
            else os.getenv("EMBED_MAX_RETRIES", "5")
        )
        self.max_retries = max(0, int(resolved_retries))

        resolved_delay = (
            retry_base_delay
            if retry_base_delay is not None
            else os.getenv("EMBED_RETRY_BASE_SECONDS", "1.0")
        )
        self.retry_base_delay = max(0.0, float(resolved_delay))

        self._client = client or requests.Session()

    @property
    def model_name(self) -> str:
        return self.model

    @property
    def endpoint(self) -> str:
        return f"{self.base_url}/embeddings"

    def _format_text(self, text: str, task: str) -> str:
        return text

    def _postprocess(self, values: Sequence[Any]) -> List[float]:
        vector = [float(v) for v in values]
        if len(vector) != self.dimensions:
            raise ValueError(
                f"Dimensión de embedding inesperada: {len(vector)} "
                f"(esperada {self.dimensions})"
            )
        if any(not math.isfinite(v) for v in vector):
            raise ValueError("Embedding contiene valores no finitos (NaN/Inf)")

        norm = math.sqrt(sum(v * v for v in vector))
        if not math.isfinite(norm) or norm <= 1e-12:
            raise ValueError("Embedding nulo o inválido")

        return [v / norm for v in vector]

    def _embed_batch(self, texts: Sequence[str], task: str) -> List[List[float]]:
        formatted = [self._format_text(text, task) for text in texts]
        payload: Dict[str, Any] = {
            "model": self.model,
            "input": formatted,
            "task": RETRIEVAL_QUERY if task == "query" else RETRIEVAL_DOCUMENT,
            "dimensions": self.dimensions,
            "truncate": True,
        }
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        last_error: Optional[BaseException] = None
        for attempt in range(self.max_retries + 1):
            try:
                response = self._client.post(
                    self.endpoint,
                    headers=headers,
                    json=payload,
                    timeout=120,
                )
                if response.status_code >= 400:
                    response.raise_for_status()
                data = response.json().get("data")
                if not isinstance(data, list) or len(data) != len(formatted):
                    raise RuntimeError(
                        f"Jina devolvió datos inesperados para {len(formatted)} textos"
                    )
                if all(isinstance(item, dict) and "index" in item for item in data):
                    data = sorted(data, key=lambda item: item["index"])
                vectors = [
                    self._postprocess(item.get("embedding") or [])
                    for item in data
                ]
                return vectors
            except Exception as exc:  # noqa: BLE001 - se clasifica como reintentable o no
                last_error = exc
                if attempt >= self.max_retries or not _is_retryable(exc):
                    raise
                delay = self.retry_base_delay * (2**attempt)
                if delay > 0:
                    time.sleep(delay)

        raise RuntimeError(f"Error llamando a Jina embeddings: {last_error}")

    def _validate_text_size(self, text: str) -> None:
        limit = model_input_token_limit(self.model)
        estimated_tokens = max(1, math.ceil(len(text) / 3))
        if estimated_tokens > limit:
            raise ValueError(
                f"Texto demasiado largo para {self.model}: ~{estimated_tokens} "
                f"tokens (límite {limit}); dividilo en chunks antes de embeber"
            )

    def embed_documents(self, texts: Sequence[str]) -> List[List[float]]:
        """Genera embeddings para documentos no vacíos en lotes."""
        cleaned = [
            text.strip()
            for text in texts
            if isinstance(text, str) and text.strip()
        ]
        if not cleaned:
            return []

        for text in cleaned:
            self._validate_text_size(text)

        all_embeddings: List[List[float]] = []
        for start in range(0, len(cleaned), self.batch_size):
            batch = cleaned[start : start + self.batch_size]
            all_embeddings.extend(self._embed_batch(batch, task="document"))
        return all_embeddings

    def embed_query(self, text: str) -> List[float]:
        """Genera el embedding de una consulta de usuario."""
        if not isinstance(text, str) or not text.strip():
            raise ValueError("La consulta para embeddings está vacía")
        query = text.strip()
        self._validate_text_size(query)
        result = self._embed_batch([query], task="query")
        return result[0]


class JinaEmbeddingFunction(EmbeddingFunction):
    """Adaptador de JinaEmbedder para la API EmbeddingFunction de Chroma."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model_name: Optional[str] = None,
        dimensions: Optional[int] = None,
        embedder: Optional[JinaEmbedder] = None,
    ) -> None:
        self.embedder = embedder or get_embedder(
            api_key=api_key,
            base_url=base_url,
            model=model_name,
            dimensions=dimensions,
        )

    @property
    def model_name(self) -> str:
        return self.embedder.model_name

    @property
    def dimensions(self) -> int:
        return self.embedder.dimensions

    @staticmethod
    def name() -> str:
        return "jina-ai"

    def get_config(self) -> Dict[str, Any]:
        return {
            "model_name": self.embedder.model_name,
            "dimensions": self.embedder.dimensions,
        }

    @staticmethod
    def build_from_config(config: Dict[str, Any]) -> "JinaEmbeddingFunction":
        return JinaEmbeddingFunction(
            model_name=config.get("model_name"),
            dimensions=config.get("dimensions"),
        )

    def default_space(self) -> str:
        return "cosine"

    def supported_spaces(self) -> List[str]:
        return ["cosine", "ip"]

    def __call__(self, input: Documents) -> Embeddings:
        return self.embedder.embed_documents(list(input))

    def embed_query(self, input: Documents) -> Embeddings:
        if isinstance(input, str):
            return [self.embedder.embed_query(input)]
        return [
            self.embedder.embed_query(text)
            for text in input
            if isinstance(text, str) and text.strip()
        ]


_default_embedder: Optional[JinaEmbedder] = None


def get_embedder(
    api_key: Optional[str] = None,
    base_url: Optional[str] = None,
    model: Optional[str] = None,
    dimensions: Optional[int] = None,
) -> JinaEmbedder:
    global _default_embedder
    if (
        api_key is not None
        or base_url is not None
        or model is not None
        or dimensions is not None
    ):
        return JinaEmbedder(
            api_key=api_key,
            base_url=base_url,
            model=model,
            dimensions=dimensions,
        )
    if _default_embedder is None:
        _default_embedder = JinaEmbedder()
    return _default_embedder


def reset_default_embedder() -> None:
    global _default_embedder
    _default_embedder = None


def embed_documents(texts: Sequence[str]) -> List[List[float]]:
    return get_embedder().embed_documents(texts)


def embed_query(text: str) -> List[float]:
    return get_embedder().embed_query(text)
