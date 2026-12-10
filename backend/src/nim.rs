use crate::config::Config;
use anyhow::{anyhow, Result};
use serde_json::{json, Value};

pub struct EmbeddingClient {
    http: reqwest::Client,
    url: String,
    api_key: String,
    model: String,
    extra_body: Value,
}

impl EmbeddingClient {
    pub fn new(cfg: &Config) -> Self {
        let url = format!(
            "{}/embeddings",
            cfg.nim_base_url.trim_end_matches('/')
        );

        Self {
            http: reqwest::Client::new(),
            url,
            api_key: cfg.nim_api_key.clone(),
            model: cfg.nim_embed_model.clone(),
            extra_body: cfg.nim_extra_body.clone(),
        }
    }

    pub async fn embed_query(&self, text: &str) -> Result<Vec<f32>> {
        let mut payload = json!({
            "model": self.model,
            "input": [text]
        });

        if let (Some(obj), Some(extra)) = (
            payload.as_object_mut(),
            self.extra_body.as_object(),
        ) {
            for (k, v) in extra {
                obj.insert(k.clone(), v.clone());
            }
        }

        let mut req = self.http.post(&self.url).json(&payload);

        if !self.api_key.is_empty() {
            req = req.bearer_auth(&self.api_key);
        }

        let resp = req.send().await?;
        let status = resp.status();
        let body = resp.text().await?;

        if !status.is_success() {
            return Err(anyhow!(
                "NIM embeddings error {}: {}",
                status,
                body
            ));
        }

        let v: Value = serde_json::from_str(&body)?;

        let embedding = v
            .pointer("/data/0/embedding")
            .and_then(|e| e.as_array())
            .ok_or_else(|| anyhow!("Respuesta inesperada de NIM: {}", body))?;

        embedding
            .iter()
            .map(|x| {
                x.as_f64()
                    .map(|f| f as f32)
                    .ok_or_else(|| anyhow!("Embedding inválido"))
            })
            .collect()
    }
}