//! HajjBot SOVEREIGN COMMANDER v5.0 — YAZILIM #6: `hajjbot-omni-bridge`
//!
//! 12 One-Click / One-Word Sovereign Macros, Atomic Fleet Start/Stop (Solves K-05),
//! Live Policy Store (Solves K-02), Chrome Passive Control, & Tailscale XBASEMX Signed RPC.

use anyhow::{Result, anyhow};
use chrono::Utc;
use hajjbot_cdp::inspect_wa_tabs;
use hajjbot_db::HajjDb;
use hajjbot_events::{EventLedger, FleetEventKind};
use hajjbot_mission_dag::{evaluate_auto_unstick, list_missions};
use hajjbot_nexus::{MeshProbeReport, sign_offload_payload};
use hajjbot_pulse_push::read_notifications;
use hajjbot_sovereign_os::{capture_screen_som, os_system_vitals, os_window_choreograph};
use hajjbot_xray::{agent_control, agent_peek, agent_steer, fanout_barrier, fleet_live};
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::fs;
use std::path::{Path, PathBuf};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CommanderPolicy {
    pub quota_mode: String,
    pub go_weekly_ceiling_pct: u32,
    pub go_5h_hard_cap_pct: u32,
    pub tr_only: bool,
    pub daily_cap: i64,
    pub min_interval_sec: i64,
    pub active_topics: Vec<String>,
    pub updated_at: String,
}

impl Default for CommanderPolicy {
    fn default() -> Self {
        Self {
            quota_mode: "dengeli".to_string(),
            go_weekly_ceiling_pct: 96,
            go_5h_hard_cap_pct: 95,
            tr_only: true,
            daily_cap: 100,
            min_interval_sec: 300,
            active_topics: vec!["hac-umre".into(), "islami-tr".into()],
            updated_at: Utc::now().to_rfc3339(),
        }
    }
}

pub fn policy_file(root: &Path) -> PathBuf {
    root.join("data").join("commander_policy.json")
}

pub fn load_commander_policy(root: &Path) -> CommanderPolicy {
    fs::read_to_string(policy_file(root))
        .ok()
        .and_then(|s| serde_json::from_str(&s).ok())
        .unwrap_or_default()
}

pub fn update_commander_policy(root: &Path, patch: &Value) -> Result<CommanderPolicy> {
    let mut pol = load_commander_policy(root);
    if let Some(m) = patch.get("quota_mode").and_then(|v| v.as_str()) {
        match m.to_lowercase().as_str() {
            "ekonomi" => {
                pol.quota_mode = "ekonomi".into();
                pol.go_weekly_ceiling_pct = 70;
            }
            "dengeli" => {
                pol.quota_mode = "dengeli".into();
                pol.go_weekly_ceiling_pct = 96;
            }
            "turbo" => {
                pol.quota_mode = "turbo".into();
                pol.go_weekly_ceiling_pct = 97;
            }
            other => return Err(anyhow!("Gecersiz quota_mode: {} (ekonomi|dengeli|turbo)", other)),
        }
    }
    if let Some(v) = patch.get("tr_only").and_then(|v| v.as_bool()) {
        pol.tr_only = v;
    }
    if let Some(v) = patch.get("daily_cap").and_then(|v| v.as_i64()) {
        pol.daily_cap = v.clamp(1, 100);
    }
    if let Some(v) = patch.get("min_interval_sec").and_then(|v| v.as_i64()) {
        pol.min_interval_sec = v.clamp(300, 3600);
    }
    if let Some(arr) = patch.get("active_topics").and_then(|v| v.as_array()) {
        pol.active_topics = arr.iter().filter_map(|x| x.as_str().map(|s| s.to_string())).collect();
    }
    pol.updated_at = Utc::now().to_rfc3339();
    let p = policy_file(root);
    if let Some(parent) = p.parent() {
        fs::create_dir_all(parent)?;
    }
    fs::write(&p, serde_json::to_string_pretty(&pol)?)?;
    if let Ok(ledger) = EventLedger::open(root) {
        let _ = ledger.emit(
            FleetEventKind::PluginIntervention,
            "KOMUTAN_POLICY",
            serde_json::to_value(&pol).unwrap_or_default(),
        );
    }
    Ok(pol)
}

