# -*- coding: utf-8 -*-
"""Round 5 (v2.17.0) Reproducible Before/After Benchmark Harness (Sifir Yan Etki / Salt-Okunur).

Canli hajjbot.sqlite3 ve opencode.db uzerinde (?mode=ro) gercek sayilarla olcer:
1) Token Ekonomisi: fleet (70.5 KB -> ~3 KB), watchdog (16.7 KB -> ~1.5 KB), delta-hash (-%99.9),
   compact research prompt (-%70+), snapshot trimmer (-%75+), 24sa rol bazli tasarruf projeksiyonu.
2) Outcome Learner: canli DB'deki joined_readonly / already_member / stale_season desen yakalama orani.
3) Zero-LLM Pre-Gate: 6 rolun anlik zero-LLM uygunluk ve tur basi token tasarrufu.
4) Screenshot 14-oturum hiz tahmini: 14 dk -> ~3 sn.
5) Konu-agnostik hazirlik: 4 yerlesik konunun (hac-umre, turkiye-genel, butce, emlak) canli DB eslesmesi ve receteleri.
"""

import json
import sqlite3
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from hajjbot import (  # noqa: E402
    config,
    efficiency,
    identities,
    outcome_learner,
    research,
    screenshot_guard,
    token_economy,
    topics,
    watchdog,
    web,
    zero_llm,
)


