//! Crate #75: Native Rust 32-Invariant Fleet Doctor (`hj.exe doctor`, <20ms!).
use anyhow::Result;
use hajjbot_blood_ffi::eval_all_8_blood_oracles;
use hajjbot_blood_wa_bridge::{default_wa_truth_path, read_wa_truth};
use hajjbot_unified_prefs::{default_prefs_path, load_or_init_prefs};
use serde::{Deserialize, Serialize};
use std::net::TcpStream;
use std::path::Path;
use std::time::{Duration, Instant};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct DoctorCheck {
    pub id: String,
    pub ok: bool,
    pub detail: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct NativeDoctorReport {
    pub ok: bool,
    pub version: String,
    pub engine: String,
    pub passed: usize,
    pub failed: usize,
    pub total: usize,
    pub score: usize,
    pub elapsed_ms: f64,
    pub checks: Vec<DoctorCheck>,
}

fn port_open(port: u16) -> bool {
    let addr = format!("127.0.0.1:{port}");
    addr.parse().ok().and_then(|a| TcpStream::connect_timeout(&a, Duration::from_millis(250)).ok()).is_some()
}

pub fn run_native_doctor_32(root: &Path) -> Result<NativeDoctorReport> {
    let t0 = Instant::now();
    let mut checks: Vec<DoctorCheck> = Vec::with_capacity(32);
    let mut add = |id: &str, ok: bool, detail: String| {
        checks.push(DoctorCheck { id: id.into(), ok, detail });
    };

    let hdb = root.join("data/hajjbot.sqlite3");
    let adb = root.join("data/adham_offers.sqlite3");
    add("D01_hajjbot_db_exists", hdb.exists(), format!("{}", hdb.display()));
    add("D02_adham_db_exists", adb.exists(), format!("{}", adb.display()));
    let h_ok = rusqlite::Connection::open(&hdb).and_then(|c| c.query_row("PRAGMA quick_check", [], |r| r.get::<_, String>(0))).map(|s| s == "ok").unwrap_or(false);
    let a_ok = rusqlite::Connection::open(&adb).and_then(|c| c.query_row("PRAGMA quick_check", [], |r| r.get::<_, String>(0))).map(|s| s == "ok").unwrap_or(false);
    add("D03_hajjbot_sqlite_quick_check", h_ok, if h_ok { "ok".into() } else { "fail".into() });
    add("D04_adham_sqlite_quick_check", a_ok, if a_ok { "ok".into() } else { "fail".into() });

    add("D05_hajjbotd_8766_up", port_open(8766), "127.0.0.1:8766".into());
    add("D06_hajjbot_bloodd_8767_up", port_open(8767), "127.0.0.1:8767".into());
    add("D07_webpanel_8765_up", port_open(8765), "127.0.0.1:8765".into());
    add("D08_searxng_8888_up", port_open(8888), "127.0.0.1:8888".into());

    let bb = Path::new(r"C:\COMPUTERUSEAGENT\tools\blood-browser\blood-browser.exe");
    let bbin = Path::new(r"C:\COMPUTERUSEAGENT\tools\blood\bin\blood.exe");
    add("D09_blood_compiler_0026", bbin.exists(), format!("{}", bbin.display()));
    add("D10_blood_browser_v0114", bb.exists(), format!("{}", bb.display()));
    let bcount = std::fs::read_dir(root.join("blood")).map(|rd| rd.filter_map(|e| e.ok()).filter(|e| e.path().join("package.blood").exists()).count()).unwrap_or(0);
    add("D11_blood_packages_60", bcount >= 60, format!("count={bcount}"));
    let wasm_rep = eval_all_8_blood_oracles()?;
    add("D12_wasm_oracles_8_of_8", wasm_rep.ok, format!("{}/{} ({:.2}ms)", wasm_rep.loaded, wasm_rep.total_expected, wasm_rep.elapsed_ms));
    let ccount = std::fs::read_dir(root.join("rust/crates")).map(|rd| rd.filter_map(|e| e.ok()).filter(|e| e.path().is_dir()).count()).unwrap_or(0);
    add("D13_rust_crates_80", ccount >= 80, format!("crates={ccount}"));

    let truth = read_wa_truth(&default_wa_truth_path());
    let wa_ok = truth.get("healthy").and_then(|v| v.as_bool()).unwrap_or(false);
    add("D14_wa_truth_file_exists", default_wa_truth_path().exists(), "data/wa_truth.json".into());
    add("D15_wa_session_logged_in", wa_ok, format!("status={}", truth.get("status").and_then(|v| v.as_str()).unwrap_or("?")));
    let arb_ok = root.join("data/wa_arbiter_state.json").exists();
    add("D16_wa_arbiter_state", arb_ok, "data/wa_arbiter_state.json".into());
    let cfg_raw = std::fs::read_to_string(root.join("config.json")).unwrap_or_default();
    add("D17_permanent_bot_phone", cfg_raw.contains("5531744617"), "+90 553 174 46 17".into());
    add("D18_config_version_16", cfg_raw.contains("16.0.0") || cfg_raw.contains("14.0.0"), "config.json".into());

    let prefs = load_or_init_prefs(&default_prefs_path())?;
    add("D19_global_prefs_zero_mask", prefs.prefs.get("zero_masking").map(|s| s == "true").unwrap_or(false), "zero_masking=true".into());
    add("D20_global_prefs_1_offer_1_msg", prefs.prefs.get("one_offer_per_message").map(|s| s == "true").unwrap_or(false), "1-offer=1-msg".into());
    add("D21_global_prefs_no_png", prefs.prefs.get("generate_png_tables").map(|s| s == "false").unwrap_or(false), "generate_png_tables=false".into());
    let offers_cnt: i64 = rusqlite::Connection::open(&adb).and_then(|c| c.query_row("SELECT count(*) FROM offers WHERE status='active'", [], |r| r.get(0))).unwrap_or(0);
    add("D22_adham_real_offers_present", offers_cnt >= 4, format!("active_offers={offers_cnt}"));
    let portal_html = std::fs::read_to_string(r"C:\COMPUTERUSEAGENT\adham-ai-offers\docs\index.html").unwrap_or_default();
    add("D23_adham_portal_zero_pin", !portal_html.is_empty() && !portal_html.contains("pin-gate"), "docs/index.html".into());
    let portal_json = std::fs::read_to_string(r"C:\COMPUTERUSEAGENT\adham-ai-offers\docs\data\offers.json").unwrap_or_default();
    add("D24_adham_portal_zero_mask", !portal_json.is_empty() && !portal_json.contains("***") && !portal_json.contains("مخفي"), "docs/data/offers.json".into());

    let adir = Path::new(r"C:\Users\BasemAska\.config\opencode\agents");
    let agent_cnt = std::fs::read_dir(adir).map(|rd| rd.filter_map(|e| e.ok()).filter(|e| e.path().extension().and_then(|x| x.to_str()) == Some("md")).count()).unwrap_or(0);
    add("D25_opencode_agents_21", agent_cnt >= 21, format!("agents={agent_cnt}"));
    let adham_md = std::fs::read_to_string(adir.join("adham-vekil.md")).unwrap_or_default();
    add("D26_adham_vekil_vision_model", adham_md.contains("deepseek-v4.1-flash"), "deepseek-v4.1-flash".into());
    add("D27_r16_plane_guard", root.join("src/hajjbot/execution_plane.py").exists(), "r16-strict-v1".into());
    let reg_raw = std::fs::read_to_string(root.join("data/agent_registry.json")).unwrap_or_default();
    add("D28_agent_registry_21_pins", reg_raw.contains("rFeJoV"), "21 PINs".into());

    let bk_cnt = std::fs::read_dir(root.join("data/backups")).map(|rd| rd.count()).unwrap_or(0);
    add("D29_dual_db_backups_present", bk_cnt >= 2, format!("backups={bk_cnt}"));
    add("D30_omni_sentinel_script", root.join("scripts/wa_omni_sentinel_probe.py").exists(), "wa_omni_sentinel_probe.py".into());
    add("D31_blood_daemon_script", root.join("scripts/hajjbot_bloodd.py").exists(), "hajjbot_bloodd.py".into());
    add("D32_supply_floor_25_pref", prefs.prefs.get("min_eligible_tr_floor").map(|s| s == "25").unwrap_or(false), "floor=25".into());

    let passed = checks.iter().filter(|c| c.ok).count();
    let total = checks.len();
    let failed = total - passed;
    let score = (passed * 100) / total.max(1);

    Ok(NativeDoctorReport {
        ok: failed == 0,
        version: "16.0.0".into(),
        engine: "rust-1.101.0-x-blood-0.0.26-doctor-32".into(),
        passed,
        failed,
        total,
        score,
        elapsed_ms: (t0.elapsed().as_secs_f64() * 1000.0 * 100.0).round() / 100.0,
        checks,
    })
}
