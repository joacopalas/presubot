use anyhow::{bail, Result};
use std::env;

pub const DEFAULT_EMBEDDING_MODEL: &str = "jina-embeddings-v5-text-small";
pub const DEFAULT_EMBEDDING_DIMENSIONS: usize = 1024;
pub const SUPPORTED_EMBEDDING_DIMENSIONS: [usize; 7] = [32, 64, 128, 256, 512, 768, 1024];

#[derive(Clone, Debug)]
pub struct Config {
    pub http_addr: String,
    pub db_path: String,

    pub chroma_base_url: String,
    pub chroma_collection: String,

    pub jina_api_key: String,
    pub jina_base_url: String,
    pub embedding_model: String,
    pub embedding_dimensions: usize,

    pub openrouter_base_url: String,
    pub openrouter_api_key: String,
    pub openrouter_model: String,

    pub top_k: usize,
    pub llm_mock: bool,
}

impl Config {
    pub fn from_env() -> Result<Self> {
        let embedding_dimensions = env::var("EMBEDDING_DIMENSIONS")
            .ok()
            .filter(|v| !v.trim().is_empty())
            .map(|v| {
                v.trim()
                    .parse::<usize>()
                    .map_err(|_| anyhow::anyhow!("EMBEDDING_DIMENSIONS inválido: {}", v))
            })
            .transpose()?
            .unwrap_or(DEFAULT_EMBEDDING_DIMENSIONS);

        let cfg = Self {
            http_addr: env_or("HTTP_ADDR", "127.0.0.1:3001"),
            db_path: env_or("SQLITE_PATH", "../data/presupuesto2027.db"),

            chroma_base_url: env_or("CHROMA_BASE_URL", "http://127.0.0.1:8000/api/v1"),
            chroma_collection: env_or("CHROMA_COLLECTION", "presupuesto2027_all"),

            jina_api_key: env::var("JINA_API_KEY").unwrap_or_default(),
            jina_base_url: env_or("JINA_BASE_URL", "https://api.jina.ai/v1"),
            embedding_model: env_or("EMBEDDING_MODEL", DEFAULT_EMBEDDING_MODEL),
            embedding_dimensions,

            openrouter_base_url: env_or(
                "OPENROUTER_BASE_URL",
                "https://openrouter.ai/api/v1",
            ),
            openrouter_api_key: env::var("OPENROUTER_API_KEY").unwrap_or_default(),
            openrouter_model: env_or("OPENROUTER_MODEL", "openai/gpt-4o-mini"),

            top_k: env::var("TOP_K")
                .ok()
                .and_then(|s| s.parse().ok())
                .unwrap_or(20),

            llm_mock: env::var("LLM_MOCK")
                .map(|v| v == "1" || v.eq_ignore_ascii_case("true"))
                .unwrap_or(false),
        };

        cfg.validate()?;
        Ok(cfg)
    }

    pub fn validate(&self) -> Result<()> {
        if self.jina_api_key.trim().is_empty() {
            bail!("JINA_API_KEY es obligatorio para generar embeddings con Jina AI");
        }

        let model = self.embedding_model.trim();
        if model.is_empty() {
            bail!("EMBEDDING_MODEL no puede estar vacío");
        }

        let model_name = model.strip_prefix("models/").unwrap_or(model);
        if !matches!(
            model_name,
            "jina-embeddings-v5-text-small" | "jina-embeddings-v5-text-nano"
        ) {
            bail!(
                "EMBEDDING_MODEL='{}' no soportado; usá jina-embeddings-v5-text-small o jina-embeddings-v5-text-nano",
                model_name
            );
        }

        if !SUPPORTED_EMBEDDING_DIMENSIONS.contains(&self.embedding_dimensions) {
            bail!(
                "EMBEDDING_DIMENSIONS={} no soportado; valores permitidos: 32, 64, 128, 256, 512, 768 o 1024",
                self.embedding_dimensions
            );
        }

        Ok(())
    }
}

fn env_or(key: &str, default: &str) -> String {
    env::var(key).unwrap_or_else(|_| default.to_string())
}
