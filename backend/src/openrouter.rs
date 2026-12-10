use crate::config::Config;
use anyhow::{anyhow, Result};
use serde_json::{json, Value};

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

    pub async fn answer(&self, question: &str, context: &str) -> Result<String> {
        if self.mock {
            return Ok(format!(
                "Respuesta simulada (LLM_MOCK=true).\n\nConsulta: {question}\n\nContexto utilizado:\n{context}"
            ));
        }

        let url = format!("{}/chat/completions", self.base_url);

        let payload = json!({
            "model": self.model,
            "temperature": 0,
            "messages": [
                {
                    "role": "system",
                    "content": SYSTEM_PROMPT
                },
                {
                    "role": "user",
                    "content": format!(
                        "Consulta del ciudadano:\n{}\n\nRegistros recuperados del presupuesto:\n{}",
                        question,
                        context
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
        let body = resp.text().await?;

        if !status.is_success() {
            return Err(anyhow!("OpenRouter error {}: {}", status, body));
        }

        let v: Value = serde_json::from_str(&body)?;

        let content = v
            .pointer("/choices/0/message/content")
            .and_then(|c| c.as_str())
            .unwrap_or("")
            .to_string();

        if content.trim().is_empty() {
            return Err(anyhow!("OpenRouter devolvió respuesta vacía: {}", body));
        }

        Ok(content)
    }
}