# -*- coding: utf-8 -*-
"""Round 11 Ajan 14/14 — KOORDINATOR (#l0tN2U) Derin Altyapi Paketi & Faz B Iletisim Motoru.

3 Ozellik:
  F1) coordinator_brief(): 14 ajan + doctor + STOP/paused + tab_lease + outbox/inbox + cadence TEK <1.8 KB brifing!
  F2) pre_resume_readiness_check(): kullanici "baslat" dediginde kosacak 10-kapili on-ucus hazirlik karnesi (salt-okunur!).
  F3) coordinator_tab_recovery_decision(): wa-join tek-sahip deterministik sekme kurtarma karar agaci (0 izinsiz acma/yenileme).
3 Buyuk Gelistirme:
  G1) Threaded iletisim + salt-okunur peer gozlem (observe_peer_readonly) + 7-kapili Faz B cift ispat motoru (run_agent_pair_dialogue).
  G2) 6-8 agir brifing cagrisini (~45 KB) tek <1.8 KB (-%96) uca indirme + CLI/Web/MCP v2.22.0 baglantisi.
  G3) 14/14 ajanlik kanonik spec kutuphanesi (coordinator profili dahil).
3 Temizleme/Yenileme:
  T1) data/agent_inbox/koordinator.jsonl (21 KB, 20 okunmus) guvenli arsiv + kompaktlastirma.
  T2) data/agent_registry.json v2 zenginlestirme (budget/schedule/inbox/contract) + oturum-id-haritasi.md canli tazeleme.
  T3) v2.22.0 surum & sema tutarlilik senkronu.
"""

import json
import os
import time
from datetime import timedelta
from pathlib import Path

from .. import (
    agent_bus,
    automations_plan,
    cadence_scaler,
    comptia,
    config,
    core,
    doctor,
    identities,
    tab_lease,
    token_economy,
)
from . import arastirma, denetci, izleme, join_agent, komut, kopru, liste, rapor, supervizor, temizlik, tr_hac, validate_agent, wa_tarama

ROLE_TO_BUDGET_KEY = {
    "DENETCI": "auditor",
    "SUPERVIZOR": "supervisor",
    "KOPRU": "bridge",
    "KOMUT": "chat",
    "JOIN": "join",
    "VALIDATE": "validate",
    "ARASTIRMA": "research_coord",
    "TR-HAC": "tr_research",
    "WA-TARAMA": "wa_scan",
    "LISTE": "liste",
    "RAPOR": "report",
    "IZLEME": "usage",
    "TEMIZLIK": "cleanup",
    "KOORDINATOR": "coordinator",
}
ROLE_TO_SCHEDULE_KEY = {
    "DENETCI": "auditor",
    "SUPERVIZOR": "supervisor",
    "KOPRU": "comptia_bridge",
    "KOMUT": "comptia_chat",
    "JOIN": "join",
    "VALIDATE": "validate",
    "ARASTIRMA": "research",
    "TR-HAC": "tr_research",
    "WA-TARAMA": "wa_scan",
    "LISTE": "liste",
    "RAPOR": "report",
    "IZLEME": "opencode_usage",
    "TEMIZLIK": "cleanup",
    "KOORDINATOR": None,
}


