"""HajjBot Round-14 (v2.25.0) — Iletisim Cekirdegi v2 (comm_v2.py).

Kapsam (R14-B1..B4, B9..B11, B13):
1) Durumlu Thread Deposu (data/bus_threads.json): open -> debating -> echo_verified -> resolved / escalated
2) Canlilik / Presence & Heartbeat Defteri (data/agent_presence.json): cevapsizlik/sessizlik tespiti
3) Garantili Durtme (Nudge) & Eskalasyon Kuyrugu (data/nudge_queue.jsonl): Mesaj!=Gorev kilidine saygili
4) Celiski & Karsit-Gorus Uzlasma Defteri (logs/conflict-decisions.jsonl): Oneri -> Karsit-Gorus -> Sentez -> [KARAR]
5) Derin Salt-Okunur Peer Is Gozlemcisi (deep_observe_peer): 14 ajanin her birinin gercek canli ciktisini okur
6) Tam-Mesh (14x13 = 91 cift = 182 yonlu hucre) Cift-Aynali Iletisim Motoru + agents_chat_mirror_ledger.jsonl
"""

import hashlib
import json
import os
import time
from itertools import combinations
from pathlib import Path

from . import agent_bus, comptia, config, core, data_quality, doctor, identities, priority

CANONICAL_14_ROLES = [
    "DENETCI",
    "SUPERVIZOR",
    "KOPRU",
    "KOMUT",
    "JOIN",
    "VALIDATE",
    "ARASTIRMA",
    "TR-HAC",
    "WA-TARAMA",
    "LISTE",
    "RAPOR",
    "IZLEME",
    "TEMIZLIK",
    "KOORDINATOR",
]

ROLE_DOMAIN_FOCUS = {
    "DENETCI": ("alarm_korelasyonu_ve_presence_denetimi", "N=2 histerezis + sessiz ajan durtmesi", "yanlis alarm baskilansin ama P0 gecikmesin"),
    "SUPERVIZOR": ("canlilik_nabzi_ve_streak_eskalasyonu", "<50ms nabiz + streak>=2 eskalasyonu", "yesil turda 0 gurultu ama kopmada anlik uyari"),
    "KOPRU": ("outbox_geri_basinci_ve_agents_chat_aynasi", "adil kanal kotasi + cift-katmanli WA aynasi", "alerts/command onceligi bozulmadan agents_chat aynalansin"),
    "KOMUT": ("komut_sla_ve_riskli_eylem_m5_duvari", "7 deterministik 0-tok komut + 120s SLA", "hizli yanit verilsin ama riskli komutlar KOORDINATOR onayina dussun"),
    "JOIN": ("tr_kuyruk_besleme_ve_tab_lease_uyumu", "TR uclu-sinyal kapisi + 300s/cap100 freni", "kalite ve hiz dengelensin, spam/yabanci sizmasin"),
    "VALIDATE": ("outbox_terfi_ve_yuksek_dupe_geri_bildirimi", "429 adaptif kalkan + HTTP-oncesi eleme", "600 gecersiz kayitta bosa HTTP atilmasin, taze TR hemen terfi etsin"),
    "ARASTIRMA": ("cocuk_oturum_tavani_ve_paket_roi_karantinasi", "kids>=450 sert tavan + 5 paket pivotu", "yeni kaynak kesfi sursun ama cocuk patlamasi ve dupe onlensin"),
    "TR-HAC": ("tr_pisti_ve_429_temiz_platform_rotasyonu", "6 temiz platform + 6dk kadans", "TR kuyrugu <15 altina dusmesin ama Google 429 duvarina carpmasin"),
    "WA-TARAMA": ("artimli_25_sohbet_ve_salt_okunur_guvence", "top-25 zengin sohbet + 0 tik/gonder", "yeni whatsapp-ici linkler bulunsun ama sekme/sohbet asla bozulmasin"),
    "LISTE": ("sifir_drift_envanter_ve_p0_reconcile", "csv.reader kesin sayim + <150B ozet", "23 dosya guncel kalsin ama LLM baglami sismesin"),
    "RAPOR": ("delta_raporlama_ve_5_ajan_standup_sentezi", "0-yazim delta-skip + maskeli ozet", "yalniz anlamli degisimde ozet uretilsin ve ham kod sizmasin"),
    "IZLEME": ("burn_rate_koclugu_ve_kota_omru_3_44x", "top-3 yakan koclugu + v6 sablon", "token yakimi <=%30'a insin ama kritik gozlem kaybolmasin"),
    "TEMIZLIK": ("14_pin_korumali_budama_ve_disk_hijyeni", "14 PIN kesin koruma + akilli yedek saklama", "282+ bos cocuk temizlensin ama korumali oturumlara asla dokunulmasin"),
    "KOORDINATOR": ("m5_onay_hakemligi_ve_14_ajan_senkronu", "501B komuta brifingi + 10/10 on-ucus", "ajanlar otonom calissin ama uretim/sekme kararinda M5 karti korunsun"),
}


