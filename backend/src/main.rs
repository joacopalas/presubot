mod chroma;
mod config;
mod db;
mod embeddings;
mod openrouter;
mod routes;

use axum::{
    routing::{get, post},
    Router,
};
use std::sync::Arc;
use tower_http::cors::CorsLayer;
use tracing_subscriber::EnvFilter;

#[tokio::main]
async fn main() -> anyhow::Result<()> {
    dotenvy::dotenv().ok();

    tracing_subscriber::fmt()
        .with_env_filter(
            EnvFilter::try_from_default_env()
                .unwrap_or_else(|_| EnvFilter::new("info")),
        )
        .init();

    let config = config::Config::from_env()?;
    let addr = config.http_addr.clone();

    let state = Arc::new(routes::AppState {
        embedder: embeddings::EmbeddingClient::new(&config),
        chroma: chroma::ChromaClient::new(&config),
        llm: openrouter::LlmClient::new(&config),
        config,
    });

    let app = Router::new()
        .route("/health", get(routes::health))
        .route("/query/stream", post(routes::query_stream)) 
        .layer(CorsLayer::permissive())
        .with_state(state);

    tracing::info!("Presubot backend escuchando en {}", addr);

    let listener = tokio::net::TcpListener::bind(&addr).await?;
    axum::serve(listener, app).await?;

    Ok(())
}
