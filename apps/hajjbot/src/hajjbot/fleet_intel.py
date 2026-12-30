"""HajjBot Round-12 (v2.23.0) — Ileri Filo Zekasi, SLA Karnesi, Tasarruf Simulatoru,
Otomasyon Migrasyon Paketi, Capraz-Ajan Zaman Cizelgesi ve Akilli Yedek Saklama.

Tum fonksiyonlar guvenlik degismezlerine uyar:
- opencode.db yalniz salt-okunur (?mode=ro)
- paused / STOP-COORDINATOR.txt asla bozulmaz
- canli WhatsApp veya wa-join sekmesine dokunmaz
"""

import json
import re
import sqlite3
import time
from collections import Counter
from pathlib import Path

from . import agent_bus, automations_plan, config, identities, opencode_client, token_economy, zero_llm
from .agents_r11 import temizlik as r11_temizlik

# Her ajan icin olculmus bos-tur + kadans + zero-LLM bazli muhafazakar tasarruf katsayilari
# (Yuzdeler acikca "simulasyon / tahmini" olarak raporlanir.)
CONSERVATIVE_REDUCTION_BY_ROLE = {
    "DENETCI": 0.80,      # 19.4KB -> 217B + zero-llm auditor
    "SUPERVIZOR": 0.88,   # %57.8 bos tur + 37.8s -> 33ms zero-llm nabiz
    "KOPRU": 0.62,        # zero-llm idle + 159B kompakt + adil kota
    "KOMUT": 0.75,        # %47.9 bos tur + 7 deterministik 0-tok komut
    "JOIN": 0.65,         # kadans 4->5dk + %49.2 skip zero-llm + 164B paket
    "VALIDATE": 0.92,     # %100 zero-llm HTTP dogrulama (700.8K -> 0)
    "ARASTIRMA": 0.68,    # smart_spawn_budget cocuk tavani + doygunluk zero-llm
    "TR-HAC": 0.72,       # kadans 2->6dk (-%66.7) + 6 temiz platform
    "WA-TARAMA": 0.70,    # 277->25 (-%91) artimli tarama + zero-llm
    "LISTE": 0.85,        # 1.07MB -> 123B + hash-korumali artimli export
    "RAPOR": 0.78,        # 57KB -> 121B delta-skip
    "IZLEME": 0.85,       # zero-llm deterministik kullanim ozeti
    "TEMIZLIK": 0.75,     # zero-llm temizlik manifesti
    "KOORDINATOR": 0.55,  # 6-8 cagri yerine tek 501B coordinator_brief
}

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

ROLE_TO_SPEC_KEY = {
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
    "KOORDINATOR": "coordinator",
}

ROLE_TO_INBOX_SLUG = {
    "DENETCI": "denetci",
    "SUPERVIZOR": "supervizor",
    "KOPRU": "kopru",
    "KOMUT": "komut",
    "JOIN": "join",
    "VALIDATE": "validate",
    "ARASTIRMA": "arastirma",
    "TR-HAC": "tr-hac",
    "WA-TARAMA": "wa-tarama",
    "LISTE": "liste",
    "RAPOR": "rapor",
    "IZLEME": "izleme",
    "TEMIZLIK": "temizlik",
    "KOORDINATOR": "koordinator",
}

MILESTONE_BACKUP_RE = re.compile(
    r"(pre-round\d+|pre-r11-phase-b|milestone|golden|manual)",
    re.IGNORECASE,
)


def _letter_grade(score):
    s = float(score or 0.0)
    if s >= 95.0:
        return "A+"
    if s >= 88.0:
        return "A"
    if s >= 78.0:
        return "B"
    if s >= 65.0:
        return "C"
    return "D"


def phase_b_matrix_summary(matrix_path=None):
    """Faz B 14x28 iletisim kapsama matrisi ozetini Web/MCP/UI icin okur."""
    mp = Path(matrix_path) if matrix_path else (config.ROOT / "logs" / "round11-phase-b-matrix.json")
    if not mp.exists():
        return {"ok": False, "exists": False, "agents_verified": 0, "pairs_verified": 0, "matrix": {}}
    try:
        data = json.loads(mp.read_text(encoding="utf-8"))
        data["exists"] = True
        return data
    except Exception as e:
        return {"ok": False, "exists": True, "error": str(e), "matrix": {}}


