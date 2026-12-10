use serde_json::Value;
use std::env;

#[derive(Clone, Debug)]
pub struct Config {
    pub http_addr: String,
    pub db_path: String,

    pub chroma_base_url: String,
    pub chroma_collection: String,

    pub nim_base_url: String,
    pub nim_api_key: String,
    pub nim_embed_model: String,
    pub nim_extra_body: Value,

    pub openrouter_base_url: String,
    pub openrouter_api_key: String,
    pub openrouter_model: String,

    pub top_k: usize,
    pub llm_mock: bool,
}

impl Config {
    pub fn from_env() -> Self {
        let nim_extra_body = env::var("NIM_EMBED_EXTRA_BODY")
            .ok()
            .and_then(|s| serde_json::from_str::<Value>(&s).ok())
            .unwrap_or_else(|| serde_json::json!({ "input_type": "query" }));

        Self {
            http_addr: env_or("HTTP_ADDR", "127.0.0.1:3001"),
            db_path: env_or("SQLITE_PATH", "../data/presupuesto2027.db"),

            chroma_base_url: env_or("CHROMA_BASE_URL", "http://127.0.0.1:8000/api/v1"),
            chroma_collection: env_or("CHROMA_COLLECTION", "presupuesto2027_all"),

            nim_base_url: env_or("NIM_BASE_URL", "https://integrate.api.nvidia.com/v1"),
            nim_api_key: env::var("NIM_API_KEY").unwrap_or_default(),
            nim_embed_model: env_or("NIM_EMBED_MODEL", ""),
            nim_extra_body,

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
        }
    }
}

fn env_or(key: &str, default: &str) -> String {
    env::var(key).unwrap_or_else(|_| default.to_string())
}