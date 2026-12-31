//! `hajjbotd` — APEX-FLEET v3.0 Axum 0.8 Reactive SSE Cockpit + Streamable HTTP MCP Server.
//!
//! Binds `127.0.0.1:8766` (or `--port 8765` for drop-in replacement) with:
//! - `/`             : Modern zero-build dark-glass SSE Live Cockpit UI
//! - `/api/status`   : Sub-2ms Rust guard + counts + version
//! - `/api/funnel`   : Live TR join funnel + 24h already_member leak rate
//! - `/api/bi`       : Embedded BI analytics (source ROI, 7d trend, aging)
//! - `/api/search`   : Tantivy BM25 + Turkish Trigram RRF hybrid search
//! - `/api/win`      : Native Win32/DWM ops-split layout audit
//! - `/api/cdp`      : Passive Chrome WA tab health inspector
//! - `/api/stream`   : Real-time Server-Sent Events (`text/event-stream`, 2s tick)
//! - `/mcp`          : Streamable HTTP MCP JSON-RPC 2.0 endpoint (`X-HajjBot-Token` protected for mutations)

use anyhow::Result;
use axum::extract::{Query, State};
use axum::http::{HeaderMap, StatusCode};
use axum::response::sse::{Event, KeepAlive, Sse};
use axum::response::{Html, IntoResponse, Json};
use axum::routing::{get, post};
use axum::Router;
use clap::Parser;
use futures_util::stream::Stream;
use hajjbot_analytics_duck::analyze_query_yield;
use hajjbot_brain::HybridSearchIndex;
use hajjbot_cdp::inspect_wa_tabs;
use hajjbot_core::{bus_tail, tab_lease_status};
use hajjbot_db::HajjDb;
use hajjbot_discovery::run_tr_discovery;
use hajjbot_events::EventLedger;
use hajjbot_hygiene::run_hygiene_sweep;
use hajjbot_mcp::McpServer;
use hajjbot_mcp_app::read_mcp_app_resource;
use hajjbot_mission_dag::list_missions;
use hajjbot_nexus::probe_fleet_mesh;
use hajjbot_omni_bridge::execute_macro;
use hajjbot_opencode_sse::OPENCODE_BASE;
use hajjbot_pulse_push::{poll_once, read_notifications};
use hajjbot_sovereign_os::os_system_vitals;
use hajjbot_types::ENGINE_VERSION;
use hajjbot_win::audit_layout;
use hajjbot_xray::fleet_live;
use serde::Deserialize;
use serde_json::{Value, json};
use std::convert::Infallible;
use std::fs;
use std::net::SocketAddr;
use std::path::PathBuf;
use std::sync::Arc;
use std::time::Duration;
use tokio_stream::StreamExt as _;
use tokio_stream::wrappers::IntervalStream;

#[derive(Parser)]
#[command(name = "hajjbotd", version = ENGINE_VERSION)]
struct Args {
    #[arg(long, env = "HAJJBOT_ROOT", default_value = r"C:\COMPUTERUSEAGENT\whatsapp-groups")]
    root: PathBuf,
    #[arg(long, default_value = "127.0.0.1")]
    host: String,
    #[arg(long, default_value_t = 8766)]
    port: u16,
}

#[derive(Clone)]
struct AppState {
    db: Arc<HajjDb>,
    mcp: Arc<McpServer>,
    token: Option<String>,
}

fn check_token(state: &AppState, headers: &HeaderMap) -> bool {
    let Some(ref expected) = state.token else {
        return true;
    };
    if expected.is_empty() {
        return true;
    }
    headers
        .get("x-hajjbot-token")
        .and_then(|v| v.to_str().ok())
        .is_some_and(|got| got.trim() == expected)
}