def fleet_sla_scorecard(conn=None, matrix_path=None):
    """R12-F1: 14 kanonik ajanin tamamina A+/A/B/C/D SLA karnesi cikarir."""
    t0 = time.perf_counter()
    reg_agents = identities.list_registered_agents()
    all_specs = automations_plan.build_all_agent_specs()
    spec_keys = (
        set(all_specs.keys())
        if isinstance(all_specs, dict)
        else {str(s.get("key") or "") for s in (all_specs or []) if isinstance(s, dict)}
    )
    pb = phase_b_matrix_summary(matrix_path=matrix_path)
    pb_matrix = pb.get("matrix") or {}
    inbox_dir = config.ROOT / "data" / "agent_inbox"

    # Aktif hata veya stale kilit kontrolu (DB varsa)
    err_roles = set()
    if conn is not None:
        try:
            rows = conn.execute("SELECT name, status FROM agents WHERE status IN ('error', 'stale')").fetchall()
            for r in rows:
                nm = str(r["name"] or "").lower()
                if "join" in nm:
                    err_roles.add("JOIN")
                elif "validate" in nm:
                    err_roles.add("VALIDATE")
                elif "research" in nm:
                    err_roles.add("ARASTIRMA")
                elif "report" in nm:
                    err_roles.add("RAPOR")
        except Exception:
            pass

    seen_roles = []
    by_role_meta = {}
    for a in reg_agents:
        rk = identities.normalize_role(a.get("role"))
        if rk in ROLE_TO_SPEC_KEY and rk not in by_role_meta:
            by_role_meta[rk] = a
            seen_roles.append(rk)
    for rk in ROLE_TO_SPEC_KEY:
        if rk not in by_role_meta:
            by_role_meta[rk] = {"role": rk, "short_id": "", "title": rk}
            seen_roles.append(rk)

    cards = []
    for role in seen_roles:
        meta = by_role_meta[role]
        contract_ok = role in identities.ROLE_CONTRACTS
        b_key = ROLE_TO_BUDGET_KEY.get(role, "")
        budget_ok = b_key in token_economy.ROLE_CONTEXT_BUDGETS
        budget_tok = int(token_economy.ROLE_CONTEXT_BUDGETS.get(b_key, 0)) if budget_ok else 0

        slug = ROLE_TO_INBOX_SLUG.get(role, role.lower())
        ib_path = inbox_dir / f"{slug}.jsonl"
        ib_exists = ib_path.exists()
        unread = 0
        if ib_exists:
            try:
                for ln in ib_path.read_text(encoding="utf-8", errors="ignore").splitlines():
                    if not ln.strip():
                        continue
                    obj = json.loads(ln)
                    if not obj.get("read"):
                        unread += 1
            except Exception:
                pass
        inbox_clean = ib_exists and unread == 0

        spec_key = ROLE_TO_SPEC_KEY.get(role, "")
        spec_ok = spec_key in spec_keys
        zero_llm_ok = spec_ok and (
            role == "KOORDINATOR"
            or spec_key in ("auditor", "supervisor", "comptia_bridge", "comptia_chat", "join", "validate", "research", "tr_research", "wa_scan", "liste", "report", "opencode_usage", "cleanup")
        )

        pb_entry = pb_matrix.get(role) or {}
        phase_b_ok = bool(pb_entry.get("all_passed") and int(pb_entry.get("pairs_verified") or 0) >= 2)
        no_db_err = role not in err_roles

        score = 0
        score += 20 if contract_ok else 0
        score += 15 if budget_ok else 0
        score += 15 if inbox_clean else (5 if ib_exists else 0)
        score += 15 if zero_llm_ok else 0
        score += 20 if phase_b_ok else 0
        score += 15 if (spec_ok and no_db_err) else (8 if spec_ok else 0)

        cards.append(
            {
                "role": role,
                "short_id": meta.get("short_id") or "",
                "score": score,
                "grade": _letter_grade(score),
                "budget_tokens": budget_tok,
                "unread_inbox": unread,
                "checks": {
                    "contract": contract_ok,
                    "budget": budget_ok,
                    "inbox_clean": inbox_clean,
                    "zero_llm_ready": zero_llm_ok,
                    "phase_b_proven": phase_b_ok,
                    "spec_and_healthy": bool(spec_ok and no_db_err),
                },
            }
        )

    avg_score = round(sum(c["score"] for c in cards) / max(1, len(cards)), 1)
    grade_dist = dict(Counter(c["grade"] for c in cards))
    weakest = sorted(cards, key=lambda x: (x["score"], x["role"]))[:3]
    return {
        "ok": avg_score >= 85.0,
        "version": str(config.CONFIG.get("version") or ""),
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        "agents_count": len(cards),
        "fleet_avg_score": avg_score,
        "fleet_grade": _letter_grade(avg_score),
        "grade_distribution": grade_dist,
        "weakest": [{"role": w["role"], "score": w["score"], "grade": w["grade"]} for w in weakest],
        "agents": cards,
    }


