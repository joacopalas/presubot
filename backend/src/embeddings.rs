use crate::config::Config;
use anyhow::{anyhow, bail, Context, Result};
use serde_json::{json, Value};
use std::time::Duration;

#[allow(dead_code)]
const EMBED_BATCH_SIZE: usize = 32;
const MAX_RETRIES: usize = 5;
const MAX_INPUT_TOKENS_SMALL: usize = 32_768;
const MAX_INPUT_TOKENS_NANO: usize = 8_192;
// Estimación conservadora (3 caracteres por token) para no superar el límite real.
const CHARS_PER_TOKEN: usize = 3;

#[derive(Clone, Copy, Debug)]
#[allow(dead_code)]
enum EmbeddingTask {
    Document,
    Query,
}

impl EmbeddingTask {
    fn jina_task(self) -> &'static str {
        match self {
            EmbeddingTask::Document => "retrieval.passage",
            EmbeddingTask::Query => "retrieval.query",
        }
    }
}

/// Cliente de embeddings de Jina AI (API REST compatible con OpenAI).
///
/// Expone la interfaz del pipeline RAG (`embed_documents` / `embed_query`)
/// para que los callers no dependan del proveedor concreto.
pub struct EmbeddingClient {
    http: reqwest::Client,
    base_url: String,
    api_key: String,
    model: String,
    dimensions: usize,
}

impl EmbeddingClient {
    pub fn new(cfg: &Config) -> Self {
        let http = reqwest::Client::builder()
            .timeout(Duration::from_secs(120))
            .build()
            .unwrap_or_else(|_| reqwest::Client::new());

        Self {
            http,
            base_url: cfg.jina_base_url.trim_end_matches('/').to_string(),
            api_key: cfg.jina_api_key.clone(),
            model: cfg.embedding_model.trim().to_string(),
            dimensions: cfg.embedding_dimensions,
        }
    }

    #[allow(dead_code)]
    pub fn model(&self) -> &str {
        &self.model
    }

    #[allow(dead_code)]
    pub fn dimensions(&self) -> usize {
        self.dimensions
    }

    pub async fn embed_query(&self, text: &str) -> Result<Vec<f32>> {
        let text = text.trim();
        if text.is_empty() {
            bail!("La consulta para embeddings está vacía");
        }

        let mut embeddings = self
            .embed(&[text.to_string()], EmbeddingTask::Query)
            .await?;

        embeddings
            .pop()
            .ok_or_else(|| anyhow!("Jina no devolvió el embedding de la consulta"))
    }

    #[allow(dead_code)]
    pub async fn embed_documents(&self, texts: &[String]) -> Result<Vec<Vec<f32>>> {
        let cleaned: Vec<String> = texts
            .iter()
            .filter(|text| !text.trim().is_empty())
            .map(|text| text.trim().to_string())
            .collect();

        if cleaned.is_empty() {
            return Ok(Vec::new());
        }

        let mut all_embeddings = Vec::with_capacity(cleaned.len());
        for batch in cleaned.chunks(EMBED_BATCH_SIZE) {
            let mut batch_embeddings = self.embed(batch, EmbeddingTask::Document).await?;
            all_embeddings.append(&mut batch_embeddings);
        }

        Ok(all_embeddings)
    }

    fn model_name(&self) -> &str {
        self.model.strip_prefix("models/").unwrap_or(&self.model)
    }

    fn max_input_tokens(&self) -> usize {
        if self.model_name().contains("nano") {
            MAX_INPUT_TOKENS_NANO
        } else {
            MAX_INPUT_TOKENS_SMALL
        }
    }

    fn validate_text_size(&self, text: &str) -> Result<()> {
        let limit = self.max_input_tokens();
        let estimated_tokens = text.chars().count().div_ceil(CHARS_PER_TOKEN);
        if estimated_tokens > limit {
            bail!(
                "Texto demasiado largo para {}: ~{} tokens (límite {})",
                self.model_name(),
                estimated_tokens,
                limit
            );
        }
        Ok(())
    }

    async fn embed(&self, texts: &[String], task: EmbeddingTask) -> Result<Vec<Vec<f32>>> {
        if texts.is_empty() {
            return Ok(Vec::new());
        }

        for text in texts {
            self.validate_text_size(text)?;
        }

        let endpoint = format!("{}/embeddings", self.base_url);
        let payload = json!({
            "model": self.model_name(),
            "input": texts,
            "task": task.jina_task(),
            "dimensions": self.dimensions,
            "truncate": true,
        });

        let mut last_error: Option<anyhow::Error> = None;

        for attempt in 0..=MAX_RETRIES {
            let response = self
                .http
                .post(&endpoint)
                .header("Authorization", format!("Bearer {}", self.api_key))
                .json(&payload)
                .send()
                .await;

            match response {
                Ok(resp) => {
                    let status = resp.status();
                    let body = resp.text().await.unwrap_or_default();

                    if status.is_success() {
                        let vectors = self.parse_response(&body, texts.len())?;
                        return vectors
                            .into_iter()
                            .map(|values| self.postprocess(values))
                            .collect();
                    }

                    let retryable = status.as_u16() == 429 || status.is_server_error();
                    let err = anyhow!(
                        "Jina embeddings error {}: {}",
                        status,
                        truncate(&body, 500)
                    );

                    if !retryable || attempt == MAX_RETRIES {
                        return Err(err);
                    }
                    last_error = Some(err);
                }
                Err(err) => {
                    let retryable = err.is_timeout() || err.is_connect();
                    let wrapped = anyhow!("Error de red llamando a Jina embeddings: {}", err);

                    if !retryable || attempt == MAX_RETRIES {
                        return Err(wrapped);
                    }
                    last_error = Some(wrapped);
                }
            }

            let retry_delay = Duration::from_millis(500 * (1u64 << attempt.min(4)));
            tokio::time::sleep(retry_delay).await;
        }

        Err(last_error.unwrap_or_else(|| anyhow!("Error desconocido en Jina embeddings")))
    }