const COCKPIT_HTML: &str = r#"<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>HajjBot APEX-FLEET v3.0 · Rust + Blood + OpenCode Live Cockpit</title>
<style>
  :root { --bg:#090d16; --card:#111827; --border:#1f2937; --accent:#22d3ee; --ok:#34d399; --warn:#fbbf24; --bad:#f87171; --txt:#f1f5f9; --mut:#94a3b8; }
  * { box-sizing:border-box; font-family:system-ui,-apple-system,Segoe UI,sans-serif; }
  body { margin:0; background:radial-gradient(circle at top,#0f172a,#090d16 65%); color:var(--txt); padding:20px; }
  header { display:flex; justify-content:space-between; align-items:center; border-bottom:1px solid var(--border); padding-bottom:14px; margin-bottom:20px; }
  .badge { display:inline-block; padding:4px 10px; border-radius:999px; font-size:12px; font-weight:600; background:#0ea5e922; color:var(--accent); border:1px solid #22d3ee44; }
  .grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(220px,1fr)); gap:14px; margin-bottom:18px; }
  .card { background:rgba(17,24,39,.88); border:1px solid var(--border); border-radius:14px; padding:16px; backdrop-filter:blur(10px); }
  .k { font-size:12px; color:var(--mut); text-transform:uppercase; letter-spacing:.05em; }
  .v { font-size:28px; font-weight:700; margin-top:6px; }
  .sub { font-size:12px; color:var(--mut); margin-top:4px; }
  .ok { color:var(--ok); } .warn { color:var(--warn); } .bad { color:var(--bad); }
  .two { display:grid; grid-template-columns:1.3fr 1fr; gap:14px; }
  table { width:100%; border-collapse:collapse; font-size:13px; }
  th,td { text-align:left; padding:7px 8px; border-bottom:1px solid var(--border); }
  th { color:var(--mut); font-weight:600; }
  input { width:100%; padding:10px 12px; border-radius:10px; border:1px solid var(--border); background:#0b1220; color:var(--txt); margin-bottom:10px; }
</style>
</head>
<body>
<header>
  <div>
    <h1 style="margin:0;font-size:20px;">🩸⚡ HajjBot v16.0 BLOOD-FIRST HYPER-OS · 80 CRATES × 60 BLOOD PKGS × 8 WASM × 160 MCP × 21 AGENTS</h1>
    <div class="sub">BLOOD-WA Trinity + Zero-Chromium Blood Browser v0.1.14 + hajjbot-bloodd :8767 + ADHAM v6.5 Native Multimodal (deepseek-v4.1-flash / muse-ember-1.1) · 1 Offer = 1 Message · 160 Native MCP Tools · Doctor-32</div>
  </div>
  <div><span id="sseBadge" class="badge">SSE CONNECTING...</span></div>
</header>
<div class="grid">
  <div class="card"><div class="k">Toplam Grup</div><div id="mTotal" class="v">—</div><div id="mSub1" class="sub">—</div></div>
  <div class="card"><div class="k">Eligible TR Havuzu</div><div id="mTr" class="v ok">—</div><div id="mSub2" class="sub">—</div></div>
  <div class="card"><div class="k">Katılım (Joined / Req)</div><div id="mJoin" class="v">—</div><div id="mSub3" class="sub">—</div></div>
  <div class="card"><div class="k">24s Already-Member Sızıntı</div><div id="mLeak" class="v">—</div><div id="mSub4" class="sub">Hedef &lt; %2.0</div></div>
  <div class="card"><div class="k">Guard / Cap / WA Sekme</div><div id="mGuard" class="v">—</div><div id="mSub5" class="sub">—</div></div>
</div>
<div class="two">
  <div class="card">
    <div class="k" style="margin-bottom:8px;">Tantivy BM25 + TR Trigram RRF Anlık Grup Arama (&lt;5ms)</div>
    <input id="q" placeholder="Umre, Medine, Kafile, Diyanet, Hatim..." oninput="runSearch()"/>
    <table><thead><tr><th>Grup</th><th>Durum</th><th>Dil</th><th>RRF</th></tr></thead><tbody id="searchBody"></tbody></table>
  </div>
  <div class="card">
    <div class="k" style="margin-bottom:8px;">En Yüksek Verimli TR Adaylar &amp; Aktif Alarmlar</div>
    <table><thead><tr><th>Aday</th><th>Skor</th><th>Kalkan</th></tr></thead><tbody id="candBody"></tbody></table>
  </div>
</div>
<script>
const es = new EventSource('/api/stream');
es.onopen = () => { document.getElementById('sseBadge').textContent = 'LIVE SSE · 2s'; };
es.onmessage = (e) => {
  const d = JSON.parse(e.data);
  const g = d.guard || {}; const f = d.funnel || {}; const cdp = d.cdp || {};
  document.getElementById('mTotal').textContent = g.total_groups ?? '—';
  document.getElementById('mSub1').textContent = `unchecked=${g.counts?.unchecked ?? 0} · pending=${g.counts?.pendingCheck ?? 0} · ${g.elapsed_ms ?? 0}ms`;
  document.getElementById('mTr').textContent = f.eligible_tr ?? 0;
  document.getElementById('mSub2').textContent = `non-TR=${f.eligible_non_tr ?? 0} · alarms=${d.active_alarms ?? 0}`;
  document.getElementById('mJoin').textContent = `${f.joined_total ?? 0} / ${f.requested_total ?? 0}`;
  document.getElementById('mSub3').textContent = `bugün=${g.used ?? 0}/${g.cap ?? 100} · already_member=${f.already_member_total ?? 0}`;
  const leak = f.already_member_leak_pct_24h ?? 0;
  const leakEl = document.getElementById('mLeak');
  leakEl.textContent = `${leak}%`;
  leakEl.className = 'v ' + (leak <= 2 ? 'ok' : leak <= 15 ? 'warn' : 'bad');
  document.getElementById('mGuard').textContent = g.paused ? 'PAUSED' : (g.can_attempt ? 'READY' : g.reason);
  document.getElementById('mSub5').textContent = `WA tabs=${(cdp.wa_tabs || []).length} · wait=${g.wait_seconds ?? 0}s`;
  const rows = (f.top_tr_candidates || []).map(c =>
    `<tr><td>${c.name || c.code_masked}</td><td>${c.priority_score}</td><td>${c.already_member_risk ? '⚠️' : '✅'}</td></tr>`
  ).join('');
  document.getElementById('candBody').innerHTML = rows || '<tr><td colspan="3">Kuyruk boş</td></tr>';
};
async function runSearch() {
  const q = document.getElementById('q').value.trim();
  if (!q) { document.getElementById('searchBody').innerHTML = ''; return; }
  const r = await fetch('/api/search?q=' + encodeURIComponent(q) + '&limit=10');
  const d = await r.json();
  document.getElementById('searchBody').innerHTML = (d.hits || []).map(h =>
    `<tr><td>${h.name || h.code}</td><td>${h.status}</td><td>${h.lang}</td><td>${h.rrf_score}</td></tr>`
  ).join('');
}
</script>
</body>
</html>"#;

#[derive(Deserialize)]
struct ValidateOgParams {
    code: String,
}

async fn api_validate_og(Query(q): Query<ValidateOgParams>) -> impl IntoResponse {
    let rep = hajjbot_smart_ingest::validate_single_code_og(&q.code).await;
    (StatusCode::OK, Json(rep))
}

#[derive(Deserialize)]
struct SearchParams {
    q: Option<String>,
    status: Option<String>,
    lang: Option<String>,
    limit: Option<usize>,
}

async fn index_html() -> Html<&'static str> {
    Html(COCKPIT_HTML)
}

async fn api_health(State(st): State<AppState>) -> impl IntoResponse {
    (
        StatusCode::OK,
        Json(json!({
            "ok": true,
            "engine": "hajjbotd",
            "version": ENGINE_VERSION,
            "codename": "IMMORTAL PHOENIX × SELF-EVOLVER × 3-STAGE UNIFIED BRAIN OS",
            "crates": 93,
            "blood_packages": 75,
            "wasm_oracles": 14,
            "mcp_tools": st.mcp.tool_definitions().as_array().map(|a| a.len()).unwrap_or(0),
            "pinned_agents": 21,
            "doctor_invariants": 32,
            "zero_flash_v175": true,
            "phoenix_boot_v180": true,
            "self_evolver_v185": true,
            "brain_sync_v190": true,
            "blood_first_v16": true,
            "bloodd_twin_url": "http://127.0.0.1:8767",
            "adham_agent_v55": true,
            "adham_agent_v4": true,
            "unified_kernel_v135": true,
            "zero_drift_wal_daemon": true,
            "opencode_sse_target": format!("{OPENCODE_BASE}/api/event"),
        })),
    )
}

async fn api_yield(State(st): State<AppState>) -> impl IntoResponse {
    match analyze_query_yield(&st.db, 20) {
        Ok(r) => (StatusCode::OK, Json(serde_json::to_value(r).unwrap_or_default())),
        Err(e) => (StatusCode::INTERNAL_SERVER_ERROR, Json(json!({"ok": false, "error": e.to_string()}))),
    }
}

async fn api_hygiene(State(st): State<AppState>) -> impl IntoResponse {
    let root = st.db.root.clone();
    match tokio::task::spawn_blocking(move || run_hygiene_sweep(&root, false)).await {
        Ok(Ok(r)) => (StatusCode::OK, Json(serde_json::to_value(r).unwrap_or_default())),
        Ok(Err(e)) => (StatusCode::INTERNAL_SERVER_ERROR, Json(json!({"ok": false, "error": e.to_string()}))),
        Err(e) => (StatusCode::INTERNAL_SERVER_ERROR, Json(json!({"ok": false, "error": e.to_string()}))),
    }
}

async fn api_warroom(State(st): State<AppState>) -> impl IntoResponse {
    match read_mcp_app_resource(&st.db.root, &st.db, "ui://hajjbot/warroom") {
        Ok(val) => {
            let html = val
                .pointer("/contents/0/text")
                .and_then(|v| v.as_str())
                .unwrap_or("<h3>War Room</h3>")
                .to_string();
            (StatusCode::OK, Html(html))
        }
        Err(e) => (StatusCode::INTERNAL_SERVER_ERROR, Html(format!("<pre>{e}</pre>"))),
    }
}

async fn api_status(State(st): State<AppState>) -> impl IntoResponse {
    match st.db.guard_snapshot(false) {
        Ok(g) => (StatusCode::OK, Json(serde_json::to_value(g).unwrap_or_default())),
        Err(e) => (StatusCode::INTERNAL_SERVER_ERROR, Json(json!({"ok": false, "error": e.to_string()}))),
    }
}

async fn api_funnel(State(st): State<AppState>) -> impl IntoResponse {
    match st.db.funnel_snapshot() {
        Ok(f) => (StatusCode::OK, Json(serde_json::to_value(f).unwrap_or_default())),
        Err(e) => (StatusCode::INTERNAL_SERVER_ERROR, Json(json!({"ok": false, "error": e.to_string()}))),
    }
}

async fn api_bi(State(st): State<AppState>) -> impl IntoResponse {
    match st.db.analytics_bi() {
        Ok(b) => (StatusCode::OK, Json(serde_json::to_value(b).unwrap_or_default())),
        Err(e) => (StatusCode::INTERNAL_SERVER_ERROR, Json(json!({"ok": false, "error": e.to_string()}))),
    }
}

async fn api_search(State(st): State<AppState>, Query(p): Query<SearchParams>) -> impl IntoResponse {
    let q = p.q.unwrap_or_default();
    let limit = p.limit.unwrap_or(15).min(50);
    let res = (|| -> Result<Value> {
        let conn = st.db.conn()?;
        let rows = st.db.load_all_groups(&conn)?;
        let idx = HybridSearchIndex::build_in_ram(&rows)?;
        let hits = idx.search_hybrid(&rows, &q, p.status.as_deref(), p.lang.as_deref(), limit)?;
        Ok(json!({ "ok": true, "engine": "rust-v3-tantivy-rrf", "query": q, "count": hits.len(), "hits": hits }))
    })();
    match res {
        Ok(v) => (StatusCode::OK, Json(v)),
        Err(e) => (StatusCode::INTERNAL_SERVER_ERROR, Json(json!({"ok": false, "error": e.to_string()}))),
    }
}

async fn api_win() -> impl IntoResponse {
    Json(serde_json::to_value(audit_layout()).unwrap_or_default())
}

async fn api_cdp() -> impl IntoResponse {
    match inspect_wa_tabs() {
        Ok(r) => (StatusCode::OK, Json(serde_json::to_value(r).unwrap_or_default())),
        Err(e) => (StatusCode::OK, Json(json!({"ok": false, "error": e.to_string()}))),
    }
}

async fn api_discover_dryrun(State(st): State<AppState>) -> impl IntoResponse {
    match run_tr_discovery(&st.db, false, 15).await {
        Ok(r) => (StatusCode::OK, Json(serde_json::to_value(r).unwrap_or_default())),
        Err(e) => (StatusCode::INTERNAL_SERVER_ERROR, Json(json!({"ok": false, "error": e.to_string()}))),
    }
}

async fn api_mesh(State(st): State<AppState>) -> impl IntoResponse {
    match probe_fleet_mesh(&st.db.root, true).await {
        Ok(r) => (StatusCode::OK, Json(serde_json::to_value(r).unwrap_or_default())),
        Err(e) => (StatusCode::INTERNAL_SERVER_ERROR, Json(json!({"ok": false, "error": e.to_string()}))),
    }
}

async fn api_vec_graph(State(st): State<AppState>) -> impl IntoResponse {
    match st.mcp.call_tool("hajjbot_vec_graph", &json!({})) {
        Ok(v) => (StatusCode::OK, Json(v)),
        Err(e) => (StatusCode::INTERNAL_SERVER_ERROR, Json(json!({"ok": false, "error": e.to_string()}))),
    }
}

async fn api_bandit(State(st): State<AppState>) -> impl IntoResponse {
    match st.mcp.call_tool("hajjbot_bandit_status", &json!({})) {
        Ok(v) => (StatusCode::OK, Json(v)),
        Err(e) => (StatusCode::INTERNAL_SERVER_ERROR, Json(json!({"ok": false, "error": e.to_string()}))),
    }
}

async fn api_security_chain(State(st): State<AppState>) -> impl IntoResponse {
    match EventLedger::open(&st.db.root).map(|l| l.verify_chain()) {
        Ok(r) => (StatusCode::OK, Json(serde_json::to_value(r).unwrap_or_default())),
        Err(e) => (StatusCode::INTERNAL_SERVER_ERROR, Json(json!({"ok": false, "error": e.to_string()}))),
    }
}

async fn api_forge(State(st): State<AppState>) -> impl IntoResponse {
    match st.mcp.call_tool("hajjbot_forge_audit", &json!({ "run_tests": false })) {
        Ok(v) => (StatusCode::OK, Json(v)),
        Err(e) => (StatusCode::INTERNAL_SERVER_ERROR, Json(json!({"ok": false, "error": e.to_string()}))),
    }
}

const COMMANDER_HUD_HTML: &str = r#"<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>KOMUTAN #l0tN2U · SOVEREIGN v5.0 Canlı Savaş Odası</title>
<style>
  :root { --bg:#060a12; --card:#0f172a; --b:#1e293b; --cy:#22d3ee; --ok:#34d399; --wn:#fbbf24; --bd:#f87171; --tx:#f8fafc; --mt:#94a3b8; }
  * { box-sizing:border-box; font-family:system-ui,-apple-system,Segoe UI,sans-serif; }
  body { margin:0; background:radial-gradient(circle at top,#111c33,#060a12 65%); color:var(--tx); padding:18px; }
  header { display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:10px; border-bottom:1px solid var(--b); padding-bottom:12px; margin-bottom:16px; }
  .pill { padding:4px 10px; border-radius:999px; font-size:12px; font-weight:700; border:1px solid #22d3ee55; background:#0ea5e922; color:var(--cy); }
  .bar { display:flex; flex-wrap:wrap; gap:8px; margin-bottom:16px; }
  button { cursor:pointer; min-height:48px; padding:10px 16px; border-radius:10px; border:1px solid var(--b); background:#172554; color:#fff; font-weight:600; font-size:14px; }
  button:hover { border-color:var(--cy); background:#1e3a8a; }
  bdi { unicode-bidi: isolate; }
  .grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(190px,1fr)); gap:12px; margin-bottom:16px; }
  .card { background:rgba(15,23,42,.92); border:1px solid var(--b); border-radius:14px; padding:14px; }
  .k { font-size:11px; color:var(--mt); text-transform:uppercase; letter-spacing:.06em; }
  .v { font-size:24px; font-weight:800; margin-top:4px; }
  .two { display:grid; grid-template-columns:1.35fr 1fr; gap:14px; }
  @media (max-width:960px){ .two{ grid-template-columns:1fr; } }
  .agents { display:grid; grid-template-columns:repeat(auto-fill,minmax(210px,1fr)); gap:10px; }
  .ag { padding:10px; border-radius:10px; border:1px solid var(--b); background:#0b1220; font-size:12px; }
  .dot { display:inline-block; width:9px; height:9px; border-radius:50%; margin-right:6px; }
  .IDLE { background:var(--ok); } .BUSY { background:var(--wn); } .STALLED,.ERROR { background:var(--bd); } .COMPACTING { background:var(--cy); }
  .ntf { padding:8px 10px; border-left:3px solid var(--cy); background:#0b1220; border-radius:6px; margin-bottom:8px; font-size:12px; }
  .ntf.P0_CRITICAL { border-color:var(--bd); }
</style>
</head>
<body>
<header>
  <div><strong style="font-size:18px">🎯 KOMUTAN #l0tN2U · SOVEREIGN v5.0 Savaş Odası</strong></div>
  <div><span class="pill" id="ver">v5.0.0</span> <span class="pill" id="pulse">CANLI SSE</span></div>
</header>
<div class="bar">
  <button onclick="runMacro('komutan-ozet')">📊 Anlık Özet</button>
  <button onclick="runMacro('filo-tam-gaz')">🚀 Filoyu Başlat</button>
  <button onclick="runMacro('filo-durdur')">🛑 Filoyu Durdur</button>
  <button onclick="runMacro('turbo-kesif')">🔥 Turbo Keşif</button>
  <button onclick="runMacro('ekran-duzenle')">🖥️ Ekran Düzenle</button>
  <button onclick="runMacro('acil-sifirla')">🚑 Oto-Kurtar</button>
</div>
<div class="grid">
  <div class="card"><div class="k">Aktif Otomasyon</div><div class="v" id="aut">-</div></div>
  <div class="card"><div class="k">Toplam / Katılım</div><div class="v" id="grp">-</div></div>
  <div class="card"><div class="k">Ajanlar (Meşgul / Takılı)</div><div class="v" id="ags">-</div></div>
  <div class="card"><div class="k">Servisler (5 Port) & RAM</div><div class="v" id="vit">-</div></div>
</div>
<div class="two">
  <div class="card">
    <div class="k" style="margin-bottom:10px">Canlı Ajan Topolojisi (31+ Ajan X-Ray)</div>
    <div class="agents" id="agentGrid">Yükleniyor...</div>
  </div>
  <div class="card">
    <div class="k" style="margin-bottom:10px">Anlık PULSE-PUSH Bildirim Akışı & Görev DAG</div>
    <div id="notifList">Bekleniyor...</div>
  </div>
</div>
<pre id="macroOut" style="margin-top:14px;background:#0b1220;padding:12px;border-radius:10px;border:1px solid var(--b);font-size:12px;max-height:220px;overflow:auto;display:none"></pre>
<script>
const es = new EventSource('/api/commander/stream');
es.onmessage = (ev) => {
  const d = JSON.parse(ev.data);
  document.getElementById('ver').textContent = 'v' + (d.version || '5.0.0');
  const fl = d.fleet || {};
  const g = d.guard || {};
  const vit = d.vitals || {};
  document.getElementById('aut').textContent = (fl.automations_active||0) + ' aktif / ' + (fl.automations_failing||0) + ' hata';
  document.getElementById('grp').textContent = (g.total_groups||0) + ' · ' + ((g.counts&&g.counts.joinedChat)||0) + ' açık / ' + ((g.counts&&g.counts.requested)||0) + ' istek';
  document.getElementById('ags').textContent = (fl.agents_total||0) + ' (' + (fl.agents_busy||0) + ' meşgul / ' + (fl.agents_stalled||0) + ' takılı)';
  const up = (vit.daemons||[]).filter(x=>x.alive).length;
  document.getElementById('vit').textContent = up + '/5 UP · RAM %' + (vit.memory_load_pct||0);
  const grid = document.getElementById('agentGrid');
  grid.innerHTML = (fl.agents||[]).slice(0,24).map(a =>
    `<div class="ag"><div><span class="dot ${a.state}"></span><strong>${a.role}</strong> #${a.short_id}</div>` +
    `<div style="color:#94a3b8;margin-top:4px">${a.state} · stall=${a.stall_score} · ${Math.round((a.tokens_total||0)/1000)}K tok</div></div>`
  ).join('');
  const nl = document.getElementById('notifList');
  const items = (d.notifications||[]).slice().reverse();
  nl.innerHTML = items.length ? items.map(n => `<div class="ntf ${n.priority}"><div>${n.summary}</div><div style="color:#64748b;margin-top:2px">${n.ts}</div></div>`).join('') : '<div style="color:#64748b">Henüz yeni kesinti yok — tüm filo normal.</div>';
};
async function runMacro(name) {
  const tok = localStorage.getItem('hajjbot_token') || '';
  const r = await fetch('/api/commander/macro', { method:'POST', headers:{'Content-Type':'application/json','X-HajjBot-Token':tok}, body: JSON.stringify({name}) });
  const j = await r.json();
  const el = document.getElementById('macroOut');
  el.style.display = 'block';
  el.textContent = JSON.stringify(j, null, 2);
}
</script>
</body>
</html>"#;

async fn commander_hud_html() -> Html<&'static str> {
    Html(COMMANDER_HUD_HTML)
}

async fn api_commander_live(State(st): State<AppState>) -> impl IntoResponse {
    match fleet_live(&st.db.root) {
        Ok(v) => (StatusCode::OK, Json(serde_json::to_value(v).unwrap_or_default())),
        Err(e) => (StatusCode::INTERNAL_SERVER_ERROR, Json(json!({"ok": false, "error": e.to_string()}))),
    }
}

async fn api_commander_notifications(State(st): State<AppState>) -> impl IntoResponse {
    let items = read_notifications(&st.db.root, 30, false);
    (StatusCode::OK, Json(json!({ "ok": true, "count": items.len(), "items": items })))
}

async fn api_commander_missions(State(st): State<AppState>) -> impl IntoResponse {
    match list_missions(&st.db.root, 15) {
        Ok(list) => (StatusCode::OK, Json(json!({ "ok": true, "count": list.len(), "missions": list }))),
        Err(e) => (StatusCode::INTERNAL_SERVER_ERROR, Json(json!({"ok": false, "error": e.to_string()}))),
    }
}

async fn api_commander_vitals() -> impl IntoResponse {
    (StatusCode::OK, Json(serde_json::to_value(os_system_vitals()).unwrap_or_default()))
}

async fn api_commander_macro(
    State(st): State<AppState>,
    headers: HeaderMap,
    Json(body): Json<Value>,
) -> impl IntoResponse {
    let name = body.get("name").and_then(|v| v.as_str()).unwrap_or("");
    let is_ro = matches!(name, "komutan-ozet" | "ozet" | "makine-durum" | "ajan-bak");
    if !is_ro && !check_token(&st, &headers) {
        return (
            StatusCode::UNAUTHORIZED,
            Json(json!({"ok": false, "error": "X-HajjBot-Token required for mutating macro"})),
        );
    }
    let arg = body.get("arg").and_then(|v| v.as_str());
    let extra = body.get("extra").and_then(|v| v.as_str());
    match execute_macro(&st.db.root, name, arg, extra) {
        Ok(v) => (StatusCode::OK, Json(v)),
        Err(e) => (StatusCode::BAD_REQUEST, Json(json!({"ok": false, "error": e.to_string()}))),
    }
}

async fn api_commander_stream(
    State(st): State<AppState>,
) -> Sse<impl Stream<Item = Result<Event, Infallible>>> {
    let interval = tokio::time::interval(Duration::from_secs(2));
    let stream = IntervalStream::new(interval).map(move |_| {
        let guard = st.db.guard_snapshot(false).ok();
        let fleet = fleet_live(&st.db.root).ok();
        let vitals = os_system_vitals();
        let notifications = read_notifications(&st.db.root, 12, false);
        let missions = list_missions(&st.db.root, 5).unwrap_or_default();
        let payload = json!({
            "version": ENGINE_VERSION,
            "guard": guard,
            "fleet": fleet,
            "vitals": vitals,
            "notifications": notifications,
            "missions": missions,
        });
        Ok(Event::default().data(payload.to_string()))
    });
    Sse::new(stream).keep_alive(KeepAlive::default())
}

async fn api_stream(
    State(st): State<AppState>,
) -> Sse<impl Stream<Item = Result<Event, Infallible>>> {
    let interval = tokio::time::interval(Duration::from_secs(2));
    let stream = IntervalStream::new(interval).map(move |_| {
        let guard = st.db.guard_snapshot(false).ok();
        let funnel = st.db.funnel_snapshot().ok();
        let lease = tab_lease_status(&st.db).ok();
        let bus = bus_tail(&st.db, 5).ok();
        let cdp = inspect_wa_tabs().ok();
        let active_alarms = bus
            .as_ref()
            .and_then(|b| b.get("active_alarms_count"))
            .and_then(|v| v.as_u64())
            .unwrap_or(0);
        let payload = json!({
            "version": ENGINE_VERSION,
            "guard": guard,
            "funnel": funnel,
            "tab_lease": lease,
            "cdp": cdp,
            "active_alarms": active_alarms,
        });
        Ok(Event::default().data(payload.to_string()))
    });
    Sse::new(stream).keep_alive(KeepAlive::default())
}

async fn api_mcp(
    State(st): State<AppState>,
    headers: HeaderMap,
    Json(req): Json<Value>,
) -> impl IntoResponse {
    let method = req.get("method").and_then(|v| v.as_str()).unwrap_or("");
    let is_mutation = method == "tools/call"
        && req
            .pointer("/params/name")
            .and_then(|v| v.as_str())
            .is_some_and(|n| n == "hajjbot_bus");
    if is_mutation && !check_token(&st, &headers) {
        return (
            StatusCode::UNAUTHORIZED,
            Json(json!({"ok": false, "error": "X-HajjBot-Token required"})),
        );
    }
    match st.mcp.handle_rpc(&req) {
        Some(resp) => (StatusCode::OK, Json(resp)),
        None => (StatusCode::ACCEPTED, Json(json!({"ok": true}))),
    }
}

#[tokio::main]
async fn main() -> Result<()> {
    let args = Args::parse();
    let db = Arc::new(HajjDb::open_root(&args.root)?);
    // K-100 + v13.5 UNIFIED-OS: Install SQLite WAL triggers on BOTH hajjbot.sqlite3 AND adham_offers.sqlite3!
    if let Err(e) = db.ensure_zero_drift_triggers() {
        eprintln!("warn: ensure_zero_drift_triggers failed: {e}");
    }
    if let Ok(amem) = hajjbot_adham_memory::AdhamMemory::open_default() {
        if let Err(e) = hajjbot_unified_storage::ensure_adham_wal_triggers(&amem) {
            eprintln!("warn: ensure_adham_wal_triggers failed: {e}");
        }
    }
    let _ = db.sync_link_registry_csv_if_needed(false);
    let wal_db = db.clone();
    tokio::spawn(async move {
        let mut tick = tokio::time::interval(Duration::from_secs(3));
        loop {
            tick.tick().await;
            let d = wal_db.clone();
            let _ = tokio::task::spawn_blocking(move || d.sync_link_registry_csv_if_needed(false)).await;
        }
    });
    let mcp = Arc::new(McpServer::new(args.root.clone())?);
    let token = fs::read_to_string(args.root.join("data").join("web.token"))
        .ok()
        .map(|s| s.trim().to_string());

    let state = AppState { db, mcp, token };
    // YAZILIM #1 Background 24/7 PULSE-PUSH Daemon Watcher inside hajjbotd!
    let pulse_root = args.root.clone();
    tokio::spawn(async move {
        let mut tick = tokio::time::interval(Duration::from_secs(20));
        loop {
            tick.tick().await;
            let r = pulse_root.clone();
            let _ = tokio::task::spawn_blocking(move || poll_once(&r, true)).await;
        }
    });
    // v6.0 OpenCode Native #1: Live `GET /api/event` SSE Subscriber (<50ms event-driven wake!)
    let sse_root = args.root.clone();
    tokio::spawn(async move {
        hajjbot_opencode_sse::watch_sse_loop(move |_ev| {
            let r = sse_root.clone();
            let _ = std::thread::spawn(move || {
                let _ = poll_once(&r, true);
            });
        })
        .await;
    });

    let app = Router::new()
        .route("/", get(index_html))
        .route("/health", get(api_health))
        .route("/api/health", get(api_health))
        .route("/commander", get(commander_hud_html))
        .route("/warroom", get(api_warroom))
        .route("/api/status", get(api_status))
        .route("/api/funnel", get(api_funnel))
        .route("/api/bi", get(api_bi))
        .route("/api/yield", get(api_yield))
        .route("/api/hygiene", get(api_hygiene))
        .route("/api/search", get(api_search))
        .route("/api/win", get(api_win))
        .route("/api/cdp", get(api_cdp))
        .route("/api/discover", get(api_discover_dryrun))
        .route("/api/mesh", get(api_mesh))
        .route("/api/vec/graph", get(api_vec_graph))
        .route("/api/bandit", get(api_bandit))
        .route("/api/security/chain", get(api_security_chain))
        .route("/api/forge", get(api_forge))
        .route("/api/validate_og", get(api_validate_og))
        .route("/api/stream", get(api_stream))
        .route("/api/commander/live", get(api_commander_live))
        .route("/api/commander/notifications", get(api_commander_notifications))
        .route("/api/commander/missions", get(api_commander_missions))
        .route("/api/commander/vitals", get(api_commander_vitals))
        .route("/api/commander/macro", post(api_commander_macro))
        .route("/api/commander/stream", get(api_commander_stream))
        .route("/mcp", post(api_mcp))
        .with_state(state);

    let addr: SocketAddr = format!("{}:{}", args.host, args.port).parse()?;
    eprintln!("hajjbotd v{ENGINE_VERSION} listening on http://{addr} (Cockpit + /commander War Room + PULSE-PUSH 24/7 + MCP /mcp)");
    let listener = tokio::net::TcpListener::bind(addr).await?;
    axum::serve(listener, app).await?;
    Ok(())
}