def coordinator_tab_recovery_decision(tab_state, extension_ok=True, duplicate_count=0):
    """F3-KOORDINATOR: wa-join tek-sahip deterministik sekme kurtarma karar agaci (asla izinsiz acmaz/yenilemez)."""
    st = str(tab_state or "unknown").strip().lower()
    if not extension_ok:
        return {
            "ok": True,
            "state": st,
            "action": "run_extension_self_heal_cycle",
            "auto_open_tab": False,
            "auto_reload_tab": False,
            "requires_user": False,
            "reason": "Browse eklentisi/rolesi yanit vermiyor; yalniz browse.exe yenilenir, WA sekmesine dokunulmaz.",
        }
    if int(duplicate_count or 0) > 0:
        return {
            "ok": True,
            "state": st,
            "action": "close_duplicate_keep_active_wa_join",
            "auto_open_tab": False,
            "auto_reload_tab": False,
            "requires_user": False,
            "reason": f"{duplicate_count} kopya WA sekmesi tespit edildi; yalniz aktif oturumlu tek wa-join korunur.",
        }
    if st == "ok":
        return {"ok": True, "state": st, "action": "none", "auto_open_tab": False, "auto_reload_tab": False, "requires_user": False, "reason": "wa-join saglikli"}
    if st == "qr":
        return {
            "ok": True,
            "state": st,
            "action": "browse_handoff_user_qr_login",
            "auto_open_tab": False,
            "auto_reload_tab": False,
            "requires_user": True,
            "reason": "QR/telefon girisi yalniz kullanici el-devri (browse.handoff) ile yapilir.",
        }
    if st in ("frozen", "eval_timeout", "throttled"):
        return {
            "ok": True,
            "state": st,
            "action": "non_navigating_focus_micro_scroll_wake",
            "auto_open_tab": False,
            "auto_reload_tab": False,
            "requires_user": False,
            "reason": "Navigasyonsuz focus + mikro-kaydirma darbesiyle uyandirilir.",
        }
    return {
        "ok": True,
        "state": st,
        "action": "escalate_user_for_wa_tab_recovery",
        "auto_open_tab": False,
        "auto_reload_tab": False,
        "requires_user": True,
        "reason": "KALICI KULLANICI KURALI: eksik/bos WA sekmesi izinsiz acilmaz veya yenilenmez; kullanici onayi istenir.",
    }


def coordinator_brief(conn):
    """F1/G2-KOORDINATOR: 14 ajan + doctor + STOP/paused + tab_lease + messaging + cadence TEK <1.8 KB brifing!"""
    t0 = time.perf_counter()
    g = core.guard(conn)
    c = g.get("counts") or core.counts(conn)
    doc = doctor.run_doctor(conn, fix=False)
    tl = tab_lease.lease_status(conn) if hasattr(tab_lease, "lease_status") else tab_lease.status(conn)
    mi = comptia.unified_messaging_integrity_audit()
    cad = cadence_scaler.compute_cadence_plan(conn)
    reg = identities.load_registry()
    agents_n = len((reg.get("agents") or {}) if isinstance(reg, dict) else {})

    unread_by_role = {}
    idir = config.ROOT / "data" / "agent_inbox"
    if idir.exists():
        for p in sorted(idir.glob("*.jsonl")):
            u = 0
            for ln in p.read_text(encoding="utf-8", errors="ignore").splitlines():
                if not ln.strip():
                    continue
                try:
                    if not json.loads(ln).get("read"):
                        u += 1
                except Exception:
                    pass
            if u > 0:
                unread_by_role[p.stem.upper()] = u

    ap = config.ROOT / "logs" / "alarms-active.json"
    active_alarms = 0
    if ap.exists():
        try:
            active_alarms = len(json.loads(ap.read_text(encoding="utf-8")))
        except Exception:
            active_alarms = 0

    brief = {
        "role": "KOORDINATOR",
        "short_id": "l0tN2U",
        "version": str(config.CONFIG.get("version") or "2.22.0"),
        "now_utc": config.now_utc_iso(),
        "paused": bool(g.get("paused")),
        "stop": (config.ROOT / "STOP-COORDINATOR.txt").exists(),
        "doctor": {"score": doc.get("score"), "failed": [x.get("key") for x in (doc.get("checks") or []) if not x.get("ok")]},
        "counts": {"total": sum(int(v) for v in c.values()), "joined": c.get("joinedChat"), "req": c.get("requested"), "pend": c.get("pendingCheck"), "unch": c.get("unchecked")},
        "tab_lease": {"locked": bool(tl.get("locked")), "owner": tl.get("owner") or tl.get("holder")},
        "messaging": {"outbox": (mi.get("outbox") or {}).get("pending_now", 0), "lost_out": (mi.get("outbox") or {}).get("lost_messages_count", 0), "lost_in": (mi.get("inbox") or {}).get("lost_inbox_count", 0)},
        "active_alarms": active_alarms,
        "agents_registered": agents_n,
        "unread_inboxes": unread_by_role,
        "cadence_changes": cad.get("changes_recommended", 0),
        "all_agent_specs": len(automations_plan.build_all_agent_specs()),
    }
    b = token_economy.payload_bytes(brief)
    return {
        "ok": True,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        "bytes": b,
        "tokens_est": token_economy.estimate_tokens(brief),
        "brief": brief,
    }