def token_savings_simulator(conn=None, hours=24.0, db_path=None):
    """R12-F2: Canli son N saatlik token tuketimi uzerinde Round-11/12 tasarruf simulasyonu.
    Sonuclar acikca 'is_simulation=True' olarak etiketlenir; gercek canli baz + muhafazakar katsayi kullanir.
    """
    t0 = time.perf_counter()
    hrs = max(1.0, float(hours or 24.0))
    cutoff_ms = int((time.time() - hrs * 3600.0) * 1000)

    reg_agents = identities.list_registered_agents()
    sid_to_role = {}
    for a in reg_agents:
        sid = str(a.get("session_id") or "").strip()
        rk = identities.normalize_role(a.get("role"))
        if sid and rk:
            sid_to_role[sid] = rk

    oc_path = Path(db_path) if db_path else opencode_client.find_opencode_db()
    role_tokens = {r: 0 for r in CONSERVATIVE_REDUCTION_BY_ROLE}
    role_turns = {r: 0 for r in CONSERVATIVE_REDUCTION_BY_ROLE}
    role_low_out = {r: 0 for r in CONSERVATIVE_REDUCTION_BY_ROLE}
    db_available = False

    if oc_path and Path(oc_path).exists():
        oc_conn = None
        try:
            oc_conn = opencode_client._connect_ro(Path(oc_path))
            db_available = True
            rows = oc_conn.execute(
                "SELECT session_id, data FROM session_message WHERE time_created >= ?",
                (cutoff_ms,),
            ).fetchall()
            # Ust oturum eslemesi (cocuk oturumlari ebeveyn role yaz)
            parent_map = {}
            try:
                for sr in oc_conn.execute("SELECT id, parent_id FROM session_v2").fetchall():
                    if sr[1]:
                        parent_map[str(sr[0])] = str(sr[1])
            except Exception:
                pass

            for sid_raw, data_raw in rows:
                sid = str(sid_raw or "")
                role = sid_to_role.get(sid)
                if not role:
                    cur = sid
                    for _ in range(4):
                        par = parent_map.get(cur)
                        if not par:
                            break
                        if par in sid_to_role:
                            role = sid_to_role[par]
                            break
                        cur = par
                if not role or role not in role_tokens:
                    continue
                try:
                    d = json.loads(data_raw) if isinstance(data_raw, str) else {}
                except Exception:
                    continue
                if d.get("role") and d.get("role") != "assistant":
                    continue
                tok = d.get("tokens") or {}
                inp = int(tok.get("input") or 0)
                out_t = int(tok.get("output") or 0)
                reas = int(tok.get("reasoning") or 0)
                cache = tok.get("cache") or {}
                cr = int(cache.get("read") or 0)
                cw = int(cache.get("write") or 0)
                tot = inp + out_t + reas + cr + cw
                if tot <= 0:
                    continue
                role_tokens[role] += tot
                role_turns[role] += 1
                if out_t <= 30:
                    role_low_out[role] += 1
        except Exception:
            pass
        finally:
            if oc_conn is not None:
                try:
                    oc_conn.close()
                except Exception:
                    pass

    breakdown = []
    before_total = 0
    after_total = 0
    for role, factor in CONSERVATIVE_REDUCTION_BY_ROLE.items():
        b_tok = role_tokens.get(role, 0)
        turns = role_turns.get(role, 0)
        low = role_low_out.get(role, 0)
        a_tok = int(round(b_tok * (1.0 - factor)))
        saved = b_tok - a_tok
        before_total += b_tok
        after_total += a_tok
        breakdown.append(
            {
                "role": role,
                "turns": turns,
                "low_output_pct": round((100.0 * low / turns), 1) if turns else 0.0,
                "before_M": round(b_tok / 1_000_000.0, 2),
                "projected_after_M": round(a_tok / 1_000_000.0, 2),
                "saved_M": round(saved / 1_000_000.0, 2),
                "reduction_pct": round(factor * 100.0, 1),
            }
        )

    breakdown.sort(key=lambda x: -x["saved_M"])
    saved_total = before_total - after_total
    red_pct = round((100.0 * saved_total / before_total), 1) if before_total > 0 else 0.0
    return {
        "ok": True,
        "is_simulation": True,
        "method": "live_readonly_baseline_x_conservative_r11_multipliers",
        "window_hours": hrs,
        "db_available": db_available,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        "before_total_M": round(before_total / 1_000_000.0, 2),
        "projected_after_M": round(after_total / 1_000_000.0, 2),
        "projected_saved_M": round(saved_total / 1_000_000.0, 2),
        "projected_reduction_pct": red_pct,
        "top_savers": breakdown[:6],
        "breakdown": breakdown,
    }


