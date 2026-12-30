//! HajjBot v6.0 — Crate #33: `hajjbot-tui-hud`
//!
//! Low-RAM (<10 MB) Sovereign Live Terminal HUD (`hj hud` / SSH / Remote XBASEMX Ready):
//! Renders a crisp ANSI/Unicode command cockpit showing all 25+ automations, 6+ LLM sessions,
//! RAM/daemon vitals, TR funnel, 24h already_member shield, and latest KOMUTAN notifications.

use anyhow::Result;
use hajjbot_db::HajjDb;
use hajjbot_pulse_push::read_notifications;
use hajjbot_sovereign_os::os_system_vitals;
use hajjbot_xray::fleet_live;
use std::path::Path;

pub fn render_hud_frame(root: &Path) -> Result<String> {
    let db = HajjDb::open_root(root)?;
    let guard = db.guard_snapshot(false)?;
    let funnel = db.funnel_snapshot()?;
    let live = fleet_live(root).ok();
    let vitals = os_system_vitals();
    let notifs = read_notifications(root, 5, false);

    let mut out = String::new();
    out.push_str("╔══════════════════════════════════════════════════════════════════════════════╗\n");
    out.push_str(&format!(
        "║ 👑 HAJJBOT v{} · SOVEREIGN TERMINAL HUD (33 Rust Crates × 10 Blood Pkgs)   ║\n",
        guard.version
    ));
    out.push_str("╠══════════════════════════════════════════════════════════════════════════════╣\n");
    out.push_str(&format!(
        "║ Gruplar: {:<5} | Saf TR Aday: {:<3} | Bugün: {}/{:<3} | 24s Sızıntı: {:>4.1}%       ║\n",
        guard.total_groups,
        funnel.eligible_tr,
        guard.used,
        guard.cap,
        funnel.already_member_leak_pct_24h
    ));
    out.push_str(&format!(
        "║ Guard: {:<8} | Bekleme: {:<3}s | RAM: {:>2}% ({}MB boş) | Daemonlar: {}/5 UP  ║\n",
        guard.reason,
        guard.wait_seconds,
        vitals.memory_load_pct,
        vitals.avail_ram_mb,
        vitals.daemons.iter().filter(|d| d.alive).count()
    ));
    if let Some(ref l) = live {
        out.push_str(&format!(
            "║ Filo: {}/{} Otomasyon AKTİF | Fail: {} | Stalled: {} | Aktif Oturum: {:<2}      ║\n",
            l.automations_active,
            l.automations.len(),
            l.automations_failing,
            l.agents_stalled,
            l.agents.len()
        ));
    }
    out.push_str("╠══════════════════════════════════════════════════════════════════════════════╣\n");
    out.push_str("║ SON KOMUTAN BİLDİRİMLERİ:                                                    ║\n");
    if notifs.is_empty() {
        out.push_str("║   (Henüz bildirim yok)                                                       ║\n");
    } else {
        for n in notifs.iter().rev().take(4) {
            let line: String = n.summary.chars().take(72).collect();
            out.push_str(&format!("║ • {:<74} ║\n", line));
        }
    }
    out.push_str("╚══════════════════════════════════════════════════════════════════════════════╝\n");
    Ok(out)
}