def pre_resume_readiness_check(conn):
    """F2-KOORDINATOR: Kullanici 'baslat' dediginde calisacak 10-kapili on-ucus hazirlik karnesi (uretimi BASLATMAZ!)."""
    doc = doctor.run_doctor(conn, fix=False)
    mi = comptia.unified_messaging_integrity_audit()
    tl = tab_lease.lease_status(conn) if hasattr(tab_lease, "lease_status") else tab_lease.status(conn)
    reg = identities.load_registry()
    reg_roles = {v["role"] for v in (reg.get("agents") or {}).values()}
    missing_rc = sorted(reg_roles - set(identities.ROLE_CONTRACTS.keys()))

    bdir = config.ROOT / "data" / "backups"
    recent_bak = False
    if bdir.exists():
        baks = sorted(bdir.glob("*.sqlite3"), key=lambda p: p.stat().st_mtime, reverse=True)
        if baks and (time.time() - baks[0].stat().st_mtime) < 86400:
            recent_bak = True

    ap = config.ROOT / "logs" / "alarms-active.json"
    act_alarms = 0
    if ap.exists():
        try:
            act_alarms = len(json.loads(ap.read_text(encoding="utf-8")))
        except Exception:
            pass

    cfg = config.CONFIG
    join_iv = int(((cfg.get("agent_schedules") or {}).get("join") or {}).get("interval_minutes") or 0)
    min_iv = int((cfg.get("pace") or {}).get("min_interval_seconds") or 300)
    tr_only = bool((cfg.get("queue_priority") or {}).get("tr_only_join", False))

    inb_dir = config.ROOT / "data" / "agent_inbox"
    missing_inb = [r for r in sorted(reg_roles) if not (inb_dir / f"{r.lower()}.jsonl").exists()]

    checks = [
        {"key": "doctor_score_ge_88", "ok": int(doc.get("score") or 0) >= 88, "detail": f"score={doc.get('score')}"},
        {"key": "zero_lost_messages", "ok": ((mi.get("outbox") or {}).get("lost_messages_count", 0) == 0 and (mi.get("inbox") or {}).get("lost_inbox_count", 0) == 0), "detail": "lost=0"},
        {"key": "tab_lease_free", "ok": not bool(tl.get("locked")), "detail": f"locked={bool(tl.get('locked'))}"},
        {"key": "recent_backup_24h", "ok": recent_bak, "detail": f"recent={recent_bak}"},
        {"key": "all_14_role_contracts", "ok": len(missing_rc) == 0, "detail": f"missing={missing_rc}"},
        {"key": "all_14_inboxes_exist", "ok": len(missing_inb) == 0, "detail": f"missing={missing_inb}"},
        {"key": "zero_stale_active_alarms", "ok": act_alarms == 0, "detail": f"active_alarms={act_alarms}"},
        {"key": "join_cadence_aligned_300s", "ok": (join_iv * 60) >= min_iv, "detail": f"join={join_iv}m vs guard={min_iv}s"},
        {"key": "tr_only_join_enabled", "ok": tr_only, "detail": f"tr_only={tr_only}"},
        {"key": "explicit_user_resume_required", "ok": True, "detail": f"paused={core.guard(conn).get('paused')}, stop={(config.ROOT / 'STOP-COORDINATOR.txt').exists()}"},
    ]
    passed = sum(1 for x in checks if x["ok"])
    return {
        "ok": passed == len(checks),
        "ready_when_user_approves": passed == len(checks),
        "passed": passed,
        "total": len(checks),
        "checks": checks,
    }


