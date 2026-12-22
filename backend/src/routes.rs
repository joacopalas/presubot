use crate::{
    chroma::{ChromaClient, ChromaHit},
    config::Config,
    db::{self, BudgetItem},
    embeddings::EmbeddingClient,
    openrouter::LlmClient,
};
use axum::{
    extract::State,
    Json,
};
use serde::Deserialize;
use serde_json::{json, Value};
use std::collections::HashMap;
use std::sync::Arc;
use axum::response::sse::{Event, KeepAlive, Sse};
use futures::{Stream, StreamExt};
use std::convert::Infallible;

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

pub async fn health() -> Json<Value> {
    Json(json!({ "status": "ok" }))
}

async fn do_retrieval(
    state: &AppState,
    req: &QueryRequest,
) -> anyhow::Result<(Vec<BudgetItem>, i64)> {
    let top_k = req.top_k.unwrap_or(state.config.top_k).clamp(1, 100);

    // 1. Embedding
    let embedding = state.embedder.embed_query(&req.question).await?;

    // 2. Búsqueda en Chroma
    let hits = state
        .chroma
        .query(&state.config.chroma_collection, &embedding, top_k)
        .await?;

    if hits.is_empty() {
        return Ok((vec![], 0));
    }

    // 3. Construir referencias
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
    let mut items = tokio::task::spawn_blocking(move || db::fetch_items(&db_path, &refs))
        .await
        .map_err(anyhow::Error::from)??;

    // 5. Ordenar y asignar distancia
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

    let total_c: i64 = items.iter().map(|i| i.monto_c).sum();

    Ok((items, total_c))
}

    pub async fn query_stream(
        State(state): State<Arc<AppState>>,
        Json(req): Json<QueryRequest>,
    ) -> Sse<impl Stream<Item = Result<Event, Infallible>>> {
        let stream = async_stream::stream! {
            // ------------------------------------------------
            // 1. Retrieval (embedding + Chroma + SQLite)
            // ------------------------------------------------
            let retrieval_result = do_retrieval(&state, &req).await;

            let (items, total_c) = match retrieval_result {
                Ok(r) => r,
                Err(e) => {
                    if let Ok(event) = Event::default().json_data(serde_json::json!({
                        "type": "error",
                        "message": format!("Error en retrieval: {}", e)
                    })) {
                        yield Ok(event);
                    }
                    return;
                }
            };

            // ------------------------------------------------
            // 2. Enviar metadata inicial al frontend
            // ------------------------------------------------
            let metadata_event = serde_json::json!({
                "type": "metadata",
                "total_c": total_c,
                "count": items.len(),
                "items": items
            });

            if let Ok(event) = Event::default().json_data(metadata_event) {
                yield Ok(event);
            }

            // ------------------------------------------------
            // 3. Stream de tokens del LLM
            // ------------------------------------------------
            let context = build_context(&items, total_c);

            match state.llm.answer_stream(&req.question, &context).await {
                Ok(mut token_stream) => {
                    while let Some(token_result) = token_stream.next().await {
                        match token_result {
                            Ok(token) => {
                                if let Ok(event) = Event::default().json_data(serde_json::json!({
                                    "type": "token",
                                    "content": token
                                })) {
                                    yield Ok(event);
                                }
                            }
                            Err(e) => {
                                if let Ok(event) = Event::default().json_data(serde_json::json!({
                                    "type": "error",
                                    "message": e.to_string()
                                })) {
                                    yield Ok(event);
                                }
                                break;
                            }
                        }
                    }
                }
                Err(e) => {
                    if let Ok(event) = Event::default().json_data(serde_json::json!({
                        "type": "error",
                        "message": e.to_string()
                    })) {
                        yield Ok(event);
                    }
                }
            }

            // ------------------------------------------------
            // 4. Evento final
            // ------------------------------------------------
            if let Ok(event) = Event::default().json_data(serde_json::json!({
                "type": "done"
            })) {
                yield Ok(event);
            }
        };

        Sse::new(stream).keep_alive(
            KeepAlive::default()
                .interval(tokio::time::Duration::from_secs(15))
                .text("keep-alive"),
        )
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