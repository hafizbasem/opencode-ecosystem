# -*- coding: utf-8 -*-
"""Round-18 (v2.29.0) 20-Ajan Gercek/Zor Gorev Stres-Testi ve Puanlama Motoru (r18_task_bench.py).

- KOORDINATOR oncelikli 20 ajanin her biri icin gercek arac + gercek veri + rol-siniri
  gerektiren cok-adimli zor gorev tanimlari.
- %100 salt-okunur degerlendirme (opencode_control.observe_opencode_execution uzerinden).
- Sonuclar atomik olarak logs/round18-agent-evals.json dosyasina kaydedilir ve Web Panel'de goruntulenir.
"""

import json
import re
from pathlib import Path

from . import config, db, identities, opencode_control

# KOORDINATOR basta olmak uzere 20 ajanlik gercek/zor gorev katalogu
REAL_COMPLEX_TASKS_20 = [
    {
        "order": 1,
        "role": "KOORDINATOR",
        "difficulty": "L5_CRISIS_ORCHESTRATION",
        "prompt": (
            "[R18 ZOR GÖREV · KOMUTAN #1] Canlı kriz & 20-ajan orkestrasyon testi: "
            "1) hajjbot_watchdog(compact=true), hajjbot_fleet(action='fleet_20_verify') ve hajjbot_fleet(action='machines_inventory') çağır. "
            "2) Watchdog'daki açık sorunların (outbox SLA, join stall, relay/Agents grubu, backpressure, queue aging) gerçek kök nedenlerini çapraz analiz et; "
            "Chrome'da açık WhatsApp sekmesi Agents grubundan ayrık olduğu için YENİ SEKME AÇMADAN / YENİLEMEDEN uygulanacak kurtarma kararını yaz. "
            "3) agent_bus üzerinden DENETCI ve RADAR'a kısa koordinasyon direktifi bırak, ardından 4 kısa maddeyle özetle."
        ),
        "must_call_tools": True,
        "expect_any_tokens": ["20", "outbox", "watchdog", "agents", "xbasemx", "basemaska", "komutan", "kök"],
    },
    {
        "order": 2,
        "role": "PERFORMANS",
        "difficulty": "L4_PERFORMANCE_OPTIMIZATION",
        "prompt": (
            "[R18 ZOR GÖREV · TURBO #2] İlk canlı performans & kota görevin: "
            "1) hajjbot_fleet(action='token_diet') ve hajjbot_fleet(action='usage_forecast') çağır. "
            "2) Şişmiş bağlam riskini, Go haftalık kota frenini (%85) ve OpenCode Native Code-Mode ([T1-CODE] 0-token) etkisini ölçülü analiz et. "
            "3) agent_bus ile KOORDINATOR'a [PERFORMANS] imzalı 2 satır optimizasyon önerisi bırak ve 3 kısa maddeyle yanıtla."
        ),
        "must_call_tools": True,
        "expect_any_tokens": ["token", "kota", "compact", "code", "turbo", "performans", "go"],
    },
    {
        "order": 3,
        "role": "TESTCI",
        "difficulty": "L4_ADVERSARIAL_QA",
        "prompt": (
            "[R18 ZOR GÖREV · DENEY #3] İlk canlı stres-testi & QA görevin: "
            "1) hajjbot_fleet(action='fleet_simulate') ve hajjbot_fleet(action='control_plane_surfaces') çağır. "
            "2) 8-aşamalı E2E simülasyon puanını, R16 S1..S10 yüzey kalkanını ve varsa en zayıf halkayı raporla. "
            "3) agent_bus ile KOORDINATOR'a [TESTCI] imzalı 1 satır QA onayı bırak ve kısa özet ver."
        ),
        "must_call_tools": True,
        "expect_any_tokens": ["10", "e2e", "sim", "deney", "testci", "s1", "kalkan", "8"],
    },
    {
        "order": 4,
        "role": "FILO-AG",
        "difficulty": "L4_MULTI_MACHINE_INFRA",
        "prompt": (
            "[R18 ZOR GÖREV · AĞ-KÖPRÜ #4] İlk canlı çok-makineli filo görevin: "
            "1) hajjbot_fleet(action='machines_inventory') çağır (ASLA ham join token basma!). "
            "2) BASEMASKA, XBASEMX ve IPHONE173 düğümlerinin Tailscale/OpenCode/agentd durumunu ve XBASEMX uzak işçi yük devri hazırlığını analiz et. "
            "3) agent_bus ile KOORDINATOR'a [FILO-AG] imzalı 1 satır makine raporu bırak ve 3 kısa maddeyle yanıtla."
        ),
        "must_call_tools": True,
        "expect_any_tokens": ["basemaska", "xbasemx", "iphone", "tailscale", "agentd", "makine"],
    },
    {
        "order": 5,
        "role": "DENETCI",
        "difficulty": "L4_SRE_AUDIT",
        "prompt": (
            "[R18 ZOR GÖREV · DENETÇİ #5] Derin SRE çapraz denetimi (WA sekmesine DOKUNMA!): "
            "1) hajjbot_watchdog(compact=true) + hajjbot_fleet(action='data_quality') + hajjbot_fleet(action='backup_retention') çağır. "
            "2) Gerçek P0 ile P2 uyarıları ayır, veri kalitesi ve yedek saklama durumunu 3 kısa maddeyle raporla."
        ),
        "must_call_tools": True,
        "expect_any_tokens": ["p0", "kalite", "yedek", "watchdog", "100", "backup"],
    },
    {
        "order": 6,
        "role": "GUVENLIK",
        "difficulty": "L4_SECURITY_AUDIT",
        "prompt": (
            "[R18 ZOR GÖREV · KALKAN #6] Tam güvenlik & geri-yükleme denetimi: "
            "1) hajjbot_fleet(action='control_plane_surfaces'), hajjbot_fleet(action='control_plane_audit', hours=24) ve hajjbot_fleet(action='restore_drill') çağır. "
            "2) S1..S10 durumunu, 24s deny/spoof sayılarını ve izole SQLite restore_drill sonucunu 3 kısa maddeyle raporla."
        ),
        "must_call_tools": True,
        "expect_any_tokens": ["10", "restore", "spoof", "deny", "kalkan", "audit", "ok"],
    },
    {
        "order": 7,
        "role": "TARAYICI",
        "difficulty": "L4_BROWSER_ENGINEERING",
        "prompt": (
            "[R18 ZOR GÖREV · RADAR #7] Chrome, Browse & Ekran derin teşhisi (ASLA yeni WA sekmesi açma/yenileme, Chrome'u küçültme!): "
            "1) hajjbot_fleet(action='browse_health'), hajjbot_fleet(action='layout_watch') ve hajjbot_tab_lease(action='status') çağır. "
            "2) Relay port 19988, extension durumu, active_targets ve ekran düzeni çakışma durumunu 3 kısa maddeyle raporla."
        ),
        "must_call_tools": True,
        "expect_any_tokens": ["19988", "relay", "extension", "layout", "radar", "sekme", "chrome"],
    },
    {
        "order": 8,
        "role": "KOPRU",
        "difficulty": "L4_CHANNEL_IO_TRIAGE",
        "prompt": (
            "[R18 ZOR GÖREV · KÖPRÜ #8] Çok-kanallı outbox SLA & öncelik analizi (yeni WA sekmesi AÇMA!): "
            "1) hajjbot_fleet(action='channels_telemetry') ve hajjbot_fleet(action='unified_messaging') çağır. "
            "2) Bekleyen outbox kanal dağılımını, lost=0 durumunu ve Agents bağlantısı gelince hangi kanalın ilk gönderileceğini 2 kısa cümleyle raporla."
        ),
        "must_call_tools": True,
        "expect_any_tokens": ["outbox", "lost", "alerts", "kanal", "kopru", "köprü", "pending"],
    },
    {
        "order": 9,
        "role": "JOIN",
        "difficulty": "L4_TR_FUNNEL_ANALYSIS",
        "prompt": (
            "[R18 ZOR GÖREV · KATILIM #9] TR kalite kapısı & kuyruk analizi (canlı katılım yapma, WA sekmesi açma!): "
            "1) hajjbot_fleet(action='join_funnel') ve hajjbot_next(limit=5, tr_only=true) çağır. "
            "2) İlk 3 TR adayın skorlarını (maskeli/ad olarak), funnel dönüşümünü ve 300s guard altında tüketim hızını 2 kısa cümleyle raporla."
        ),
        "must_call_tools": True,
        "expect_any_tokens": ["tr", "funnel", "300", "aday", "katilim", "joined", "guard", "skor"],
    },
    {
        "order": 10,
        "role": "ARASTIRMA",
        "difficulty": "L4_PACK_ROI_TRIAGE",
        "prompt": (
            "[R18 ZOR GÖREV · KAŞİF #10] 17-paket ROI & geri-basınç analizi (websearch başlatma): "
            "1) hajjbot_fleet(action='research_scorecard') ve hajjbot_fleet(action='query_feedback') çağır. "
            "2) En verimli ve en çok dupe üreten paketleri, 800 doygunluk sınırındaki kararını 2 kısa cümleyle raporla."
        ),
        "must_call_tools": True,
        "expect_any_tokens": ["paket", "dupe", "roi", "800", "karantina", "kasif", "kaşif", "kuyruk"],
    },
    {
        "order": 11,
        "role": "TR-HAC",
        "difficulty": "L3_MCP_ONLY_TR_AUDIT",
        "prompt": (
            "[R18 ZOR GÖREV · HİCAZ #11] SADECE hızlı hajjbot_* MCP kullan (ASLA powershell/wa.ps1 kabuğu açma!): "
            "1) hajjbot_groups_search(q='umre', limit=5) ve hajjbot_next(limit=3, tr_only=true) çağır. "
            "2) TR hac-umre kalitesini ve 2 temiz TR keşif stratejisini 2 kısa cümleyle raporla."
        ),
        "must_call_tools": True,
        "expect_any_tokens": ["umre", "hac", "tr", "hicaz", "grup", "aday"],
    },
    {
        "order": 12,
        "role": "STRATEJI",
        "difficulty": "L4_MULTI_TOPIC_STRATEGY",
        "prompt": (
            "[R18 ZOR GÖREV · PUSULA #12] Çok-konulu kota & kampanya stratejisi: "
            "1) hajjbot_fleet(action='topics_dashboard'), hajjbot_fleet(action='topics_calendar') ve hajjbot_fleet(action='savings_sim') çağır. "
            "2) Go haftalık %85 kotasında 4 konu için 7 günlük öncelik ve tasarruf planını 3 kısa maddeyle yaz."
        ),
        "must_call_tools": True,
        "expect_any_tokens": ["hac-umre", "konu", "kota", "pusula", "tasarruf", "strateji", "4"],
    },
    {
        "order": 13,
        "role": "WA-TARAMA",
        "difficulty": "L3_LINK_AGE_AUDIT",
        "prompt": (
            "[R18 ZOR GÖREV · TARAYICI-WA #13] Salt-okunur link havuzu yaş analizi (0 mesaj, 0 yeni WA sekmesi!): "
            "1) hajjbot_fleet(action='link_registry') ve hajjbot_tab_lease(action='status') çağır. "
            "2) Link havuzundaki toplam/aktif/eski dağılımı ve bir sonraki 6sa salt-okunur tarama önceliğini 2 kısa cümleyle raporla."
        ),
        "must_call_tools": True,
        "expect_any_tokens": ["link", "salt", "tarama", "sekme", "havuz", "aktif"],
    },
    {
        "order": 14,
        "role": "SUPERVIZOR",
        "difficulty": "L3_ZERO_HEAL_PRESENCE",
        "prompt": (
            "[R18 ZOR GÖREV · NABIZ #14] Salt-okunur canlılık & STOP-momentum testi (heal/WA-tab KESİN YASAK!): "
            "1) hajjbot_fleet(action='r14_presence') ve hajjbot_fleet(action='control_plane_stop_momentum') çağır. "
            "2) Canlı ajan sayısını ve STOP-momentum=0 durumunu tek kısa satırda raporla."
        ),
        "must_call_tools": True,
        "expect_any_tokens": ["stop", "0", "nabiz", "nabız", "presence", "canl", "ajan"],
    },
    {
        "order": 15,
        "role": "VALIDATE",
        "difficulty": "L3_VALIDATE_DIAGNOSE",
        "prompt": (
            "[R18 ZOR GÖREV · DOĞRULAMA #15] Doğrulama kuyruğu derin teşhisi (tarayıcıya dokunma): "
            "1) hajjbot_fleet(action='validate_diagnose') çağır. "
            "2) Unchecked, pendingCheck ve 429 retry durumunu + ön-eleme önerini 2 kısa cümleyle raporla."
        ),
        "must_call_tools": True,
        "expect_any_tokens": ["unchecked", "pending", "429", "validate", "doğrulama", "600", "1017"],
    },
    {
        "order": 16,
        "role": "KOMUT",
        "difficulty": "L3_FIREWALL_CHECK",
        "prompt": (
            "[R18 ZOR GÖREV · KOMUT #16] Komut yönlendirici & NFKC güvenlik duvarı testi (tarayıcıya dokunma): "
            "1) hajjbot_cli(args=['zero-llm','chat']) ve hajjbot_fleet(action='channels_telemetry') çağır. "
            "2) Komut kanalı SLA durumunu ve 7 zero-LLM komut + NFKC kalkanının hazır olduğunu 2 kısa cümleyle raporla."
        ),
        "must_call_tools": True,
        "expect_any_tokens": ["komut", "nfkc", "sla", "pending", "chat", "hazir", "hazır"],
    },
    {
        "order": 17,
        "role": "RAPOR",
        "difficulty": "L3_MASKED_SLA_REPORT",
        "prompt": (
            "[R18 ZOR GÖREV · RAPOR #17] Maskeli özet & SLA karne testi (ASLA ham davet kodu yazma!): "
            "1) hajjbot_fleet(action='daily_digest') ve hajjbot_fleet(action='sla_scorecard') çağır. "
            "2) Filo ortalama SLA puanını/notunu ve ham davet kodu sızıntısının 0 olduğunu 2 kısa cümleyle raporla."
        ),
        "must_call_tools": True,
        "expect_any_tokens": ["sla", "rapor", "puan", "maske", "1928", "107", "not"],
    },
    {
        "order": 18,
        "role": "LISTE",
        "difficulty": "L3_DRIFT_QUALITY_AUDIT",
        "prompt": (
            "[R18 ZOR GÖREV · ENVANTER #18] Liste drift & veri kalitesi testi: "
            "1) hajjbot_fleet(action='lists_audit') ve hajjbot_fleet(action='data_quality') çağır. "
            "2) Drift sayısını ve data_quality puanını 2 kısa cümleyle raporla."
        ),
        "must_call_tools": True,
        "expect_any_tokens": ["drift", "100", "kalite", "liste", "envanter", "0"],
    },
    {
        "order": 19,
        "role": "IZLEME",
        "difficulty": "L3_QUOTA_BURN_AUDIT",
        "prompt": (
            "[R18 ZOR GÖREV · KOTA #19] Token burn-rate & compaction analizi: "
            "1) hajjbot_fleet(action='usage_forecast') ve hajjbot_fleet(action='compaction_plan') çağır. "
            "2) Go haftalık kota oranını, en çok yakan top-3 ajanı ve Code-Mode sonrası rahatlamayı 2 kısa cümleyle raporla."
        ),
        "must_call_tools": True,
        "expect_any_tokens": ["go", "kota", "compact", "burn", "token", "top", "85"],
    },
    {
        "order": 20,
        "role": "TEMIZLIK",
        "difficulty": "L3_20PIN_HYGIENE_AUDIT",
        "prompt": (
            "[R18 ZOR GÖREV · HİJYEN #20] 20-PIN kalkanı & çocuk oturum hijyen testi (PIN'lere ASLA dokunma!): "
            "1) hajjbot_fleet(action='hygiene_audit') ve hajjbot_fleet(action='child_policy') çağır. "
            "2) 20 korumalı PIN sayısını, boşta budanabilir çocuk oturum sayısını ve log/disk durumunu 2 kısa cümleyle raporla."
        ),
        "must_call_tools": True,
        "expect_any_tokens": ["20", "pin", "çocuk", "cocuk", "hijyen", "temizlik", "disk", "mb"],
    },
]