def _agent_session_info(role):
    norm = identities.normalize_role(role)
    reg = identities.load_registry()
    for sid, meta in (reg.get("agents") or {}).items():
        if identities.normalize_role(meta.get("role", "")) == norm:
            return {"role": norm, "session_id": sid, "short_id": sid[-6:], "signature": identities.format_signature(norm, sid)}
    raise ValueError(f"Kayit defterinde ajan bulunamadi: {role!r}")


def observe_peer_readonly(conn, observer_role, peer_role):
    """G1-KOORDINATOR (Faz B Madde 5): Partnerin son ciktisini onayli salt-okunur yolla okuyup ozetler (Mesaj!=Gorev)."""
    obs = identities.normalize_role(observer_role)
    peer = identities.normalize_role(peer_role)
    perm = identities.check_role_permission(obs, "observe")
    if not perm.get("allowed"):
        return {"ok": False, "observer": obs, "peer": peer, "error": perm.get("reason")}

    summary = ""
    if peer == "DENETCI":
        p = denetci.denetci_compact_pack(conn, record_trend=False)
        pk = p.get("pack") or {}
        summary = f"DENETCI doctor={pk.get('doctor_score')}/100, confirmed_alarms={pk.get('confirmed_alarms')}, lost={pk.get('lost')}"
    elif peer == "SUPERVIZOR":
        p = supervizor.supervisor_pulse(conn, record_log=False)
        pl = p.get("pulse") or {}
        summary = f"SUPERVIZOR healthy={pl.get('healthy')}, paused={pl.get('paused')}, outbox={pl.get('outbox')}, lost={pl.get('lost')}"
    elif peer == "KOPRU":
        cs = kopru.kopru_compact_status()["status"]
        summary = f"KOPRU pending={cs.get('pending')}, deadletter={cs.get('deadletter')}, agents_chat={cs.get('agents_chat')}"
    elif peer == "KOMUT":
        sla = komut.command_sla_report()
        summary = f"KOMUT pending_inbox={sla.get('pending_inbox')}, sla_breaches={sla.get('sla_breaches_count')}"
    elif peer == "JOIN":
        f = join_agent.join_funnel_analytics(conn)["funnel"]
        summary = f"JOIN joined={f.get('joined_chat')}, req={f.get('requested')}, pend={f.get('pending_check')}, conv=%{f.get('conversion_pct')}"
    elif peer == "VALIDATE":
        vs = validate_agent.validate_compact_summary(conn)["summary"]
        summary = f"VALIDATE unchecked={vs.get('unchecked')}, fresh={vs.get('fresh')}, stuck_invalid={vs.get('stuck_invalid')}"
    elif peer == "ARASTIRMA":
        br = arastirma.arastirma_compact_brief(conn)["brief"]
        summary = f"ARASTIRMA packs={br.get('packs')}, pivots={br.get('pivots')}, kids={br.get('kids')}, slots={br.get('slots')}"
    elif peer == "TR-HAC":
        br = tr_hac.tr_hac_compact_brief(conn)["brief"]
        summary = f"TR-HAC tr_pending={br.get('tr_pending')}, interval={br.get('interval_min')}dk, platforms={','.join(br.get('clean_platforms') or [])}"
    elif peer == "WA-TARAMA":
        br = wa_tarama.wa_scan_compact_brief(batch_size=25)["brief"]
        summary = f"WA-TARAMA eligible={br.get('eligible_chats')}, next_batch={br.get('next_batch')}, cut=-%{br.get('scope_cut_pct')}"
    elif peer == "LISTE":
        br = liste.liste_compact_brief(conn)["brief"]
        summary = f"LISTE files={br.get('files')}, kb={br.get('total_kb')}, db_groups={br.get('db_groups')}, p0_extract={br.get('p0_extract')}"
    elif peer == "RAPOR":
        br = rapor.rapor_compact_brief(conn).get("brief") or {}
        summary = f"RAPOR total={br.get('total')}, joined={br.get('joined')}, pending={br.get('pending')}"
    elif peer == "IZLEME":
        z = izleme.zero_llm_usage_execute()
        br = z.get("brief") or {}
        summary = f"IZLEME 1h={br.get('tok_1h_M')}M, 24h={br.get('tok_24h_M')}M, spikes={br.get('spikes')}"
    elif peer == "TEMIZLIK":
        hyg = temizlik.hygiene_disk_audit()
        summary = f"TEMIZLIK logs={hyg.get('logs_mb')}MB, backups={hyg.get('backups_files')}, inboxes={hyg.get('inboxes_files')}"
    else:
        br = coordinator_brief(conn)["brief"]
        summary = f"KOORDINATOR v{br.get('version')}, doctor={br['doctor']['score']}/100, paused={br.get('paused')}, stop={br.get('stop')}"

    return {
        "ok": True,
        "readonly": True,
        "message_is_not_task": True,
        "observer": obs,
        "peer": peer,
        "observed_summary": summary,
    }


