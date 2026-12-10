use crate::config::Config;
use anyhow::{anyhow, Result};
use bytes::Bytes;
use futures::{Stream, StreamExt};
use serde_json::{json, Value};
use std::pin::Pin;

const SYSTEM_PROMPT: &str = r#"
Sos un asistente de transparencia presupuestaria de la Municipalidad de General Pueyrredon.

Reglas obligatorias:
1. Usá únicamente los registros provistos en el contexto.
2. No inventes partidas, programas, entidades ni montos.
3. Los montos ya vienen calculados por el sistema. No hagas sumas ni cálculos matemáticos.
4. Si la información no alcanza, decilo claramente.
5. Respondé en español claro, pensado para ciudadanos no técnicos.
6. Cuando cites un gasto, mencioná entidad, programa, página y tipo de registro si están disponibles.
7. No uses información externa ni conocimiento general.
"#;

/// Stream de tokens de texto enviado
pub type TokenStream = Pin<Box<dyn Stream<Item = Result<String>> + Send>>;

pub struct LlmClient {
    http: reqwest::Client,
    base_url: String,
    api_key: String,
    model: String,
    mock: bool,
}

impl LlmClient {
    pub fn new(cfg: &Config) -> Self {
        Self {
            http: reqwest::Client::new(),
            base_url: cfg.openrouter_base_url.trim_end_matches('/').to_string(),
            api_key: cfg.openrouter_api_key.clone(),
            model: cfg.openrouter_model.clone(),
            mock: cfg.llm_mock,
        }
    }

    // ----------------------------------------------------------------
    // Respuesta en streaming — usada por /query/stream
    // ----------------------------------------------------------------
    pub async fn answer_stream(
        &self,
        question: &str,
        context: &str,
    ) -> Result<TokenStream> {
        // Modo mock: emite palabras de a poco para probar el streaming
        if self.mock {
            let mock_text = format!(
                "Respuesta simulada en streaming para: \"{question}\".\n\n{}",
                context
            );
            let words: Vec<String> = mock_text
                .split_inclusive(' ')
                .map(|s| s.to_string())
                .collect();

            let stream = async_stream::try_stream! {
                for word in words {
                    yield word;
                    tokio::time::sleep(tokio::time::Duration::from_millis(30)).await;
                }
            };
            return Ok(Box::pin(stream));
        }

        let url = format!("{}/chat/completions", self.base_url);

        let payload = json!({
            "model": self.model,
            "temperature": 0,
            "stream": true,
            "messages": [
                { "role": "system", "content": SYSTEM_PROMPT },
                {
                    "role": "user",
                    "content": format!(
                        "Consulta del ciudadano:\n{}\n\nRegistros recuperados del presupuesto:\n{}",
                        question, context
                    )
                }
            ]
        });

        let mut req = self.http.post(&url).json(&payload);
        if !self.api_key.is_empty() {
            req = req.bearer_auth(&self.api_key);
        }

        let req = req
            .header("HTTP-Referer", "http://localhost:5173")
            .header("X-Title", "PresuBot");

        let resp = req.send().await?;
        let status = resp.status();

        if !status.is_success() {
            let body = resp.text().await?;
            return Err(anyhow!("OpenRouter stream error {}: {}", status, body));
        }

        let byte_stream = resp.bytes_stream();

        let stream = async_stream::try_stream! {
            tokio::pin!(byte_stream);
            let mut buffer: Vec<u8> = Vec::new();

            while let Some(chunk_result) = byte_stream.next().await {
                let chunk: Bytes = chunk_result?;
                buffer.extend_from_slice(&chunk);

                // Procesar todas las líneas completas del buffer
                while let Some(pos) = buffer.iter().position(|&b| b == b'\n') {
                    let line_bytes: Vec<u8> = buffer.drain(..=pos).collect();
                    let line = String::from_utf8_lossy(&line_bytes).trim().to_string();

                    if line.is_empty() {
                        continue;
                    }

                    if let Some(data) = line.strip_prefix("data: ") {
                        let data = data.trim();

                        if data == "[DONE]" {
                            return;
                        }

                        if let Ok(json_val) = serde_json::from_str::<Value>(data) {
                            if let Some(content) = json_val
                                .pointer("/choices/0/delta/content")
                                .and_then(|c| c.as_str())
                            {
                                if !content.is_empty() {
                                    yield content.to_string();
                                }
                            }
                        }
                    }
                }
            }
        };

        Ok(Box::pin(stream))
    }
}