def run_benchmark(write_json=False):
    t0 = time.perf_counter()
    dbp = ROOT / "data" / "hajjbot.sqlite3"
    # Sifir canli DB yazimi garantisi: ?mode=ro kaynaktan bellek-ici (:memory:) anlik kopyaya al
    ro_src = sqlite3.connect(dbp.resolve().as_uri() + "?mode=ro", uri=True, timeout=5.0)
    conn = sqlite3.connect(":memory:")
    ro_src.backup(conn)
    ro_src.close()
    conn.row_factory = sqlite3.Row
    try:
        # 1) Payload & Prompt compression measurements
        full_fleet = web.api_fleet(conn)
        comp_fleet = token_economy.compact_fleet_payload(full_fleet)
        delta_fleet_hit = token_economy.delta_envelope("fleet", comp_fleet, since_hash=token_economy.delta_envelope("fleet", comp_fleet)["hash"])

        full_wd = watchdog.check_health(conn)
        comp_wd = token_economy.compact_watchdog_payload(full_wd)

        full_prompt = research.render_agent_prompt("tr-hac-umre", conn=conn)
        comp_prompt = research.render_agent_prompt("tr-hac-umre", conn=conn, compact=True)

        # Realistic accessibility snapshot (6 KB -> trimmed)
        sample_snap = "\n".join(
            [f'  - generic "dekoratif eleman {i} uzun statik aciklama metni"' for i in range(90)]
            + [
                '  - button "Join group" [ref=e12]',
                '  - textbox "Type a message" [ref=e44]',
                '  - button "Submit image" [ref=e55]',
                '  - dialog "Community preview"',
            ]
        )
        trimmed_snap = token_economy.trim_snapshot_text(sample_snap, max_chars=1200)

        def _cmp(before_obj, after_obj):
            b0 = token_economy.payload_bytes(before_obj)
            b1 = token_economy.payload_bytes(after_obj)
            t_b = token_economy.estimate_tokens(before_obj)
            t_a = token_economy.estimate_tokens(after_obj)
            return {
                "before_bytes": b0,
                "after_bytes": b1,
                "before_tokens_est": t_b,
                "after_tokens_est": t_a,
                "reduction_pct": round(100.0 * max(0, b0 - b1) / max(1, b0), 1),
                "compression_x": round(b0 / max(1, b1), 1),
            }

        # 2) Live 24h role token budget
        role_budget = token_economy.measure_role_token_budget(hours=24)

        # 3) Outcome learner on real DB
        om = outcome_learner.compute_outcome_model(conn)
        om["_name_set"] = set(om.get("known_member_names") or [])
        pend_rows = conn.execute("SELECT code, name, hint, note, source FROM groups WHERE status='pending_check'").fetchall()
        flagged_dup = 0
        flagged_ro = 0
        flagged_stale = 0
        for r in pend_rows:
            a = outcome_learner.assess_candidate(dict(r), om)
            if a["likely_already_member"]:
                flagged_dup += 1
            if a["likely_readonly"]:
                flagged_ro += 1
            if a["likely_stale_season"]:
                flagged_stale += 1

        # 4) Zero-LLM gate summary
        zgate = zero_llm.gate_summary(conn)

        # 5) 14-session screenshot plan speed
        cap_spec = screenshot_guard.build_batch_capture_spec()

        # 6) Topics readiness across all 4 built-in topics
        t_ready = topics.evaluate_topic_readiness(conn)

        # 7) Agent P50/P95/P99 latency metrics
        eff_m = efficiency.compute_agent_metrics(conn, recent_limit=60)
        pin_vis = identities.pin_visibility_report()

        res = {
            "ok": True,
            "benchmark_at": config.now_iso(),
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
            "compression": {
                "api_fleet_compact": _cmp(full_fleet, comp_fleet),
                "api_fleet_delta_hit": _cmp(full_fleet, delta_fleet_hit),
                "watchdog_compact": _cmp(full_wd, comp_wd),
                "research_prompt_compact": _cmp(full_prompt, comp_prompt),
                "snapshot_trimmer": _cmp(sample_snap, trimmed_snap["text"]),
            },
            "token_budget_24h": {
                "total_M": role_budget.get("total_M"),
                "avg_tokens_per_turn": role_budget.get("avg_tokens_per_turn"),
                "projected_savings_pct": role_budget.get("projected_savings_pct"),
                "projected_after_M": role_budget.get("projected_after_M"),
                "budget_alarm": role_budget.get("budget_alarm"),
                "sessions": role_budget.get("sessions"),
            },
            "outcome_learner_live": {
                "known_member_names": om["known_member_names_count"],
                "sample_counts": om["sample_counts"],
                "pending_checked": len(pend_rows),
                "pending_duplicate_already_member_caught": flagged_dup,
                "pending_readonly_traps_caught": flagged_ro,
                "pending_stale_season_caught": flagged_stale,
            },
            "zero_llm_gate": {
                "zero_llm_eligible_now": zgate["zero_llm_eligible_now"],
                "zero_llm_ratio_pct": zgate["zero_llm_ratio_pct"],
                "est_tokens_saved_this_cycle": zgate["est_tokens_saved_this_cycle"],
            },
            "screenshot_14_sessions": {
                "targets_count": cap_spec["targets_count"],
                "estimated_total_seconds": cap_spec["estimated_total_seconds"],
                "legacy_gui_seconds": cap_spec["legacy_gui_seconds"],
                "speedup_factor_est": cap_spec["speedup_factor_est"],
            },
            "topics_readiness": t_ready,
            "pin_visibility": {
                "pinned_count": pin_vis["pinned_count"],
                "unpinned_top_sessions_count": pin_vis["unpinned_top_sessions_count"],
                "child_sessions_total": pin_vis["child_sessions_total"],
                "child_archive_candidates_count": pin_vis["child_archive_candidates_count"],
            },
            "agent_latency_sample": [
                {k: a.get(k) for k in ("agent", "total", "p50_duration_sec", "p95_duration_sec", "p99_duration_sec", "skip_rate_pct")}
                for a in (eff_m.get("agents") or [])
                if a.get("agent") in ("join", "validate", "report")
            ],
        }
        from hajjbot import comptia as comptia_mod, reconcile as rec_mod
        ctx_audit = token_economy.session_context_bloat_audit(hours=24)
        b_meta = comptia_mod.bridge_script_meta()
        rec_dry = rec_mod.reconcile_snapshot_to_db(conn, apply=False)
        oi_win = comptia_mod.outbox_integrity_audit(window_hours=24)
        fl_pretty_b = len(json.dumps(full_fleet, ensure_ascii=False, indent=2).encode("utf-8"))
        fl_compact_json_b = len(json.dumps(full_fleet, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
        # Tek-cagri claim-batch vs 6x full prompt + 6x next-research tahmini
        cb_sample = research.claim_research_batch(conn, max_slots=1, compact=True, write_prompt_files=False)
        cb_bytes = token_economy.payload_bytes(cb_sample)
        old_coord_6pack_bytes = token_economy.payload_bytes(full_prompt) * 6 + 6 * 650
        res["ek_context_cache_and_reconcile"] = {
            "mcp_compact_json_bytes": {
                "before_indent2_bytes": fl_pretty_b,
                "after_compact_json_bytes": fl_compact_json_b,
                "reduction_pct": round(100.0 * (fl_pretty_b - fl_compact_json_b) / max(1, fl_pretty_b), 1),
            },
            "research_claim_batch_context": {
                "before_6pack_loop_bytes": old_coord_6pack_bytes,
                "after_single_claim_batch_bytes": cb_bytes,
                "reduction_pct": round(100.0 * (old_coord_6pack_bytes - cb_bytes) / max(1, old_coord_6pack_bytes), 1),
                "speedup_factor": round(old_coord_6pack_bytes / max(1, cb_bytes), 1),
            },
            "bridge_hash_loader_context": {
                "before_raw_bridge_bytes": b_meta.get("bytes", 41520),
                "after_loader_meta_bytes": token_economy.payload_bytes(b_meta),
                "reduction_pct": round(100.0 * (b_meta.get("bytes", 41520) - token_economy.payload_bytes(b_meta)) / max(1, b_meta.get("bytes", 41520)), 1),
                "sha256": b_meta.get("sha256"),
            },
            "session_context_bloat": {
                "critical_rotate_count": ctx_audit.get("critical_rotate_count"),
                "warn_compact_count": ctx_audit.get("warn_compact_count"),
                "dominant_cache_read_pct": ctx_audit.get("dominant_cache_read_pct"),
                "baseline_3926b_model": ctx_audit.get("baseline_3926b_model"),
                "top_3_bloated": [
                    {k: x.get(k) for k in ("short_id", "last_turn_cache_read_K", "tokens_window_M", "status", "title")}
                    for x in (ctx_audit.get("sessions") or [])[:3]
                ],
            },
            "outbox_integrity_24h": {
                "ok": oi_win.get("ok"),
                "window_hours": oi_win.get("window_hours"),
                "lost_messages_count": oi_win.get("lost_messages_count"),
                "historical_resolved_count": oi_win.get("historical_resolved_count"),
                "resolved_baseline_ts": oi_win.get("resolved_baseline_ts"),
            },
            "reconcile_snapshot_dry_run": {
                "ok": rec_dry.get("ok"),
                "snapshot_total_groups": rec_dry.get("snapshot_total_groups"),
                "snapshot_unique_invite_codes": rec_dry.get("snapshot_unique_invite_codes"),
                "exact_code_matches_count": rec_dry.get("exact_code_matches_count"),
                "name_only_candidates_skipped_count": rec_dry.get("name_only_candidates_skipped_count"),
            },
        }
        if write_json:
            outp = ROOT / "logs" / "round5-benchmark.json"
            outp.parent.mkdir(parents=True, exist_ok=True)
            outp.write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return res
    finally:
        conn.close()


if __name__ == "__main__":
    w = "--write" in sys.argv
    print(json.dumps(run_benchmark(write_json=w), ensure_ascii=False, indent=2))
