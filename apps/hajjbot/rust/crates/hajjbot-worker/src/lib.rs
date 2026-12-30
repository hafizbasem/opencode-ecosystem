//! HajjBot v6.0 — Crate #30: `hajjbot-worker` (Solves K-37 + OpenCode Machines `xbasemx`!)
//!
//! Lightweight HMAC-SHA256 Authenticated Remote Worker Daemon (`hj worker --port 8767`):
//! - Runs on `XBASEMX` (`100.x.x.x`) or `BASEMASKA` over Tailscale Mesh
//! - Verifies `X-HajjBot-Sig` HMAC-SHA256 signature on every job dispatch (`ping`, `deep_crawl`, `smart_ingest`)
//! - Zero UI footprint (<8 MB RAM)

use anyhow::Result;
use axum::extract::State;
use axum::http::{HeaderMap, StatusCode};
use axum::response::IntoResponse;
use axum::routing::{get, post};
use axum::{Json, Router};
use chrono::Utc;
use hajjbot_db::HajjDb;
use hajjbot_deep_crawl::run_deep_crawl;
use hajjbot_smart_ingest::smart_ingest_text;
use hmac::{Hmac, Mac};
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use sha2::Sha256;
use std::net::SocketAddr;
use std::path::PathBuf;
use std::sync::Arc;

type HmacSha256 = Hmac<Sha256>;

#[derive(Clone)]
struct WorkerState {
    root: PathBuf,
    secret: String,
    node_name: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct WorkerJobRequest {
    pub job: String,
    #[serde(default)]
    pub payload: Value,
}

pub fn sign_payload(secret: &str, body: &[u8]) -> String {
    let mut mac = HmacSha256::new_from_slice(secret.as_bytes()).expect("HMAC accepts any key size");
    mac.update(body);
    let bytes = mac.finalize().into_bytes();
    bytes.iter().map(|b| format!("{b:02x}")).collect()
}

pub fn verify_signature(secret: &str, body: &[u8], provided_hex: &str) -> bool {
    if secret.is_empty() {
        return true;
    }
    let expected = sign_payload(secret, body);
    expected.eq_ignore_ascii_case(provided_hex.trim())
}

async fn health(State(st): State<WorkerState>) -> impl IntoResponse {
    Json(json!({
        "ok": true,
        "engine": "hajjbot-worker-v6.0",
        "node": st.node_name,
        "ts": Utc::now().to_rfc3339(),
        "offload_ready": true
    }))
}

async fn dispatch(
    State(st): State<WorkerState>,
    headers: HeaderMap,
    Json(req): Json<WorkerJobRequest>,
) -> impl IntoResponse {
    let sig = headers
        .get("x-hajjbot-sig")
        .and_then(|v| v.to_str().ok())
        .unwrap_or("");
    let raw = serde_json::to_vec(&req).unwrap_or_default();
    if !verify_signature(&st.secret, &raw, sig) {
        return (
            StatusCode::UNAUTHORIZED,
            Json(json!({"ok": false, "error": "invalid_hmac_signature"})),
        );
    }

    match req.job.as_str() {
        "ping" => (
            StatusCode::OK,
            Json(json!({"ok": true, "pong": true, "node": st.node_name, "ts": Utc::now().to_rfc3339()})),
        ),
        "deep_crawl" => {
            let apply = req.payload.get("apply").and_then(|v| v.as_bool()).unwrap_or(false);
            let max_seeds = req.payload.get("max_seeds").and_then(|v| v.as_u64()).unwrap_or(6) as usize;
            let db = match HajjDb::open_root(&st.root) {
                Ok(d) => Arc::new(d),
                Err(e) => return (StatusCode::INTERNAL_SERVER_ERROR, Json(json!({"ok": false, "error": e.to_string()}))),
            };
            match run_deep_crawl(&db, &[], apply, max_seeds, 8, 30).await {
                Ok(rep) => (StatusCode::OK, Json(serde_json::to_value(rep).unwrap_or_default())),
                Err(e) => (StatusCode::INTERNAL_SERVER_ERROR, Json(json!({"ok": false, "error": e.to_string()}))),
            }
        }
        "smart_ingest" => {
            let text = req.payload.get("text").and_then(|v| v.as_str()).unwrap_or("");
            let source = req.payload.get("source").and_then(|v| v.as_str()).unwrap_or("xbasemx-worker");
            let apply = req.payload.get("apply").and_then(|v| v.as_bool()).unwrap_or(false);
            let db = match HajjDb::open_root(&st.root) {
                Ok(d) => Arc::new(d),
                Err(e) => return (StatusCode::INTERNAL_SERVER_ERROR, Json(json!({"ok": false, "error": e.to_string()}))),
            };
            match smart_ingest_text(&db, text, source, "remote_worker", apply, 40).await {
                Ok(rep) => (StatusCode::OK, Json(serde_json::to_value(rep).unwrap_or_default())),
                Err(e) => (StatusCode::INTERNAL_SERVER_ERROR, Json(json!({"ok": false, "error": e.to_string()}))),
            }
        }
        other => (
            StatusCode::BAD_REQUEST,
            Json(json!({"ok": false, "error": format!("unknown_job:{other}")})),
        ),
    }
}

pub async fn serve_worker(root: PathBuf, host: &str, port: u16, secret: String) -> Result<()> {
    let node_name = std::env::var("COMPUTERNAME").unwrap_or_else(|_| "NODE".to_string());
    let state = WorkerState { root, secret, node_name };
    let app = Router::new()
        .route("/health", get(health))
        .route("/api/job", post(dispatch))
        .with_state(state);
    let addr: SocketAddr = format!("{host}:{port}").parse()?;
    let listener = tokio::net::TcpListener::bind(addr).await?;
    axum::serve(listener, app).await?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn hmac_sha256_worker_signature_roundtrip() {
        let body = br#"{"job":"ping","payload":{}}"#;
        let sig = sign_payload("top-secret-key", body);
        assert!(verify_signature("top-secret-key", body, &sig));
        assert!(!verify_signature("top-secret-key", body, "deadbeef"));
    }
}
