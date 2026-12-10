use crate::config::Config;
use anyhow::{anyhow, Result};
use serde::Deserialize;
use serde_json::{json, Value};

#[derive(Debug, Deserialize)]
pub struct ChromaQueryResponse {
    pub ids: Vec<Vec<String>>,
    pub distances: Option<Vec<Vec<f32>>>,
    pub metadatas: Option<Vec<Vec<Value>>>,
}

#[derive(Debug, Clone)]
pub struct ChromaHit {
    pub id: String,
    pub distance: Option<f32>,
    pub metadata: Value,
}

pub struct ChromaClient {
    http: reqwest::Client,
    base_url: String,
}

impl ChromaClient {
    pub fn new(cfg: &Config) -> Self {
        Self {
            http: reqwest::Client::new(),
            base_url: cfg.chroma_base_url.trim_end_matches('/').to_string(),
        }
    }

  async fn collection_id(&self, name: &str) -> Result<String> {
    let url = format!("{}/collections", self.base_url);

    let resp = self.http.get(&url).send().await?;
    let status = resp.status();
    let body = resp.text().await?;

    if !status.is_success() {
        return Err(anyhow!(
            "Chroma collections error {}: {}",
            status,
            body
        ));
    }

    let v: Value = serde_json::from_str(&body)?;

    // v1: devuelve array directo [{"name": "...", "id": "..."}]
    // v2: puede devolver array o {"collections": [...]}
    let collections = v
        .as_array()
        .cloned()
        .or_else(|| v.get("collections").and_then(|c| c.as_array()).cloned())
        .ok_or_else(|| anyhow!("Respuesta inesperada de Chroma: {}", body))?;

    for c in collections {
        let collection_name = c.get("name").and_then(|n| n.as_str());

        if collection_name == Some(name) {
            // v1 usa "id", v2 puede usar "id" o "uuid"
            let id = c
                .get("id")
                .or_else(|| c.get("uuid"))
                .and_then(|i| i.as_str());

            if let Some(id) = id {
                tracing::info!("Colección '{}' encontrada con id={}", name, id);
                return Ok(id.to_string());
            }
        }
    }

    Err(anyhow!(
        "No se encontró la colección '{}'. Disponibles: {}",
        name,
        {
            let v2: Value = serde_json::from_str(&body).unwrap();
            let cols = v2
                .as_array()
                .cloned()
                .or_else(|| v2.get("collections").and_then(|c| c.as_array()).cloned())
                .unwrap_or_default();

            let names: Vec<String> = cols
                .iter()
                .filter_map(|c| c.get("name").and_then(|n| n.as_str()))
                .map(|s| s.to_string())   // ← clave: owned String
                .collect();

            names.join(", ")
        }
    ))
}

    pub async fn query(
        &self,
        collection_name: &str,
        embedding: &[f32],
        n_results: usize,
    ) -> Result<Vec<ChromaHit>> {
        let collection_id = self.collection_id(collection_name).await?;

        let url = format!(
            "{}/collections/{}/query",
            self.base_url, collection_id
        );

        let payload = json!({
            "query_embeddings": [embedding.to_vec()],
            "n_results": n_results,
            "include": ["metadatas", "distances"]
        });

        let resp = self.http.post(&url).json(&payload).send().await?;

        let status = resp.status();
        let body = resp.text().await?;

        if !status.is_success() {
            return Err(anyhow!("Chroma query error {}: {}", status, body));
        }

        let parsed: ChromaQueryResponse = serde_json::from_str(&body).map_err(|e| {
            anyhow!(
                "Error parseando respuesta de Chroma: {}. Body: {}",
                e,
                &body[..body.len().min(500)]
            )
        })?;

        let ids = parsed.ids.into_iter().next().unwrap_or_default();

        let distances = parsed
            .distances
            .and_then(|d| d.into_iter().next())
            .unwrap_or_default();

        let metadatas = parsed
            .metadatas
            .and_then(|m| m.into_iter().next())
            .unwrap_or_default();

        let mut hits = Vec::new();

        for (i, id) in ids.iter().enumerate() {
            hits.push(ChromaHit {
                id: id.clone(),
                distance: distances.get(i).copied(),
                metadata: metadatas.get(i).cloned().unwrap_or(Value::Null),
            });
        }

        Ok(hits)
    }
}