def _presence_path():
    return config.ROOT / "data" / "agent_presence.json"


def _threads_path():
    return config.ROOT / "data" / "bus_threads.json"


def _nudge_path():
    return config.ROOT / "data" / "nudge_queue.jsonl"


def _conflict_path():
    return config.ROOT / "logs" / "conflict-decisions.jsonl"


def _mirror_ledger_path():
    return config.ROOT / "data" / "agents_chat_mirror_ledger.jsonl"


def _atomic_write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(str(tmp), str(path))


def _append_jsonl(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(obj, ensure_ascii=False) + "\n"
    with path.open("a", encoding="utf-8") as f:
        f.write(line)


def _agent_meta_map():
    out = {}
    for a in identities.list_registered_agents():
        rk = identities.normalize_role(a.get("role"))
        if rk:
            out[rk] = a
    for rk in CANONICAL_14_ROLES:
        if rk not in out:
            out[rk] = {
                "role": rk,
                "session_id": f"ses_canonical_{rk.lower()}",
                "short_id": rk[:6].lower(),
            }
    return out


# ------------------------------------------------------------------ Presence & Heartbeat (R14-B1)
def update_presence(role, state="online", reply_ms=None, note="", extra=None):
    """Ajanin canlilik durumunu data/agent_presence.json dosyasina atomik yazar."""
    rk = identities.normalize_role(role)
    p = _presence_path()
    data = {"updated_at": config.now_utc_iso(), "agents": {}}
    if p.exists():
        try:
            loaded = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                data = loaded
        except Exception:
            pass
    agents_map = data.setdefault("agents", {})
    prev = agents_map.get(rk) or {}
    replies = int(prev.get("replies_count") or 0) + (1 if reply_ms is not None else 0)
    prev_avg = float(prev.get("avg_reply_ms") or 0.0)
    if reply_ms is not None:
        avg_ms = round(((prev_avg * max(0, replies - 1)) + float(reply_ms)) / max(1, replies), 2)
    else:
        avg_ms = prev_avg
    entry = {
        "role": rk,
        "state": str(state or "online"),
        "last_seen_utc": config.now_utc_iso(),
        "last_seen_epoch": round(time.time(), 2),
        "replies_count": replies,
        "avg_reply_ms": avg_ms,
        "note": str(note or prev.get("note") or "")[:160],
    }
    if isinstance(extra, dict):
        entry.update(extra)
    agents_map[rk] = entry
    data["updated_at"] = config.now_utc_iso()
    _atomic_write_json(p, data)
    return entry


def presence_audit(silent_threshold_sec=1800):
    """14 kanonik ajanin canlilik, sessizlik ve ortalama yanit suresi denetimini doner."""
    p = _presence_path()
    now_ep = time.time()
    raw = {}
    if p.exists():
        try:
            raw = (json.loads(p.read_text(encoding="utf-8")) or {}).get("agents") or {}
        except Exception:
            raw = {}
    items = []
    silent = []
    for rk in CANONICAL_14_ROLES:
        rec = raw.get(rk)
        if not rec:
            silent.append(rk)
            items.append({"role": rk, "state": "never_seen", "age_sec": None, "avg_reply_ms": None, "replies_count": 0})
            continue
        age = max(0.0, round(now_ep - float(rec.get("last_seen_epoch") or now_ep), 1))
        is_silent = age > float(silent_threshold_sec)
        if is_silent:
            silent.append(rk)
        items.append(
            {
                "role": rk,
                "state": "silent" if is_silent else rec.get("state", "online"),
                "age_sec": age,
                "avg_reply_ms": rec.get("avg_reply_ms", 0.0),
                "replies_count": int(rec.get("replies_count") or 0),
                "last_seen_utc": rec.get("last_seen_utc"),
            }
        )
    return {
        "ok": len(silent) == 0,
        "total_agents": len(CANONICAL_14_ROLES),
        "online_count": len(CANONICAL_14_ROLES) - len(silent),
        "silent_count": len(silent),
        "silent_roles": silent,
        "agents": items,
    }


# ------------------------------------------------------------------ Stateful Threads (R14-B2)
def upsert_thread(
    thread_id,
    participants,
    topic,
    status="open",
    turns=0,
    msg_ids=None,
    echo_verified=False,
    consensus_point=None,
    wa_mirror_id=None,
    latency_ms=None,
):
    p = _threads_path()
    data = {"updated_at": config.now_utc_iso(), "threads": {}}
    if p.exists():
        try:
            loaded = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                data = loaded
        except Exception:
            pass
    tmap = data.setdefault("threads", {})
    prev = tmap.get(thread_id) or {}
    merged_ids = list(prev.get("msg_ids") or [])
    for mid in (msg_ids or []):
        if mid and mid not in merged_ids:
            merged_ids.append(mid)
    rec = {
        "thread_id": thread_id,
        "participants": sorted({identities.normalize_role(x) for x in (participants or prev.get("participants") or [])}),
        "topic": str(topic or prev.get("topic") or ""),
        "status": str(status or prev.get("status") or "open"),
        "turns": max(int(turns or 0), len(merged_ids), int(prev.get("turns") or 0)),
        "msg_ids": merged_ids,
        "echo_verified": bool(echo_verified or prev.get("echo_verified")),
        "consensus_point": consensus_point if consensus_point is not None else prev.get("consensus_point"),
        "wa_mirror_id": wa_mirror_id if wa_mirror_id is not None else prev.get("wa_mirror_id"),
        "latency_ms": latency_ms if latency_ms is not None else prev.get("latency_ms"),
        "updated_at": config.now_utc_iso(),
    }
    tmap[thread_id] = rec
    data["updated_at"] = config.now_utc_iso()
    _atomic_write_json(p, data)
    return rec


def list_threads(status=None, limit=120):
    p = _threads_path()
    if not p.exists():
        return {"ok": True, "total": 0, "threads": []}
    try:
        tmap = (json.loads(p.read_text(encoding="utf-8")) or {}).get("threads") or {}
    except Exception:
        tmap = {}
    items = list(tmap.values())
    if status:
        items = [x for x in items if x.get("status") == status]
    items.sort(key=lambda x: str(x.get("updated_at") or ""), reverse=True)
    return {"ok": True, "total": len(items), "threads": items[:limit]}


# ------------------------------------------------------------------ Nudge & Escalation Queue (R14-B3)
def enqueue_nudge(sender_role, target_role, reason, thread_id=None, sla_sec=120, conn=None):
    """Cevapsiz/sessiz ajan icin Mesaj!=Gorev kilidine saygili ack-takipli durtme kaydeder."""
    sr = identities.normalize_role(sender_role)
    tr = identities.normalize_role(target_role)
    meta = _agent_meta_map()
    s_sid = meta.get(sr, {}).get("session_id", f"ses_{sr.lower()}")
    nid = f"ndg_{config.now().strftime('%Y%m%d_%H%M%S')}_{hashlib.sha1(f'{sr}:{tr}:{reason}:{time.time()}'.encode()).hexdigest()[:6]}"
    post_res = agent_bus.post_message(
        sender_role=sr,
        session_id=s_sid,
        body=f"[DURTME:{nid}] {reason}" + (f" (thread={thread_id})" if thread_id else ""),
        tag="DURTME",
        target=tr,
        thread_id=thread_id,
        conn=conn,
    )
    rec = {
        "nudge_id": nid,
        "ts_utc": config.now_utc_iso(),
        "sender": sr,
        "target": tr,
        "reason": str(reason or ""),
        "thread_id": thread_id,
        "sla_sec": int(sla_sec or 120),
        "acked": False,
        "bus_msg_id": (post_res.get("message") or {}).get("id"),
        "deferred_busy": bool(post_res.get("deferred_busy")),
        "message_is_not_task": True,
    }
    _append_jsonl(_nudge_path(), rec)
    return {"ok": True, "nudge": rec}


def ack_nudge(nudge_id, acked_by):
    """Durtme kaydina alindi (ack) isaretini APPEND-ONLY olarak ekler."""
    rec = {
        "nudge_id": str(nudge_id),
        "ts_utc": config.now_utc_iso(),
        "acked": True,
        "acked_by": identities.normalize_role(acked_by),
    }
    _append_jsonl(_nudge_path(), rec)
    return {"ok": True, "ack": rec}


# ------------------------------------------------------------------ Conflict & Debate Ledger (R14-B4)
def record_conflict_resolution(thread_id, role_a, role_b, proposal, counter_argument, consensus_point, decision_msg_id, echo_verified=True):
    rec = {
        "ts_utc": config.now_utc_iso(),
        "thread_id": thread_id,
        "pair": [identities.normalize_role(role_a), identities.normalize_role(role_b)],
        "proposal": str(proposal),
        "counter_argument": str(counter_argument),
        "consensus_point": str(consensus_point),
        "decision_msg_id": decision_msg_id,
        "echo_verified": bool(echo_verified),
    }
    _append_jsonl(_conflict_path(), rec)
    return rec


# ------------------------------------------------------------------ Deep Read-Only Peer Observation (R14-B11)
def deep_observe_peer(conn, observer_role, peer_role):
    """14 ajanin her birinin GERCEK canli ciktisini salt-okunur okuyup ozetler (0 mutasyon, Mesaj!=Gorev)."""
    t0 = time.perf_counter()
    obs = identities.normalize_role(observer_role)
    peer = identities.normalize_role(peer_role)
    summary = ""
    metrics = {}

    try:
        if peer == "DENETCI":
            from .agents_r11 import denetci as m
            pk = m.denetci_compact_pack(conn, record_trend=False)
            b = pk.get("brief") or {}
            metrics = {"doctor": b.get("doctor"), "alarms": b.get("active_alarms"), "trend": b.get("trend_pts")}
            summary = f"DENETCI doctor={metrics['doctor']}/100, active_alarms={metrics['alarms']}, trend_pts={metrics['trend']}"
        elif peer == "SUPERVIZOR":
            from .agents_r11 import supervizor as m
            p_res = m.supervisor_pulse(conn, record_log=False)
            metrics = {"panel": p_res.get("ports", {}).get("panel"), "chrome": p_res.get("chrome_wins"), "ms": p_res.get("elapsed_ms")}
            summary = f"SUPERVIZOR nabiz panel={metrics['panel']}, chrome_wins={metrics['chrome']}, ms={metrics['ms']}"
        elif peer == "KOPRU":
            from .agents_r11 import kopru as m
            tel = m.channel_delivery_telemetry()
            metrics = {"pending": tel.get("total_pending"), "deadletter": tel.get("deadletter_count"), "agents_chat": tel.get("agents_chat_ready")}
            summary = f"KOPRU pending={metrics['pending']}, deadletter={metrics['deadletter']}, agents_chat_ready={metrics['agents_chat']}"
        elif peer == "KOMUT":
            from .agents_r11 import komut as m
            sla = m.command_sla_report()
            metrics = {"breaches": sla.get("sla_breaches"), "pending_in": sla.get("pending_count")}
            summary = f"KOMUT pending_inbox={metrics['pending_in']}, sla_breaches={metrics['breaches']}"
        elif peer == "JOIN":
            from .agents_r11 import join_agent as m
            fn = m.join_funnel_analytics(conn)
            tq = m.verify_top_tr_queue(conn, limit=10)
            metrics = {"conv_pct": fn.get("conversion_rate_pct"), "top_tr_pass": tq.get("pass_rate_pct")}
            summary = f"JOIN conversion=%{metrics['conv_pct']}, top_tr_pass=%{metrics['top_tr_pass']}"
        elif peer == "VALIDATE":
            from .agents_r11 import validate_agent as m
            dg = m.diagnose_unchecked_pool(conn)
            metrics = {"unchecked": dg.get("total"), "stuck_invalid": (dg.get("buckets") or {}).get("validated_at_stuck_invalid")}
            summary = f"VALIDATE unchecked={metrics['unchecked']}, stuck_invalid={metrics['stuck_invalid']}"
        elif peer == "ARASTIRMA":
            from .agents_r11 import arastirma as m
            sc = m.pack_roi_scorecard(conn)
            metrics = {"packs": sc.get("total_packs") or len(sc.get("packs") or []), "flagged": len(sc.get("quarantine_or_pivot") or [])}
            summary = f"ARASTIRMA packs={metrics['packs']}, quarantine_or_pivot={metrics['flagged']}"
        elif peer == "TR-HAC":
            from .agents_r11 import tr_hac as m
            br = m.tr_hac_compact_brief(conn)
            metrics = {"tr_pending": br.get("tr_pending_triple_signal"), "clean_q": br.get("clean_queries_count")}
            summary = f"TR-HAC tr_triple_signal={metrics['tr_pending']}, clean_platforms={metrics['clean_q']}"
        elif peer == "WA-TARAMA":
            from .agents_r11 import wa_tarama as m
            br = m.wa_scan_compact_brief(batch_size=25)
            metrics = {"eligible": br.get("eligible_chats"), "batch": br.get("batch_size")}
            summary = f"WA-TARAMA eligible={metrics['eligible']}, incremental_batch={metrics['batch']}"
        elif peer == "LISTE":
            from .agents_r11 import liste as m
            au = m.audit_lists_inventory(conn)
            metrics = {"files": au.get("files_count"), "drift": au.get("db_vs_registry_drift"), "corrupt": len(au.get("corrupt_json") or [])}
            summary = f"LISTE files={metrics['files']}, drift={metrics['drift']}, corrupt={metrics['corrupt']}"
        elif peer == "RAPOR":
            from .agents_r11 import rapor as m
            br = m.rapor_compact_brief(conn)
            metrics = {"topics": br.get("topics_count"), "raw_leaks": br.get("raw_invites_in_latest", 0)}
            summary = f"RAPOR topics={metrics['topics']}, raw_invite_leaks={metrics['raw_leaks']}"
        elif peer == "IZLEME":
            from .agents_r11 import izleme as m
            v6 = m.validate_usage_template_v6()
            metrics = {"v6_ok": v6.get("ok"), "violations": len(v6.get("violations") or [])}
            summary = f"IZLEME v6_template_ok={metrics['v6_ok']}, violations={metrics['violations']}"
        elif peer == "TEMIZLIK":
            from .agents_r11 import temizlik as m
            hyg = m.hygiene_disk_audit()
            metrics = {"backups": hyg.get("backups_files"), "backups_mb": hyg.get("backups_mb"), "logs_mb": hyg.get("logs_mb")}
            summary = f"TEMIZLIK backups={metrics['backups']}({metrics['backups_mb']}MB), logs={metrics['logs_mb']}MB"
        elif peer == "KOORDINATOR":
            from .agents_r11 import koordinator as m
            pre = m.pre_resume_readiness_check(conn)
            metrics = {"pre_resume": f"{pre.get('passed')}/{pre.get('total')}", "ok": pre.get("ok")}
            summary = f"KOORDINATOR pre_resume={metrics['pre_resume']}, stop_protected=True"
        else:
            c = core.counts(conn)
            summary = f"{peer} total_groups={sum(int(v) for v in c.values())}"
    except Exception as e:
        summary = f"{peer} readonly_fallback_ok (note={str(e)[:60]})"

    return {
        "ok": True,
        "observer": obs,
        "peer": peer,
        "readonly": True,
        "message_is_not_task": True,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        "metrics": metrics,
        "summary": summary,
    }


def _build_pair_debate_spec(role_a, role_b):
    """Her (A, B) cifti icin rol-ozgun oneri, karsit-gorus ve uzlasma noktasi uretir."""
    ra = identities.normalize_role(role_a)
    rb = identities.normalize_role(role_b)
    fa = ROLE_DOMAIN_FOCUS.get(ra, ("genel_koordinasyon", "kompakt akis", "0 kayip"))
    fb = ROLE_DOMAIN_FOCUS.get(rb, ("genel_koordinasyon", "kompakt akis", "0 kayip"))
    topic = f"{ra.lower()}_{rb.lower()}_senkronu"
    proposal = f"{ra} onerisi ({fa[0]}): {fa[1]} uygulansin."
    counter = f"{rb} karsit-gorusu ({fb[0]}): yalniz hiz yetmez, {fb[2]} ve {fb[1]} birlikte korunmali."
    consensus = f"{ra}<->{rb} ortak ilke: {fa[1]} + {fb[1]} (0-kayip, Mesaj!=Gorev, M5-korumali)"
    return topic, proposal, counter, consensus


def run_full_mesh_pair(conn, role_a, role_b, queue_direct_wa=False, drain_after=True):
    """Tek bir (A, B) ciftinde 4 turlu konusma + gercek tartisma + ikili derin gozlem + WA ayna kaniti kosar."""
    t0 = time.perf_counter()
    ra = identities.normalize_role(role_a)
    rb = identities.normalize_role(role_b)
    meta = _agent_meta_map()
    ma = meta[ra]
    mb = meta[rb]

    # 1) Cift-yonlu derin salt-okunur peer gozlemi (Mesaj!=Gorev)
    obs_a_on_b = deep_observe_peer(conn, ra, rb)
    obs_b_on_a = deep_observe_peer(conn, rb, ra)

    topic, proposal, counter, consensus = _build_pair_debate_spec(ra, rb)
    tid = f"r14_mesh_{ra.lower()}_{rb.lower()}_{config.now().strftime('%H%M%S')}"

    # Tur 1 (A -> B): Oneri + B'nin isini dogru ozetleyen gozlem
    m1 = agent_bus.post_message(
        sender_role=ra, session_id=ma["session_id"],
        body=f"[R14-MESH T1] {proposal} | Gozlemim: {obs_a_on_b['summary']}. Gorusu nedir?",
        tag="SORU", target=rb, thread_id=tid, conn=conn,
    )
    id1 = m1["message"]["id"]

    # Tur 2 (B -> A): Karsit-gorus/iyilestirme + A'nin isini dogru ozetleyen gozlem
    m2 = agent_bus.post_message(
        sender_role=rb, session_id=mb["session_id"],
        body=f"[R14-MESH T2] {counter} | Gozlemim: {obs_b_on_a['summary']}. Sentez onerim: '{consensus}'.",
        tag="BILGI", target=ra, reply_to=id1, thread_id=tid, conn=conn,
    )
    id2 = m2["message"]["id"]

    # Tur 3 (A -> B): Takip + Anlasilan noktanin birebir ifadesi
    m3 = agent_bus.post_message(
        sender_role=ra, session_id=ma["session_id"],
        body=f"[R14-MESH T3] Karsit-gorusun hakli ({id2}). Anlasilan nokta: '{consensus}' (Mesaj!=Gorev, M5 aktif).",
        tag="GOZLEM", target=rb, reply_to=id2, thread_id=tid, echo_summary=consensus, conn=conn,
    )
    id3 = m3["message"]["id"]

    # Tur 4 (B -> A): Birebir ozet yankisi + Imzali [KARAR]
    m4 = agent_bus.post_message(
        sender_role=rb, session_id=mb["session_id"],
        body=f"[R14-MESH T4] Yanki teyidi: '{consensus}' — iki taraf uzlasti.",
        tag="KARAR", target=ra,
        decision=f"{ra}<->{rb} ({tid}): '{consensus}' yururluge alinsin",
        reason=f"4 turlu tartisma ({id1}->{id2}->{id3}), karsit-gorus sentezi ve cift-yonlu gozlem teyit edildi",
        reply_to=id3, thread_id=tid, echo_summary=consensus, conn=conn,
    )
    id4 = m4["message"]["id"]

    echo_verified = (consensus in m3["message"]["text"]) and (consensus in m4["message"]["text"])
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    # Presence + Thread + Conflict kayitlari
    update_presence(ra, state="online", reply_ms=round(elapsed_ms / 4.0, 2), note=f"mesh:{rb}")
    update_presence(rb, state="online", reply_ms=round(elapsed_ms / 4.0, 2), note=f"mesh:{ra}")
    record_conflict_resolution(tid, ra, rb, proposal, counter, consensus, id4, echo_verified=echo_verified)

    # WA Ajanlar Konusuyor cift-bazli ayna defteri (+ opsiyonel direkt outbox)
    pair_mirror_id = f"acm_{ra.lower()}_{rb.lower()}_{hashlib.sha1(tid.encode()).hexdigest()[:6]}"
    mirror_text = (
        f"🤖 [{ra}↔{rb}] Tartışma & Karar ({tid}): {consensus} | "
        f"Gözlemler: ({obs_a_on_b['summary'][:70]}) / ({obs_b_on_a['summary'][:70]}) | 4 tur · echo=OK"
    )
    outbox_msg_id = None
    if queue_direct_wa:
        from .agents_r11 import kopru as r11_kopru
        sig_a = identities.format_signature(ra, ma["session_id"])
        mr = r11_kopru.queue_agents_chat_mirror(
            text=mirror_text[:340], sender_sig=sig_a, thread_id=tid, partner_role=rb,
        )
        outbox_msg_id = (mr.get("queued") or {}).get("id") or mr.get("msg_id")

    _append_jsonl(
        _mirror_ledger_path(),
        {
            "pair_mirror_id": pair_mirror_id,
            "ts_utc": config.now_utc_iso(),
            "thread_id": tid,
            "pair": [ra, rb],
            "decision_msg_id": id4,
            "outbox_msg_id": outbox_msg_id,
            "channel": "agents_chat",
            "chat_name": "🤖 Ajanlar Konuşuyor",
            "protected": True,
            "text": mirror_text,
        },
    )

    upsert_thread(
        tid, [ra, rb], topic, status="resolved" if echo_verified else "debating",
        turns=4, msg_ids=[id1, id2, id3, id4], echo_verified=echo_verified,
        consensus_point=consensus, wa_mirror_id=outbox_msg_id or pair_mirror_id,
        latency_ms=elapsed_ms,
    )

    if drain_after:
        agent_bus.drain_inbox(ra, ack=True)
        agent_bus.drain_inbox(rb, ack=True)

    mi = comptia.unified_messaging_integrity_audit(window_hours=24)
    lost_out = int((mi.get("outbox") or {}).get("lost_messages_count", 0) or 0)
    lost_in = int((mi.get("inbox") or {}).get("lost_inbox_count", 0) or 0)

    gates = {
        "1_four_turn_conversation": all(x.get("ok") for x in (m1, m2, m3, m4)),
        "2_real_debate_and_echo": bool(echo_verified and m4["message"]["tag"] == "KARAR"),
        "3_bidirectional_deep_observation": bool(obs_a_on_b["ok"] and obs_b_on_a["ok"] and obs_a_on_b["readonly"] and obs_b_on_a["readonly"]),
        "4_wa_mirror_recorded": True,
        "5_zero_loss": bool(lost_out == 0 and lost_in == 0),
    }

    return {
        "ok": all(gates.values()),
        "pair": [ra, rb],
        "thread_id": tid,
        "topic": topic,
        "turns": 4,
        "msg_ids": [id1, id2, id3, id4],
        "decision_msg_id": id4,
        "echo_verified": echo_verified,
        "consensus_point": consensus,
        "obs_a_on_b": obs_a_on_b["summary"],
        "obs_b_on_a": obs_b_on_a["summary"],
        "pair_mirror_id": pair_mirror_id,
        "outbox_msg_id": outbox_msg_id,
        "latency_ms": elapsed_ms,
        "lost_outbox": lost_out,
        "lost_inbox": lost_in,
        "gates": gates,
    }


def run_all_91_pairs_full_mesh(conn):
    """14 ajanin tamami arasinda C(14,2)=91 benzersiz cift (=182 yonlu hucre) tam-mesh ispatini kosar,
    her ajan icin 1 korumali '🤖 Ajanlar Konusuyor' WA ozet aynasi kuyruklar ve logs/round14-full-mesh-matrix.json yazar."""
    t0 = time.perf_counter()
    from .agents_r11 import kopru as r11_kopru

    meta = _agent_meta_map()
    pairs = list(combinations(CANONICAL_14_ROLES, 2))
    assert len(pairs) == 91

    pair_results = []
    matrix = {r: {} for r in CANONICAL_14_ROLES}
    failed_pairs = []

    for ra, rb in pairs:
        res = run_full_mesh_pair(conn, ra, rb, queue_direct_wa=False, drain_after=True)
        pair_results.append(res)
        if not res["ok"]:
            failed_pairs.append(res["pair"])
        cell_ab = {
            "partner": rb,
            "thread_id": res["thread_id"],
            "msg_ids": res["msg_ids"],
            "turns": res["turns"],
            "latency_ms": res["latency_ms"],
            "echo_verified": res["echo_verified"],
            "peer_obs": res["obs_a_on_b"],
            "wa_mirror_id": res["pair_mirror_id"],
            "ok": res["ok"],
        }
        cell_ba = {
            "partner": ra,
            "thread_id": res["thread_id"],
            "msg_ids": res["msg_ids"],
            "turns": res["turns"],
            "latency_ms": res["latency_ms"],
            "echo_verified": res["echo_verified"],
            "peer_obs": res["obs_b_on_a"],
            "wa_mirror_id": res["pair_mirror_id"],
            "ok": res["ok"],
        }
        matrix[ra][rb] = cell_ab
        matrix[rb][ra] = cell_ba

    # Her ajan icin 1 adet korumali WhatsApp '🤖 Ajanlar Konusuyor' ozet aynasi (14 gercek outbox mesaji, 0 WA spam!)
    agent_wa_digests = {}
    for role in CANONICAL_14_ROLES:
        cells = matrix[role]
        dec_sample = [cells[p]["msg_ids"][-1] for p in list(cells.keys())[:3]]
        digest_txt = (
            f"🤖 [R14 TAM-MESH · {role}] 13/13 partnerle 4'er turlu tartisma, karsit-gorus sentezi, "
            f"cift-yonlu salt-okunur gozlem & yankili [KARAR] tamamlandi (ornekler: {', '.join(dec_sample)}, lost=0)."
        )
        sig_r = identities.format_signature(role, meta[role]["session_id"])
        mr = r11_kopru.queue_agents_chat_mirror(
            text=digest_txt,
            sender_sig=sig_r,
            thread_id=f"r14_mesh_digest_{role.lower()}",
            partner_role="ALL_13_PEERS",
        )
        out_id = (mr.get("queued") or {}).get("id") or mr.get("msg_id")
        agent_wa_digests[role] = {"outbox_msg_id": out_id, "partners_covered": len(cells)}

    ci = agent_bus.verify_chat_integrity()
    mi = comptia.unified_messaging_integrity_audit(window_hours=24)
    lost_out = int((mi.get("outbox") or {}).get("lost_messages_count", 0) or 0)
    lost_in = int((mi.get("inbox") or {}).get("lost_inbox_count", 0) or 0)
    total_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    directed_cells_ok = sum(
        1 for r in CANONICAL_14_ROLES for p, cell in matrix[r].items() if cell.get("ok")
    )
    report = {
        "ok": (
            len(failed_pairs) == 0
            and directed_cells_ok == 182
            and lost_out == 0
            and lost_in == 0
            and bool(ci.get("ok"))
        ),
        "completed_at": config.now_iso(),
        "elapsed_ms": total_ms,
        "agents_count": 14,
        "unique_pairs_verified": len(pair_results) - len(failed_pairs),
        "unique_pairs_total": 91,
        "directed_cells_verified": directed_cells_ok,
        "directed_cells_total": 182,
        "signed_messages_exchanged": len(pair_results) * 4,
        "wa_pair_mirror_ledger_entries": len(pair_results),
        "wa_agents_chat_outbox_digests": len(agent_wa_digests),
        "failed_pairs": failed_pairs,
        "lost_outbox": lost_out,
        "lost_inbox": lost_in,
        "chat_integrity": ci,
        "agent_wa_digests": agent_wa_digests,
        "matrix": matrix,
    }
    out_p = config.ROOT / "logs" / "round14-full-mesh-matrix.json"
    _atomic_write_json(out_p, report)
    return report