pub fn set_db_paused(root: &Path, paused: bool) -> Result<()> {
    let db = HajjDb::open_root(root)?;
    let conn = db.conn()?;
    let val = if paused { "1" } else { "0" };
    conn.execute(
        "INSERT INTO meta(key, value) VALUES('paused', ?1) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        [val],
    )?;
    if !paused {
        let stop_f = root.join("STOP-COORDINATOR.txt");
        if stop_f.exists() {
            let _ = fs::remove_file(&stop_f);
        }
    }
    Ok(())
}

pub fn chrome_control_overview() -> Value {
    let wa = inspect_wa_tabs().ok();
    json!({
        "ok": true,
        "permanent_wa_tab_law": "ENFORCED (0 new WA tabs, 0 WA reload/navigate)",
        "wa_inspection": wa,
    })
}

pub fn read_cached_mesh(root: &Path) -> Value {
    let p = root.join("logs").join("runtime").join("machines_fleet_runtime.json");
    if let Ok(raw) = fs::read_to_string(&p)
        && let Ok(rep) = serde_json::from_str::<MeshProbeReport>(&raw)
    {
        return serde_json::to_value(rep).unwrap_or_default();
    }
    json!({
        "ok": true,
        "cached": false,
        "note": "Run `hj mesh` to refresh live Tailscale probe",
        "nodes": [
            { "id": "BASEMASKA", "hostname": "BASEMASKA", "role": "primary", "online": true },
            { "id": "XBASEMX", "hostname": "XBASEMX", "role": "offload_worker", "tailscale_ip": "100.x.x.x" },
            { "id": "IPHONE173", "hostname": "IPHONE173", "role": "mobile_client", "tailscale_ip": "100.x.x.x" }
        ]
    })
}

pub fn prepare_remote_exec(root: &Path, machine: &str, job_name: &str, payload: &Value) -> Result<Value> {
    let m = machine.trim().to_uppercase();
    if m != "XBASEMX" && m != "BASEMASKA" {
        return Err(anyhow!("Yetkisiz hedef makine: {} (yalniz BASEMASKA|XBASEMX)", m));
    }
    let mesh = read_cached_mesh(root);
    let node = mesh
        .get("nodes")
        .and_then(|v| v.as_array())
        .and_then(|arr| {
            arr.iter().find(|n| {
                n.get("id").and_then(|x| x.as_str()).unwrap_or("").eq_ignore_ascii_case(&m)
                    || n.get("hostname").and_then(|x| x.as_str()).unwrap_or("").eq_ignore_ascii_case(&m)
            })
        })
        .cloned();
    let body = json!({
        "machine": m,
        "job": job_name,
        "payload": payload,
        "ts": Utc::now().to_rfc3339(),
    });
    let secret = std::env::var("HAJJBOT_MESH_SECRET").unwrap_or_else(|_| "hajjbot-sovereign-v5-mesh".to_string());
    let body_str = serde_json::to_string(&body)?;
    let sig = sign_offload_payload(secret.as_bytes(), body_str.as_bytes());
    Ok(json!({
        "ok": true,
        "machine": m,
        "node_health": node,
        "hmac_sha256": sig,
        "envelope": body,
    }))
}

