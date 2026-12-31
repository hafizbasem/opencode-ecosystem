//! Crate #91 (v19.0.0): Deterministic Live-Sync Prompt Compiler for All 21 OpenCode Agents.
use anyhow::Result;
use hajjbot_brain_sync::load_or_init_brain;
use serde_json::{Value, json};
use std::fs;
use std::path::Path;

pub const START_MARK: &str = "<!-- UNIFIED-BRAIN-LIVE-SYNC:START -->";
pub const END_MARK: &str = "<!-- UNIFIED-BRAIN-LIVE-SYNC:END -->";

pub fn compile_all_21_agent_prompts(root: &Path) -> Result<Value> {
    let st = load_or_init_brain(root);
    let block = format!(
        "{START_MARK}\n## [UNIFIED-BRAIN-LIVE-SYNC · EPOCH #{} · v{}]\n\
- **Tek Beyin Kökü:** `data/UNIFIED_BRAIN_STATE.json` (Merkle: `{}`)\n\
- **Son Altyapı Güncellemesi:** {}\n\
- **Aktif Servisler:** `hajjbotd :8766` (93 Rust · 75 Blood · 14 WASM · 190 MCP) · `Blood Live Deck & 9-Profil Hesap Kasası :8767` · `WebPanel :8765` · `SearXNG :8888` · `Phoenix Cold-Boot` (`bin\\hajjbot-phoenix.exe`)\n\
- **Zorunlu 3-Aşamalı Sync:** Yeni `brain_epoch` gördüğünde `brain_sync_ack(sync_id, agent, understood_summary)` çağırarak anladığını onayla; saha bulgularını `brain_sync_report_to_ag` ile Antigravity'ye ilet.\n\
- **YASAKLI ESKİ BETİKLER (ASLA ÇAĞIRMA):** `browse-doctor.ps1`, `hajjbot-supervisor.ps1`, `comptia_bridge_*`, `qa-v4..v115.ps1`, `run-web-panel.ps1`.\n\
{END_MARK}",
        st.brain_epoch,
        st.version,
        &st.merkle_root[..16.min(st.merkle_root.len())],
        st.last_antigravity_action,
    );

    let agents_dir = root.join(".opencode").join("agents");
    let mut updated = Vec::new();
    if let Ok(rd) = fs::read_dir(&agents_dir) {
        for e in rd.flatten() {
            let p = e.path();
            if p.extension().and_then(|x| x.to_str()) != Some("md") { continue; }
            let raw = fs::read_to_string(&p).unwrap_or_default();
            let new_text = if let (Some(s), Some(end)) = (raw.find(START_MARK), raw.find(END_MARK)) {
                let tail = &raw[end + END_MARK.len()..];
                format!("{}{}{}", &raw[..s], block, tail)
            } else {
                format!("{}\n\n{}\n", raw.trim_end(), block)
            };
            fs::write(&p, new_text)?;
            if let Some(stem) = p.file_stem().and_then(|x| x.to_str()) {
                updated.push(stem.to_string());
            }
        }
    }
    updated.sort();
    Ok(json!({
        "ok": true,
        "brain_epoch": st.brain_epoch,
        "compiled_agents": updated.len(),
        "agents": updated,
    }))
}