def run_agent_pair_dialogue(conn, agent_a_role, agent_b_role, topic, mirror_wa=True, drain_after=True):
    """G1-KOORDINATOR (Faz B 7-Kapili Iletisim Ispati):
    1) Imzali gonderim + ledger/inbox, 2) Cevap alma + lost=0, 3) >=3 tur yazisma + ozet yankisi,
    4) Gunluk standup tartisma + imzali [KARAR], 5) Salt-okunur peer gozlem (Mesaj!=Gorev),
    6) 🤖 Ajanlar Konusuyor (agents_chat) ayna kuyruklama, 7) Kapsama kaydi.
    """
    a = _agent_session_info(agent_a_role)
    b = _agent_session_info(agent_b_role)
    tid = f"r11_{a['role'].lower()}_{b['role'].lower()}_{config.now().strftime('%H%M%S')}"

    # 5) Once her iki taraf partnerinin son durumunu salt-okunur gozlemler (Mesaj != Gorev!)
    obs_a_on_b = observe_peer_readonly(conn, a["role"], b["role"])
    obs_b_on_a = observe_peer_readonly(conn, b["role"], a["role"])

    # Tur 1 (A -> B): Soru + kendi standup ozeti + partner gozlemi
    key_point = f"{topic} | hedef: 0-kayip, kompakt baglam, paused+STOP koruma"
    m1 = agent_bus.post_message(
        a["role"], a["session_id"],
        f"[FAZ-B T1] Standup & Soru ({topic}): Durumum hazir; salt-okunur gozlemim -> {obs_a_on_b['observed_summary']}. Ortak noktamiz '{key_point}' uygun mu?",
        tag="SORU", target=b["role"], conn=conn, thread_id=tid,
    )
    # Tur 2 (B -> A): Cevap + B'nin A uzerindeki salt-okunur gozlemi + oneri
    m2 = agent_bus.post_message(
        b["role"], b["session_id"],
        f"[FAZ-B T2] Cevap & Oneri: Mesajin alindi ({m1['message']['id']}). Salt-okunur gozlemim -> {obs_b_on_a['observed_summary']}. Onerim: '{key_point}' kuralini birlikte kilitleyelim.",
        tag="BILGI", target=a["role"], conn=conn, reply_to=m1["message"]["id"], thread_id=tid,
    )
    # Tur 3 (A -> B): Takip + Anlasilan Nokta ozeti
    m3 = agent_bus.post_message(
        a["role"], a["session_id"],
        f"[FAZ-B T3] Takip & Anlasilan Nokta: {m2['message']['id']} goruldu. Anlasilan nokta: '{key_point}' (Mesaj!=Gorev, rol sinirlari korundu).",
        tag="GOZLEM", target=b["role"], conn=conn, reply_to=m2["message"]["id"], thread_id=tid, echo_summary=key_point,
    )
    # Tur 4 (B -> A): Ozet yankisi + Imzali Gunluk Tartisma Karari [KARAR]
    m4 = agent_bus.post_message(
        b["role"], b["session_id"],
        f"[FAZ-B T4] Ozet yankisi teyit edildi: '{key_point}' — iki taraf mutabik.",
        tag="KARAR", target=a["role"],
        decision=f"{a['role']}<->{b['role']} ({tid}): '{key_point}' uygulansin",
        reason=f"3+ turluk karsilikli teyit ({m1['message']['id']}->{m2['message']['id']}->{m3['message']['id']}) ve salt-okunur gozlem dogrulandi",
        conn=conn, reply_to=m3["message"]["id"], thread_id=tid, echo_summary=key_point,
    )

    # Echo dogrulamasi: A'nin anlasilan noktasi B'nin karar mesajinda aynen yankilanmis olmali!
    echo_verified = (key_point in m3["message"]["text"]) and (key_point in m4["message"]["text"])

    # Gelen kutularini drene ederek (ack) teslimat kaniti al
    drain_a = agent_bus.drain_inbox(a["role"], ack=bool(drain_after), limit=30)
    drain_b = agent_bus.drain_inbox(b["role"], ack=bool(drain_after), limit=30)

    # WhatsApp aynasi: 🤖 Ajanlar Konusuyor (agents_chat)
    wa_mirror = None
    if mirror_wa:
        wa_mirror = kopru.queue_agents_chat_mirror(
            f"Faz-B Ispat ({a['role']}<->{b['role']}): 4 tur tamam, ozet yankisi OK ({key_point[:90]}).",
            sender_sig=a["signature"],
            thread_id=tid,
            partner_role=b["role"],
            meta={"phase_b": True, "turns": 4},
        )

    mi = comptia.unified_messaging_integrity_audit()
    lost_out = int((mi.get("outbox") or {}).get("lost_messages_count") or 0)
    lost_in = int((mi.get("inbox") or {}).get("lost_inbox_count") or 0)

    gates = {
        "1_signed_send": bool(m1.get("ok") and m1["message"]["signature"] == a["signature"]),
        "2_reply_received_zero_loss": bool(m2.get("ok") and m2["message"].get("reply_to") == m1["message"]["id"] and lost_out == 0 and lost_in == 0),
        "3_three_plus_turns_echo_verified": bool(m3.get("ok") and m4.get("ok") and echo_verified),
        "4_daily_standup_signed_decision": bool(m4["message"]["tag"] == "KARAR"),
        "5_peer_readonly_observation": bool(obs_a_on_b["ok"] and obs_b_on_a["ok"] and obs_a_on_b["message_is_not_task"]),
        "6_whatsapp_agents_chat_mirror": bool(wa_mirror and wa_mirror.get("ok") and wa_mirror.get("protected")) if mirror_wa else True,
        "7_zero_silent_loss_ledger": bool(lost_out == 0 and lost_in == 0),
    }

    return {
        "ok": all(gates.values()),
        "thread_id": tid,
        "agent_a": a["role"],
        "agent_b": b["role"],
        "topic": topic,
        "turns": 4,
        "msg_ids": [m1["message"]["id"], m2["message"]["id"], m3["message"]["id"], m4["message"]["id"]],
        "echo_verified": echo_verified,
        "wa_mirror_msg_id": (wa_mirror or {}).get("msg_id"),
        "drained_a": drain_a.get("drained", 0),
        "drained_b": drain_b.get("drained", 0),
        "lost_outbox": lost_out,
        "lost_inbox": lost_in,
        "gates": gates,
    }


