//! HajjBot v6.0 — Crate #28: `hajjbot-mcp-app` (OpenCode Native Feature #2: Inline MCP Apps!)
//!
//! Serves interactive MCP UI Resources directly inside KOMUTAN chat (Desktop + iPhone!):
//!   - `ui://hajjbot/warroom` — Live Sovereign War Room with 1-click ALL_START / ALL_STOP / UNSTICK / CLEANUP / DEEP_CRAWL
//!   - `ui://hajjbot/funnel`  — Live Turkish Islamic Join Funnel & Candidate Preview
//!   - `ui://hajjbot/agents`  — 31-Agent Fleet Live X-Ray Matrix

use hajjbot_db::HajjDb;
use hajjbot_xray::fleet_live;
use serde_json::{Value, json};
use std::path::Path;

pub fn list_mcp_app_resources() -> Value {
    json!([
        {
            "uri": "ui://hajjbot/warroom",
            "name": "Başkomutan Canlı Savaş Odası",
            "description": "OpenCode sohbeti içinde etkileşimli 31-ajan filosu, canlı katılım hunisi ve tek-tık komuta kontrolleri.",
            "mimeType": "text/html;profile=mcp-app"
        },
        {
            "uri": "ui://hajjbot/funnel",
            "name": "HajjBot TR Katılım Hunisi",
            "description": "Gerçek zamanlı TR İslami aday kuyruğu, 24s already_member sızıntı kalkanı ve günlük kota göstergesi.",
            "mimeType": "text/html;profile=mcp-app"
        },
        {
            "uri": "ui://hajjbot/agents",
            "name": "31-Ajan Filo X-Ray Matrisi",
            "description": "Tüm 25+ otomasyon ve 6+ canlı LLM oturumunun anlık sağlık, takılma skoru ve çalışma sayısı tablosu.",
            "mimeType": "text/html;profile=mcp-app"
        }
    ])
}

pub fn read_mcp_app_resource(root: &Path, db: &HajjDb, uri: &str) -> Result<Value, String> {
    let guard = db.guard_snapshot(false).map_err(|e| e.to_string())?;
    let funnel = db.funnel_snapshot().map_err(|e| e.to_string())?;
    let live = fleet_live(root).ok();

    let html = match uri {
        "ui://hajjbot/warroom" => render_warroom_html(&guard, &funnel, live.as_ref()),
        "ui://hajjbot/funnel" => render_funnel_html(&guard, &funnel),
        "ui://hajjbot/agents" => render_agents_html(live.as_ref()),
        other => return Err(format!("Unknown MCP App resource URI: {other}")),
    };

    Ok(json!({
        "contents": [{
            "uri": uri,
            "mimeType": "text/html;profile=mcp-app",
            "text": html
        }]
    }))
}