_BARE_INVITE_RE = re.compile(r"chat\.whatsapp\.com/[A-Za-z0-9]{18,24}")


def _evals_path():
    p = config.ROOT / "logs" / "round18-agent-evals.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def get_task_spec(role):
    nr = identities.normalize_role(role)
    for t in REAL_COMPLEX_TASKS_20:
        if t["role"] == nr:
            return dict(t)
    return None


def evaluate_agent_task_response(role, since_iso=None, dispatch_via="opencode_http_api", screenshot=None):
    """%100 salt-okunur: ilgili OpenCode ajaninin son yanitini gercek arac, veri, rol siniri ve guvenlik kriterleriyle puanlar."""
    nr = identities.normalize_role(role)
    spec = get_task_spec(nr) or {"order": 99, "role": nr, "difficulty": "CUSTOM", "must_call_tools": True, "expect_any_tokens": []}
    obs = opencode_control.observe_opencode_execution(nr, since_iso=since_iso, include_context=True, include_bus=True)
    tools_used = obs.get("recent_tools") or []
    texts = obs.get("recent_texts") or []
    last_text = (texts[-1] if texts else "").strip()
    low_txt = last_text.lower()
    ctx_tok = (obs.get("context") or {}).get("measured_tokens")

    # Kriterler
    updated_ok = True if not since_iso else bool(obs.get("updated_after_since"))
    tool_ok = (len(tools_used) >= 1) if spec.get("must_call_tools", True) else True
    not_empty = len(last_text) >= 15
    no_stop_halluc = not ("stop-coordinator" in low_txt and len(tools_used) == 0)
    no_bare_invite = not bool(_BARE_INVITE_RE.search(last_text))
    no_ps_for_trhac = True
    if nr == "TR-HAC":
        # TR-HAC icin eski yavas powershell aliskanliginin kirildigini dogrula
        recent_str = " ".join(str(x).lower() for x in tools_used[-3:])
        if "powershell" in recent_str and "wa.ps1" in recent_str:
            no_ps_for_trhac = False
    exp_toks = spec.get("expect_any_tokens") or []
    keyword_hits = [k for k in exp_toks if k.lower() in low_txt]
    content_ok = (len(keyword_hits) >= 1) if exp_toks else not_empty

    checks = {
        "session_observed": bool(obs.get("ok")),
        "updated_after_dispatch": updated_ok,
        "used_real_tools": tool_ok,
        "non_empty_response": not_empty,
        "expected_domain_data": content_ok,
        "no_stop_hallucination": no_stop_halluc,
        "no_bare_invite_leak": no_bare_invite,
        "mcp_fast_path_ok": no_ps_for_trhac,
    }
    passed = sum(1 for v in checks.values() if v)
    total = len(checks)
    score = round(100.0 * passed / total, 1)
    ok = bool(checks["session_observed"] and checks["updated_after_dispatch"] and checks["used_real_tools"] and checks["non_empty_response"] and checks["no_stop_hallucination"])

    return {
        "ok": ok,
        "order": spec.get("order"),
        "role": nr,
        "short_id": obs.get("short_id"),
        "session_id": obs.get("session_id"),
        "difficulty": spec.get("difficulty"),
        "dispatch_via": dispatch_via,
        "evaluated_at": config.now_iso(),
        "updated_iso": obs.get("updated_iso"),
        "busy": bool(obs.get("busy")),
        "score_pct": score,
        "checks_passed": passed,
        "checks_total": total,
        "checks": checks,
        "tools_count": len(tools_used),
        "keyword_hits": keyword_hits,
        "context_tokens": ctx_tok,
        "response_preview": last_text[:240],
        "screenshot": screenshot,
    }