pub fn execute_macro(root: &Path, macro_name: &str, arg: Option<&str>, extra: Option<&str>) -> Result<Value> {
    let m = macro_name.trim().trim_start_matches('/').to_lowercase();
    match m.as_str() {
        "komutan-ozet" | "ozet" => {
            let db = HajjDb::open_root(root)?;
            let guard = db.guard_snapshot(false)?;
            let funnel = db.funnel_snapshot()?;
            let live = fleet_live(root)?;
            let vitals = os_system_vitals();
            let pol = load_commander_policy(root);
            let unread = read_notifications(root, 15, true);
            let missions = list_missions(root, 5).unwrap_or_default();
            Ok(json!({
                "ok": true,
                "macro": "komutan-ozet",
                "guard": guard,
                "funnel": funnel,
                "fleet_summary": {
                    "agents_total": live.agents_total,
                    "agents_busy": live.agents_busy,
                    "agents_stalled": live.agents_stalled,
                    "automations_active": live.automations_active,
                    "automations_paused": live.automations_paused,
                    "automations_failing": live.automations_failing,
                },
                "daemons_all_up": vitals.all_daemons_up,
                "daemons": vitals.daemons,
                "ram_pct": vitals.memory_load_pct,
                "policy": pol,
                "unread_notifications": unread.len(),
                "recent_unread": unread,
                "active_missions": missions.len(),
            }))
        }
        "filo-tam-gaz" | "baslat" => {
            set_db_paused(root, false)?;
            let live = fleet_live(root)?;
            let mut resumed = Vec::new();
            for au in &live.automations {
                if au.status == "paused" {
                    let ok = agent_control(root, &au.id, "resume").is_ok();
                    resumed.push(json!({ "id": au.id, "name": au.name, "resumed": ok }));
                }
            }
            let vitals = os_system_vitals();
            Ok(json!({
                "ok": true,
                "macro": "filo-tam-gaz",
                "paused": false,
                "stop_cleared": true,
                "resumed_automations": resumed,
                "automations_active_before": live.automations_active,
                "daemons_all_up": vitals.all_daemons_up,
            }))
        }
        "filo-durdur" | "durdur" => {
            set_db_paused(root, true)?;
            let live = fleet_live(root)?;
            Ok(json!({
                "ok": true,
                "macro": "filo-durdur",
                "paused": true,
                "note": "DB paused=true set atomically; active workers will halt at next gate without killing tabs.",
                "automations_seen": live.automations.len(),
            }))
        }
        "ajan-bak" => {
            let t = arg.ok_or_else(|| anyhow!("ajan-bak icin hedef ajan adi gerekli"))?;
            Ok(serde_json::to_value(agent_peek(root, t, 10)?)?)
        }
        "ajan-kurtar" => {
            let t = arg.ok_or_else(|| anyhow!("ajan-kurtar icin hedef ajan adi gerekli"))?;
            agent_control(root, t, "unstick")
        }
        "ajan-yonlendir" => {
            let t = arg.ok_or_else(|| anyhow!("ajan-yonlendir icin hedef ajan adi gerekli"))?;
            let msg = extra.ok_or_else(|| anyhow!("ajan-yonlendir icin talimat metni gerekli"))?;
            agent_steer(root, t, msg, "steer", "KOMUTAN_MACRO")
        }
        "turbo-kesif" => {
            let targets = vec![
                "SOSYAL-META".to_string(),
                "DİZİN-RS".to_string(),
                "ARŞİV-RS".to_string(),
                "DOĞRULAMA".to_string(),
            ];
            let mission = arg.unwrap_or("Paralel TR İslami/Umre/Hac yüksek verimli grup keşfi & doğrulama");
            Ok(serde_json::to_value(fanout_barrier(root, &targets, mission, 600, "queue")?)?)
        }
        "ekran-duzenle" => os_window_choreograph("ops_split"),
        "canli-ekran" => Ok(serde_json::to_value(capture_screen_som(root, arg, true)?)?),
        "makine-durum" => {
            let mesh = read_cached_mesh(root);
            let vitals = os_system_vitals();
            Ok(json!({ "ok": true, "macro": "makine-durum", "mesh": mesh, "vitals": vitals }))
        }
        "kota-modu" => {
            let mode = arg.unwrap_or("dengeli");
            let pol = update_commander_policy(root, &json!({ "quota_mode": mode }))?;
            Ok(json!({ "ok": true, "macro": "kota-modu", "policy": pol }))
        }
        "acil-sifirla" => {
            let unstick = evaluate_auto_unstick(root, false)?;
            let vitals = os_system_vitals();
            let wa = inspect_wa_tabs().ok();
            Ok(json!({
                "ok": true,
                "macro": "acil-sifirla",
                "auto_unstick_audit": unstick,
                "daemons": vitals.daemons,
                "wa_passive_check": wa,
            }))
        }
        _ => Err(anyhow!(
            "Bilinmeyen makro '{}'. 12 gecerli makro: filo-tam-gaz|filo-durdur|komutan-ozet|ajan-bak|ajan-kurtar|ajan-yonlendir|turbo-kesif|ekran-duzenle|canli-ekran|makine-durum|kota-modu|acil-sifirla",
            macro_name
        )),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn policy_updates_quota_modes_cleanly() {
        let tmp = std::env::temp_dir().join("hajjbot_pol_test_v5");
        let _ = fs::create_dir_all(&tmp);
        let p = update_commander_policy(&tmp, &json!({ "quota_mode": "turbo", "tr_only": true })).unwrap();
        assert_eq!(p.quota_mode, "turbo");
        assert_eq!(p.go_weekly_ceiling_pct, 97);
        let p2 = update_commander_policy(&tmp, &json!({ "quota_mode": "ekonomi" })).unwrap();
        assert_eq!(p2.go_weekly_ceiling_pct, 70);
        let _ = fs::remove_dir_all(&tmp);
    }
}
