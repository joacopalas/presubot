use crate::{
    chroma::{ChromaClient, ChromaHit},
    config::Config,
    db::{self, BudgetItem},
    nim::EmbeddingClient,
    openrouter::LlmClient,
};
use axum::{
    extract::State,
    http::StatusCode,
    response::{IntoResponse, Response},
    Json,
};
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::collections::HashMap;
use std::sync::Arc;

pub struct AppState {
    pub config: Config,
    pub embedder: EmbeddingClient,
    pub chroma: ChromaClient,
    pub llm: LlmClient,
}

#[derive(Debug, Deserialize)]
pub struct QueryRequest {
    pub question: String,
    pub top_k: Option<usize>,
}

#[derive(Debug, Serialize)]
pub struct QueryResponse {
    pub question: String,
    pub answer: String,
    pub total_c: i64,
    pub count: usize,
    pub items: Vec<BudgetItem>,
    pub citations: Vec<String>,
}

pub struct AppError(pub anyhow::Error);

impl IntoResponse for AppError {
    fn into_response(self) -> Response {
        (
            StatusCode::INTERNAL_SERVER_ERROR,
            Json(json!({ "error": self.0.to_string() })),
        )
            .into_response()
    }
}

impl From<anyhow::Error> for AppError {
    fn from(err: anyhow::Error) -> Self {
        Self(err)
    }
}

pub async fn health() -> Json<Value> {
    Json(json!({ "status": "ok" }))
}

pub async fn query(
    State(state): State<Arc<AppState>>,
    Json(req): Json<QueryRequest>,
) -> Result<Json<QueryResponse>, AppError> {
    let top_k = req
        .top_k
        .unwrap_or(state.config.top_k)
        .clamp(1, 100);

    tracing::info!("Query: {:?}", req.question);

    // 1. Embedding de la consulta
    let embedding = state.embedder.embed_query(&req.question).await?;

    // 2. Búsqueda semántica
    let hits = state
        .chroma
        .query(&state.config.chroma_collection, &embedding, top_k)
        .await?;

    if hits.is_empty() {
        return Ok(Json(QueryResponse {
            question: req.question,
            answer: "No encontré registros presupuestarios relacionados con esa consulta."
                .to_string(),
            total_c: 0,
            count: 0,
            items: vec![],
            citations: vec![],
        }));
    }

    // 3. Construir referencias para SQLite
    let mut refs: Vec<(String, String)> = Vec::new();
    let mut order: HashMap<String, (usize, Option<f32>)> = HashMap::new();

    for (idx, hit) in hits.iter().enumerate() {
        let (table, ref_id) = parse_reference(hit);

        if table.is_empty() || ref_id.is_empty() {
            continue;
        }

        order.insert(ref_id.clone(), (idx, hit.distance));
        refs.push((table, ref_id));
    }

    // 4. Buscar en SQLite
    let db_path = state.config.db_path.clone();

    let mut items = tokio::task::spawn_blocking(move || {
        db::fetch_items(&db_path, &refs)
    })
    .await
    .map_err(anyhow::Error::from)??;

    // 5. Ordenar por ranking semántico y asignar distancia
    for item in items.iter_mut() {
        if let Some((_, dist)) = order.get(&item.ref_id) {
            item.distance = *dist;
        }
    }

    items.sort_by_key(|item| {
        order
            .get(&item.ref_id)
            .map(|(idx, _)| *idx)
            .unwrap_or(usize::MAX)
    });

    // 6. Suma exacta en Rust
    let total_c: i64 = items.iter().map(|i| i.monto_c).sum();

    // 7. Contexto para el LLM
    let context = build_context(&items, total_c);

    // 8. Respuesta LLM
    let answer = state.llm.answer(&req.question, &context).await?;

    // 9. Citas simples
    let mut citations = Vec::new();

    for item in &items {
        let citation = format!(
            "{} (tabla: {}, tipo: {})",
            item.page
                .map(|p| format!("página {}", p))
                .unwrap_or_else(|| "sin página".to_string()),
            item.table_name,
            item.record_type
        );

        if !citations.contains(&citation) {
            citations.push(citation);
        }
    }

    Ok(Json(QueryResponse {
        question: req.question,
        answer,
        total_c,
        count: items.len(),
        items,
        citations,
    }))
}

fn parse_reference(hit: &ChromaHit) -> (String, String) {
    if let Some(obj) = hit.metadata.as_object() {
        let table = obj
            .get("table")
            .and_then(|v| v.as_str())
            .unwrap_or("");

        let ref_id = obj
            .get("ref_id")
            .and_then(|v| v.as_str())
            .unwrap_or("");

        if !table.is_empty() && !ref_id.is_empty() {
            return (table.to_string(), ref_id.to_string());
        }
    }

    // Fallback si la metadata no está bien cargada
    if let Some(rest) = hit.id.strip_prefix("form7_") {
        return ("form7_items".to_string(), rest.to_string());
    }

    if let Some(rest) = hit.id.strip_prefix("form12_") {
        return ("form12_resumen".to_string(), rest.to_string());
    }

    if let Some(rest) = hit.id.strip_prefix("gasto_") {
        return ("gasto_jurisdiccion".to_string(), rest.to_string());
    }

    (String::new(), hit.id.clone())
}

fn build_context(items: &[BudgetItem], total_c: i64) -> String {
    let mut lines = Vec::new();

    lines.push(format!(
        "Total calculado por el sistema para los registros recuperados: {}",
        format_pesos(total_c)
    ));

    for (idx, item) in items.iter().enumerate() {
        lines.push(format!(
            "{}. [{}] {} | entidad: {} | programa: {} | fuente: {} | página: {} | monto: {} ({})",
            idx + 1,
            item.record_type,
            item.denominacion,
            item.entidad.clone().unwrap_or_default(),
            item.programa.clone().unwrap_or_default(),
            item.fuente.clone().unwrap_or_default(),
            item
                .page
                .map(|p| p.to_string())
                .unwrap_or_else(|| "s/d".to_string()),
            format_pesos(item.monto_c),
            item.amount_label
        ));
    }

    lines.join("\n")
}

fn format_pesos(cents: i64) -> String {
    let sign = if cents < 0 { "-" } else { "" };
    let cents_abs = cents.abs();

    let pesos = cents_abs / 100;
    let centavos = cents_abs % 100;

    let pesos_str = pesos.to_string();
    let mut grouped_rev = String::new();

    for (idx, ch) in pesos_str.chars().rev().enumerate() {
        if idx > 0 && idx % 3 == 0 {
            grouped_rev.push('.');
        }
        grouped_rev.push(ch);
    }

    let grouped: String = grouped_rev.chars().rev().collect();

    format!("{}${},{:02}", sign, grouped, centavos)
}