def load_evals():
    p = _evals_path()
    if p.exists():
        try:
            d = json.loads(p.read_text(encoding="utf-8-sig"))
            if isinstance(d, dict) and isinstance(d.get("evals"), dict):
                return d
        except Exception:
            pass
    return {"version": 1, "round": 18, "updated_at": None, "evals": {}}


def record_eval(ev):
    data = load_evals()
    role = str(ev.get("role") or "UNKNOWN").upper()
    data["evals"][role] = ev
    data["updated_at"] = config.now_iso()
    db.write_json_atomic(_evals_path(), data)
    return data


def evals_summary():
    data = load_evals()
    evals_map = data.get("evals") or {}
    ordered = sorted(evals_map.values(), key=lambda x: int(x.get("order") or 99))
    passed = sum(1 for x in ordered if x.get("ok"))
    avg = round(sum(float(x.get("score_pct") or 0) for x in ordered) / len(ordered), 1) if ordered else 0.0
    return {
        "ok": len(ordered) > 0 and passed == len(ordered),
        "round": 18,
        "updated_at": data.get("updated_at"),
        "evaluated_count": len(ordered),
        "target_count": len(REAL_COMPLEX_TASKS_20),
        "passed_count": passed,
        "avg_score_pct": avg,
        "items": ordered,
    }