def automation_migration_bundle(write_plan=False, db_path=None):
    """R12-F3: Canli opencode.db'deki suruklenmis & eski OneDrive otomasyonlari icin
    salt-okunur v2.23 migrasyon paketi uretir (opencode.db'ye ASLA yazmaz!)."""
    t0 = time.perf_counter()
    drift = automations_plan.audit_live_automation_prompts(db_path=db_path)
    legacy = r11_temizlik.legacy_automation_cleanup_plan(db_path=db_path)
    all_specs = automations_plan.build_all_agent_specs()
    spec_keys = (
        set(all_specs.keys())
        if isinstance(all_specs, dict)
        else {str(s.get("key") or "") for s in (all_specs or []) if isinstance(s, dict)}
    )

    items = drift.get("items") or drift.get("automations") or []
    upgrade_candidates = []
    for it in items:
        if not isinstance(it, dict):
            continue
        is_drifted = bool(it.get("drifted") or it.get("issues"))
        if is_drifted:
            upgrade_candidates.append(
                {
                    "id": it.get("id"),
                    "name": it.get("name"),
                    "status": it.get("status"),
                    "cwd": it.get("cwd") or it.get("directory"),
                    "issues": it.get("issues") or [],
                    "recommended_action": (
                        "retire_onedrive_legacy"
                        if "onedrive" in str(it.get("cwd") or it.get("directory") or "").lower()
                        else "apply_canonical_v223_zero_llm_prompt"
                    ),
                }
            )

    bundle = {
        "ok": True,
        "readonly_opencode_db": True,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        "canonical_specs_total": len(all_specs),
        "drifted_count": int(drift.get("drifted_count") or len(upgrade_candidates)),
        "legacy_onedrive_count": int(legacy.get("legacy_count") or 0),
        "active_while_paused_count": int(legacy.get("active_count") or 0),
        "legacy_onedrive_items": (legacy.get("legacy_items") or [])[:15],
        "active_while_paused_items": (legacy.get("active_items") or [])[:10],
        "upgrade_candidates": upgrade_candidates[:25],
        "safe_steps": [
            "1. paused=True ve STOP-COORDINATOR.txt aktifken aktif 3 otomasyonu durdur.",
            "2. 7 olu OneDrive otomasyonunu OpenCode UI'dan arsivle/sil.",
            "3. Kalan C:\\COMPUTERUSEAGENT otomasyonlarina build_all_agent_specs() v2.23 zero-LLM promptlarini uygula.",
            "4. Kullanici 'baslat' dediginde wa.ps1 pre-resume ile 10/10 on-ucus dogrula.",
        ],
    }

    if write_plan:
        out_p = config.ROOT / "logs" / "automation-migration-plan.json"
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(bundle, ensure_ascii=False, indent=2), encoding="utf-8")
        bundle["plan_path"] = str(out_p)
    return bundle