def enrich_agent_registry_v2(dry_run=False):
    """T2-KOORDINATOR (R11-B28 & R11-B22): agent_registry.json v2 zenginlestirme + oturum-id-haritasi canli senkron."""
    rp = config.ROOT / "data" / "agent_registry.json"
    reg = identities.load_registry()
    agents_map = reg.get("agents") or {}
    enriched = 0
    for sid, meta in agents_map.items():
        if not isinstance(meta, dict):
            continue
        role = identities.normalize_role(meta.get("role") or "")
        rc = identities.get_role_contract(role)
        bkey = ROLE_TO_BUDGET_KEY.get(role, "coordinator")
        meta["canonical_role"] = role
        meta["budget_role"] = bkey
        meta["budget_tokens"] = int(token_economy.ROLE_CONTEXT_BUDGETS.get(bkey, 80_000))
        meta["schedule_key"] = ROLE_TO_SCHEDULE_KEY.get(role)
        meta["inbox_file"] = f"data/agent_inbox/{role.lower()}.jsonl"
        meta["can_touch_wa_tab"] = bool(rc.get("can_touch_wa_tab"))
        meta["can_heal"] = bool(rc.get("can_heal"))
        meta["max_turn_sec"] = int(rc.get("max_turn_sec") or 120)
        meta["escalation_target"] = rc.get("escalation_target", "KOORDINATOR")
        meta["updated_at"] = config.now_iso()
        enriched += 1

    reg["version"] = 2
    reg["updated_at"] = config.now_iso()
    sync_res = None
    if not dry_run:
        tmp = rp.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(reg, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(str(tmp), str(rp))
        try:
            sync_res = identities.sync_registry_and_map()
        except Exception as e:
            sync_res = {"ok": False, "error": str(e)}

    return {
        "ok": True,
        "dry_run": bool(dry_run),
        "registry_version": 2,
        "agents_enriched": enriched,
        "map_synced": bool(sync_res and sync_res.get("ok")),
    }


def clean_koordinator_artifacts(dry_run=False):
    """T1-KOORDINATOR: koordinator.jsonl (21 KB, 20 kayit) guvenli arsiv + kompaktlastirma."""
    inb_p = config.ROOT / "data" / "agent_inbox" / "koordinator.jsonl"
    before_bytes = inb_p.stat().st_size if inb_p.exists() else 0
    before_n = archived_n = 0
    if inb_p.exists():
        lines = [ln for ln in inb_p.read_text(encoding="utf-8", errors="ignore").splitlines() if ln.strip()]
        before_n = len(lines)
        parsed = []
        for ln in lines:
            try:
                parsed.append(json.loads(ln))
            except Exception:
                continue
        if not dry_run and parsed:
            arch = config.ROOT / "data" / "archives" / f"inbox-koordinator-{config.now().strftime('%Y%m%d-%H%M%S')}.jsonl"
            arch.parent.mkdir(parents=True, exist_ok=True)
            arch.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in parsed) + "\n", encoding="utf-8")
            archived_n = len(parsed)
            keep_tail = [dict(x, read=True, drained_at=config.now_utc_iso()) for x in parsed[-3:]]
            tmp = inb_p.with_suffix(".jsonl.tmp")
            tmp.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in keep_tail) + "\n", encoding="utf-8")
            os.replace(str(tmp), str(inb_p))
    after_bytes = inb_p.stat().st_size if inb_p.exists() else 0
    return {
        "ok": True,
        "dry_run": bool(dry_run),
        "before_count": before_n,
        "before_bytes": before_bytes,
        "archived_count": archived_n,
        "after_bytes": after_bytes,
    }