fn render_warroom_html(
    guard: &hajjbot_types::GuardSnapshot,
    funnel: &hajjbot_types::FunnelSnapshot,
    live: Option<&hajjbot_xray::FleetLiveSnapshot>,
) -> String {
    let active_auto = live.map(|l| l.automations_active).unwrap_or(0);
    let total_auto = live.map(|l| l.automations.len()).unwrap_or(0);
    let failing = live.map(|l| l.automations_failing).unwrap_or(0);
    let stalled = live.map(|l| l.agents_stalled).unwrap_or(0);
    let cands_html: String = funnel
        .top_tr_candidates
        .iter()
        .take(8)
        .map(|c| {
            format!(
                "<tr><td>{}</td><td>{}</td><td>{}</td></tr>",
                html_escape(&c.name),
                c.priority_score,
                if c.already_member_risk { "⚠️" } else { "✅" }
            )
        })
        .collect();

    format!(
        r#"<!DOCTYPE html><html lang="tr"><head><meta charset="utf-8"/><style>
body{{margin:0;padding:14px;background:#0b1220;color:#f1f5f9;font-family:system-ui,-apple-system,sans-serif;font-size:13px;}}
.hdr{{display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid #1e293b;padding-bottom:10px;margin-bottom:12px;}}
.pill{{padding:3px 10px;border-radius:999px;background:#065f46;color:#6ee7b7;font-weight:700;font-size:11px;}}
.grid{{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;margin-bottom:12px;}}
.card{{background:#111827;border:1px solid #1f2937;border-radius:10px;padding:10px;}}
.k{{color:#94a3b8;font-size:11px;text-transform:uppercase;}}
.v{{font-size:20px;font-weight:700;margin-top:4px;}}
.bar{{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:12px;}}
button{{background:#0ea5e9;color:#082f49;border:none;border-radius:8px;padding:7px 11px;font-weight:700;cursor:pointer;font-size:12px;}}
button.danger{{background:#ef4444;color:#fff;}}
button.sec{{background:#1e293b;color:#e2e8f0;border:1px solid #334155;}}
table{{width:100%;border-collapse:collapse;}} th,td{{text-align:left;padding:6px;border-bottom:1px solid #1e293b;}} th{{color:#94a3b8;}}
</style></head><body>
<div class="hdr">
  <div><strong>🚀 HAJJBOT v10.0 SUPPLY-EXPLOSION · OPEN-CHAT · BAŞKOMUTAN SAVAŞ ODASI</strong> <span style="color:#64748b">Rust 43-Crate × Blood 15-Pkg × 88 MCP × Tier-0 /git/ + 64-YT + Open-Chat + Zero-429-Bypass</span></div>
  <span class="pill">{active_auto}/{total_auto} AKTİF · fail={failing} · stall={stalled}</span>
</div>
<div class="grid">
  <div class="card"><div class="k">Toplam Grup</div><div class="v">{}</div></div>
  <div class="card"><div class="k">Saf TR Aday</div><div class="v" style="color:#34d399">{}</div></div>
  <div class="card"><div class="k">Bugün Katılım</div><div class="v">{}/{}</div></div>
  <div class="card"><div class="k">24s Üye Sızıntı</div><div class="v">{}%</div></div>
</div>
<div class="bar">
  <button onclick="callMacro('ALL_START')">▶️ FİLO TAM GAZ</button>
  <button class="danger" onclick="callMacro('ALL_STOP')">⏹️ ACİL DURDUR</button>
  <button class="sec" onclick="callTool('commander_auto_unstick',{{execute:true}})">🩺 OTO-KURTAR</button>
  <button class="sec" onclick="callTool('hajjbot_youtube_deep',{{apply:true}})">📺 YT 3-KATMAN</button>
  <button class="sec" onclick="callTool('hajjbot_nextjs_dir_crawl',{{apply:true}})">📂 DİN DİZİNİ</button>
  <button class="sec" onclick="callTool('hajjbot_sitemap_rss_crawl',{{apply:true}})">🗺️ SITEMAP/RSS</button>
  <button class="sec" onclick="callTool('hajjbot_archive_2026_mine',{{apply:true}})">🏛️ CDX/CC 2026</button>
  <button class="sec" onclick="callTool('hajjbot_query_mutate',{{write_custom:true}})">🧬 MUTATOR</button>
  <button class="sec" onclick="callTool('hajjbot_omni_wave',{{apply:true}})">🌌 OMNI DALGA</button>
  <button class="sec" onclick="callTool('hajjbot_omni_ladder_status',{{}})">🪜 4-KATMAN</button>
</div>
<table><thead><tr><th>Sıradaki Saf TR Aday</th><th>Skor</th><th>Kalkan</th></tr></thead><tbody>{}</tbody></table>
<pre id="out" style="margin-top:10px;background:#020617;padding:8px;border-radius:8px;color:#38bdf8;max-height:140px;overflow:auto;">Komut bekleniyor...</pre>
<script>
async function callTool(name, args) {{
  document.getElementById('out').textContent = 'Çalışıyor: ' + name + '...';
  try {{
    const r = await fetch('http://127.0.0.1:8766/mcp', {{
      method:'POST', headers:{{'Content-Type':'application/json'}},
      body: JSON.stringify({{jsonrpc:'2.0',id:1,method:'tools/call',params:{{name,arguments:args}}}})
    }});
    const j = await r.json();
    document.getElementById('out').textContent = JSON.stringify(j.result?.structuredContent || j, null, 2).slice(0, 1200);
  }} catch(e) {{ document.getElementById('out').textContent = 'Hata: ' + e; }}
}}
function callMacro(m) {{ callTool('commander_macro', {{name: m}}); }}
</script></body></html>"#,
        guard.total_groups,
        funnel.eligible_tr,
        guard.used,
        guard.cap,
        funnel.already_member_leak_pct_24h,
        if cands_html.is_empty() { "<tr><td colspan='3'>Yeni TR aday keşfi çalışıyor...</td></tr>".to_string() } else { cands_html }
    )
}

fn render_funnel_html(
    guard: &hajjbot_types::GuardSnapshot,
    funnel: &hajjbot_types::FunnelSnapshot,
) -> String {
    format!(
        r#"<!DOCTYPE html><html lang="tr"><body style="background:#0b1220;color:#f1f5f9;font-family:system-ui;padding:14px;">
<h3>📊 HajjBot v8.0 APEX-OMNI-15X — 4-Katmanlı TR İslami Katılım Hunisi</h3>
<ul>
  <li><b>Toplam Grup:</b> {}</li>
  <li><b>Saf TR Aday (eligible_tr):</b> {}</li>
  <li><b>Katılınan (Sohbet Açık / Salt-Okunur / İstek):</b> {} / {} / {}</li>
  <li><b>Guard Durumu:</b> {} (bekleme: {}sn · bugün: {}/{})</li>
  <li><b>24s Already-Member Sızıntı:</b> {}%</li>
</ul></body></html>"#,
        guard.total_groups,
        funnel.eligible_tr,
        guard.counts.joined_chat,
        guard.counts.joined_readonly,
        guard.counts.requested,
        guard.reason,
        guard.wait_seconds,
        guard.used,
        guard.cap,
        funnel.already_member_leak_pct_24h
    )
}

fn render_agents_html(live: Option<&hajjbot_xray::FleetLiveSnapshot>) -> String {
    let rows: String = live
        .map(|l| {
            l.automations
                .iter()
                .map(|a| {
                    format!(
                        "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>",
                        html_escape(&a.name),
                        html_escape(&a.status),
                        a.run_count,
                        a.failures
                    )
                })
                .collect()
        })
        .unwrap_or_default();
    format!(
        r#"<!DOCTYPE html><html lang="tr"><body style="background:#0b1220;color:#f1f5f9;font-family:system-ui;padding:14px;">
<h3>🛡️ 31-Ajan Filo Canlı X-Ray Matrisi</h3>
<table style="width:100%;border-collapse:collapse;"><tr><th align="left">Otomasyon</th><th align="left">Durum</th><th align="left">Tur</th><th align="left">Hata</th></tr>{}</table>
</body></html>"#,
        rows
    )
}

fn html_escape(s: &str) -> String {
    s.replace('&', "&amp;")
        .replace('<', "&lt;")
        .replace('>', "&gt;")
        .replace('"', "&quot;")
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn mcp_app_lists_three_warroom_resources() {
        let res = list_mcp_app_resources();
        let arr = res.as_array().unwrap();
        assert_eq!(arr.len(), 3);
        assert_eq!(arr[0]["uri"], "ui://hajjbot/warroom");
    }
}