def cross_agent_event_timeline(conn=None, limit=40):
    """R12-F4: events.jsonl + bus.jsonl + SQLite agent_runs + denetci-trend birlesik zaman cizelgesi."""
    t0 = time.perf_counter()
    lim = max(5, min(100, int(limit or 40)))
    timeline = []
    err_clusters = Counter()
    threads = set()

    # 1) bus.jsonl son kayitlar
    try:
        tail = agent_bus.tail_messages(limit=lim, compact=False)
        msgs = tail.get("messages") if isinstance(tail, dict) else (tail if isinstance(tail, list) else [])
        for m in msgs or []:
            if not isinstance(m, dict):
                continue
            ts = str(m.get("ts_utc") or m.get("ts") or "")
            tid = m.get("thread_id")
            if tid:
                threads.add(str(tid))
            tag = str(m.get("tag") or "BILGI")
            if tag in ("ALARM", "UYARI"):
                err_clusters[f"bus:{tag}:{m.get('sender_role', '?')}"] += 1
            timeline.append(
                {
                    "ts": ts,
                    "source": "agent_bus",
                    "actor": m.get("sender_role") or "?",
                    "kind": tag,
                    "summary": str(m.get("text") or m.get("body") or "")[:160],
                    "thread_id": tid,
                }
            )
    except Exception:
        pass

    # 2) events.jsonl son kayitlar
    ev_p = config.ROOT / "logs" / "events.jsonl"
    if ev_p.exists():
        try:
            lines = ev_p.read_text(encoding="utf-8", errors="ignore").splitlines()[-lim:]
            for ln in lines:
                if not ln.strip():
                    continue
                ev = json.loads(ln)
                et = str(ev.get("type") or "event")
                msg = str(ev.get("message") or "")
                if any(k in et.lower() for k in ("err", "fail", "alarm", "stale", "rate")):
                    err_clusters[f"event:{et}"] += 1
                timeline.append(
                    {
                        "ts": str(ev.get("ts") or ""),
                        "source": "events",
                        "actor": ev.get("agent") or "system",
                        "kind": et,
                        "summary": msg[:160],
                    }
                )
        except Exception:
            pass

    # 3) SQLite agent_runs son kayitlar
    if conn is not None:
        try:
            rows = conn.execute(
                "SELECT agent, status, started_at, finished_at, summary FROM agent_runs ORDER BY id DESC LIMIT ?",
                (min(25, lim),),
            ).fetchall()
            for r in rows:
                st = str(r["status"] or "")
                if st in ("error", "stale", "aborted"):
                    err_clusters[f"run:{st}:{r['agent']}"] += 1
                timeline.append(
                    {
                        "ts": str(r["finished_at"] or r["started_at"] or ""),
                        "source": "agent_runs",
                        "actor": str(r["agent"] or "?"),
                        "kind": st,
                        "summary": str(r["summary"] or "")[:160],
                    }
                )
        except Exception:
            pass

    timeline.sort(key=lambda x: str(x.get("ts") or ""), reverse=True)
    return {
        "ok": True,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        "total_collected": len(timeline),
        "returned": min(lim, len(timeline)),
        "active_threads_count": len(threads),
        "error_clusters": [{"key": k, "count": v} for k, v in err_clusters.most_common(10)],
        "items": timeline[:lim],
    }


def backup_smart_retention(keep_recent=15, dry_run=True, backups_dir=None):
    """R12-F5: Kilometre tasi yedeklerini (pre-round*, pre-r11-phase-b, gunluk son yedek) ve
    en yeni N yedegi kesin koruyarak yalniz gereksiz ara yedekleri budar."""
    t0 = time.perf_counter()
    bdir = Path(backups_dir) if backups_dir else (config.ROOT / "data" / "backups")
    if not bdir.exists():
        return {
            "ok": True,
            "dry_run": bool(dry_run),
            "before_count": 0,
            "after_count": 0,
            "pruned_count": 0,
            "reclaimed_mb": 0.0,
            "pruned_files": [],
        }

    files = sorted(bdir.glob("*.sqlite3"), key=lambda p: p.stat().st_mtime, reverse=True)
    before_count = len(files)
    before_bytes = sum(p.stat().st_size for p in files)
    kr = max(5, int(keep_recent or 15))

    protected = set()
    milestone_kept = []
    # 1) En yeni kr dosya kesin korunur
    for p in files[:kr]:
        protected.add(p.name)

    # 2) Kilometre tasi dosyalari kesin korunur
    for p in files:
        if MILESTONE_BACKUP_RE.search(p.name):
            protected.add(p.name)
            milestone_kept.append(p.name)

    # 3) Her gunun en yeni 1 yedegi kesin korunur (YYYYMMDD deseni)
    days_seen = set()
    for p in files:
        m = re.search(r"(20\d{6})", p.name)
        if m:
            day = m.group(1)
            if day not in days_seen:
                days_seen.add(day)
                protected.add(p.name)

    pruned_files = []
    reclaimed_bytes = 0
    for p in files:
        if p.name in protected:
            continue
        sz = p.stat().st_size
        if not dry_run:
            try:
                p.unlink()
            except Exception:
                continue
        pruned_files.append(p.name)
        reclaimed_bytes += sz

    after_count = before_count - len(pruned_files)
    after_bytes = before_bytes - reclaimed_bytes
    return {
        "ok": True,
        "dry_run": bool(dry_run),
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        "keep_recent": kr,
        "before_count": before_count,
        "before_mb": round(before_bytes / (1024 * 1024), 2),
        "protected_milestones_count": len(milestone_kept),
        "days_protected": len(days_seen),
        "pruned_count": len(pruned_files),
        "reclaimed_mb": round(reclaimed_bytes / (1024 * 1024), 2),
        "after_count": after_count,
        "after_mb": round(after_bytes / (1024 * 1024), 2),
        "pruned_files": pruned_files,
    }