    fn parse_response(&self, body: &str, expected: usize) -> Result<Vec<Vec<f64>>> {
        let value: Value =
            serde_json::from_str(body).context("Respuesta inválida de Jina embeddings")?;

        let data = value
            .get("data")
            .and_then(|v| v.as_array())
            .ok_or_else(|| anyhow!("Respuesta inesperada de Jina: {}", truncate(body, 500)))?;

        if data.len() != expected {
            bail!(
                "Jina devolvió {} embeddings para {} textos",
                data.len(),
                expected
            );
        }

        let mut items: Vec<&Value> = data.iter().collect();
        if items.iter().all(|item| item.get("index").is_some()) {
            items.sort_by_key(|item| item.get("index").and_then(|v| v.as_u64()).unwrap_or(0));
        }

        let mut vectors = Vec::with_capacity(expected);
        for item in items {
            let values = item
                .get("embedding")
                .and_then(|v| v.as_array())
                .ok_or_else(|| anyhow!("Embedding inválido en respuesta de Jina"))?;
            vectors.push(parse_values(values)?);
        }

        Ok(vectors)
    }

    fn postprocess(&self, values: Vec<f64>) -> Result<Vec<f32>> {
        if values.len() != self.dimensions {
            bail!(
                "Dimensión de embedding inesperada: {} (esperada {})",
                values.len(),
                self.dimensions
            );
        }

        if values.iter().any(|v| !v.is_finite()) {
            bail!("Embedding contiene valores no finitos");
        }

        let norm = values.iter().map(|v| v * v).sum::<f64>().sqrt();
        if !norm.is_finite() || norm <= 1e-12 {
            bail!("Embedding nulo o inválido");
        }

        let vector: Vec<f32> = values.iter().map(|v| (v / norm) as f32).collect();

        if vector.iter().any(|v| !v.is_finite()) {
            bail!("Embedding contiene valores no finitos");
        }

        Ok(vector)
    }
}

fn parse_values(values: &[Value]) -> Result<Vec<f64>> {
    values
        .iter()
        .map(|value| {
            value
                .as_f64()
                .ok_or_else(|| anyhow!("Embedding inválido"))
        })
        .collect()
}

fn truncate(text: &str, max_chars: usize) -> &str {
    match text.char_indices().nth(max_chars) {
        Some((idx, _)) => &text[..idx],
        None => text,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn test_config(model: &str, dimensions: usize) -> Config {
        Config {
            http_addr: "127.0.0.1:0".to_string(),
            db_path: ":memory:".to_string(),
            chroma_base_url: "http://localhost:8000".to_string(),
            chroma_collection: "test".to_string(),
            jina_api_key: "test-key".to_string(),
            jina_base_url: "https://example.invalid".to_string(),
            embedding_model: model.to_string(),
            embedding_dimensions: dimensions,
            openrouter_base_url: "https://example.invalid".to_string(),
            openrouter_api_key: String::new(),
            openrouter_model: "test".to_string(),
            top_k: 10,
            llm_mock: true,
        }
    }

    #[test]
    fn normalizes_truncated_embedding_001() {
        let cfg = test_config("jina-embeddings-v5-text-small", 32);
        let client = EmbeddingClient::new(&cfg);

        // Ejercitamos la regla de normalización con un vector de dimensión real.
        let mut values = vec![0.0_f64; 32];
        values[0] = 3.0;
        values[1] = 4.0;
        let normalized = client.postprocess(values).unwrap();
        let norm = normalized.iter().map(|v| v * v).sum::<f32>().sqrt();
        assert!((norm - 1.0).abs() < 1e-5);
        assert!((normalized[0] - 0.6).abs() < 1e-5);
        assert!((normalized[1] - 0.8).abs() < 1e-5);
    }

    #[test]
    fn rejects_retired_or_wrong_dimensions() {
        assert!(test_config("jina-embeddings-v5-text-small", 1024)
            .validate()
            .is_ok());
        assert!(
            test_config("jina-embeddings-v5-text-nano", 768)
                .validate()
                .is_ok()
        );
        assert!(test_config("jina-embeddings-v2-base-en", 768)
            .validate()
            .is_err());
        assert!(test_config("jina-embeddings-v5-text-small", 100)
            .validate()
            .is_err());
    }

    #[tokio::test]
    async fn empty_documents_return_empty_and_metadata_is_exposed() {
        let cfg = test_config("jina-embeddings-v5-text-small", 1024);
        let client = EmbeddingClient::new(&cfg);
        assert_eq!(client.model(), "jina-embeddings-v5-text-small");
        assert_eq!(client.dimensions(), 1024);
        let embeddings = client.embed_documents(&[]).await.unwrap();
        assert!(embeddings.is_empty());
    }

    #[test]
    fn parses_openai_compatible_response_sorted_by_index() {
        let cfg = test_config("jina-embeddings-v5-text-small", 2);
        let client = EmbeddingClient::new(&cfg);
        let body = r#"{
            "data": [
                {"index": 1, "embedding": [0.0, 2.0]},
                {"index": 0, "embedding": [3.0, 4.0]}
            ]
        }"#;
        let parsed = client.parse_response(body, 2).unwrap();
        assert_eq!(parsed[0], vec![3.0, 4.0]);
        assert_eq!(parsed[1], vec![0.0, 2.0]);
    }
}
