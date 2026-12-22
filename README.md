# presubot

## Embeddings (Jina AI)

El pipeline RAG usa embeddings de Jina AI (`jina-embeddings-v5-text-small` por
defecto) tanto para ingestión como para consultas, a través de la API REST
compatible con OpenAI (`https://api.jina.ai/v1/embeddings`). Configurá las
variables de `.env.example` (principalmente `JINA_API_KEY`,
`EMBEDDING_MODEL` y `EMBEDDING_DIMENSIONS`).

El modelo por defecto usa 1024 dimensiones y trunca entradas que superen su
límite de tokens (`truncate: true`). Para el free tier se recomienda mantener
lotes chicos (`EMBED_BATCH_SIZE=32`) y reindexar una sola vez.

Si había una colección creada con otro proveedor (por ejemplo Google Gemini o
NVIDIA NIM), es necesario reindexar porque los espacios vectoriales son
incompatibles:

```bash
python -m etl.reindex_chroma \
  --db data/presupuesto2027.db \
  --chroma-url http://127.0.0.1:8000 \
  --collection presupuesto2027_all
```

En Docker:

```bash
docker compose --profile setup run --rm chroma-loader
```

Verificación rápida (requiere `JINA_API_KEY`):

```bash
python -m etl.verify_jina_embeddings
```
