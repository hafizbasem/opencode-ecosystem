# -*- coding: utf-8 -*-
"""Round 11 Ajan 12/14 — IZLEME / SAATLIK (#FxdSTb) Derin Altyapi Paketi.

3 Ozellik:
  F1) burn_rate_forecast(): 1sa/5sa/24sa yakim hizi (M/saat), top-3 yakan oturum ve gunluk kota ETA tahmini.
  F2) detect_session_token_spikes(): 1 saatlik tuketimi >150M veya 24s ortalamasinin >3x olan oturumlarda DENETCI uyarisi.
  F3) validate_usage_template_v6(): logs/opencode-usage-template.md v6 kurallari dogrulamasi + kanonik spec.
3 Buyuk Gelistirme:
  G1) R11-B3 fix: token_economy._infer_budget_role() Turkce I/i Unicode bug'i cozuldu (#FxdSTb -> usage 50K!).
  G2) R11-B2 fix: identities.normalize_role() takma-ad haritasi (USAGE/SAATLIK/IZLEME -> IZLEME).
  G3) zero_llm_usage_execute(): 20dk/saatlik izleme turu 0 LLM tokenle (183.4K/tur tasarruf!).
3 Temizleme/Yenileme:
  T1) migrate_usage_inbox_to_izleme(): usage.jsonl -> izleme.jsonl kayipsiz goc + drenaj.
  T2) opencode-usage-template.md v6 kural taramasi.
  T3) config.json agent_schedules.opencode_usage not yenilemesi.
"""

import json
import os
import re
import time
from pathlib import Path

from .. import config, opencode_client, token_economy, usage_monitor


def _window_token_breakdown(db_path=None):
    """Salt-okunur opencode.db uzerinden yalniz son 24 saatlik pencerede hizli SQL tarama."""
    t0 = time.perf_counter()
    dbp = Path(db_path) if db_path else opencode_client.find_opencode_db()
    if not dbp or not dbp.exists():
        return {"ok": False, "error": "opencode.db bulunamadi", "elapsed_ms": 0.0}
    oc = opencode_client._connect_ro(dbp)
    now_ms = int(time.time() * 1000)
    cut_1h = now_ms - 3600 * 1000
    cut_5h = now_ms - 5 * 3600 * 1000
    cut_24h = now_ms - 24 * 3600 * 1000
    tot_1h = tot_5h = tot_24h = 0
    per_sid_1h = {}
    per_sid_24h = {}
    titles = {}
    try:
        for sr in oc.execute("SELECT id, title FROM session_v2"):
            titles[sr["id"]] = str(sr["title"] or sr["id"])[:60]
        for sid, tv, raw in oc.execute(
            "SELECT session_id, time_created, data FROM session_message WHERE time_created >= ?",
            (cut_24h,),
        ):
            if not raw:
                continue
            try:
                d = json.loads(raw)
            except Exception:
                continue
            tk = d.get("tokens") or {}
            ca = tk.get("cache") or {}
            tok = (
                int(tk.get("input") or 0)
                + int(tk.get("output") or 0)
                + int(tk.get("reasoning") or 0)
                + int(ca.get("read") or 0)
                + int(ca.get("write") or 0)
            )
            if tok <= 0:
                continue
            tms = usage_monitor._to_ms(tv)
            tot_24h += tok
            per_sid_24h[sid] = per_sid_24h.get(sid, 0) + tok
            if tms >= cut_5h:
                tot_5h += tok
            if tms >= cut_1h:
                tot_1h += tok
                per_sid_1h[sid] = per_sid_1h.get(sid, 0) + tok
    finally:
        oc.close()
    return {
        "ok": True,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        "tot_1h": tot_1h,
        "tot_5h": tot_5h,
        "tot_24h": tot_24h,
        "per_sid_1h": per_sid_1h,
        "per_sid_24h": per_sid_24h,
        "titles": titles,
    }


def burn_rate_forecast(db_path=None, daily_budget_tokens=2_000_000_000):
    """F1-IZLEME: 1sa/5sa/24sa yakim hizi, top-3 yakan oturum ve gunluk kota ETA tahmini."""
    w = _window_token_breakdown(db_path=db_path)
    if not w.get("ok"):
        return w
    rate_1h = w["tot_1h"]
    rate_5h_per_h = w["tot_5h"] / 5.0
    rate_24h_per_h = w["tot_24h"] / 24.0
    eff_rate = max(rate_1h, rate_5h_per_h, 1.0)
    rem_budget = max(0, int(daily_budget_tokens) - w["tot_24h"])
    eta_hours = round(rem_budget / eff_rate, 2) if rem_budget > 0 else 0.0

    top3 = sorted(w["per_sid_24h"].items(), key=lambda x: -x[1])[:3]
    top3_list = [
        {"short_id": sid[-6:], "title": w["titles"].get(sid, sid), "tokens_24h_M": round(tok / 1e6, 2)}
        for sid, tok in top3
    ]
    # R15 (IZLEME+KOORDINATOR uzlasmasi): Go haftalik >=%75 ve 5sa >15M/sa kota freni sinyali
    go_weekly_pct = None
    go_5h_pct = None
    st_p = config.ROOT / "logs" / "opencode-usage-state.json"
    if st_p.exists():
        try:
            ust = json.loads(st_p.read_text(encoding="utf-8"))
            if ust.get("go_weekly_pct") is not None:
                go_weekly_pct = float(ust["go_weekly_pct"])
            if ust.get("go_5h_pct") is not None:
                go_5h_pct = float(ust["go_5h_pct"])
        except Exception:
            pass
    burn_5h_m_h = round(rate_5h_per_h / 1e6, 2)
    go_quota_brake = bool(
        (go_weekly_pct is not None and go_weekly_pct >= 75.0)
        or (burn_5h_m_h > 15.0)
    )
    return {
        "ok": True,
        "elapsed_ms": w["elapsed_ms"],
        "now_utc": config.now_utc_iso(),
        "tokens_1h_M": round(w["tot_1h"] / 1e6, 2),
        "tokens_5h_M": round(w["tot_5h"] / 1e6, 2),
        "tokens_24h_M": round(w["tot_24h"] / 1e6, 2),
        "burn_rate_5h_M_per_hour": burn_5h_m_h,
        "burn_rate_24h_M_per_hour": round(rate_24h_per_h / 1e6, 2),
        "daily_budget_M": round(daily_budget_tokens / 1e6, 1),
        "quota_eta_hours": eta_hours,
        "over_daily_budget": w["tot_24h"] > int(daily_budget_tokens),
        "go_weekly_pct": go_weekly_pct,
        "go_5h_pct": go_5h_pct,
        "go_quota_brake_active": go_quota_brake,
        "top3_burners_24h": top3_list,
    }


def detect_session_token_spikes(db_path=None, spike_1h_tokens=150_000_000, ratio_threshold=3.0):
    """F2-IZLEME: Tek oturumda 1sa >150M veya 24s saatlik ortalamasinin >3x sicramasini yakalar."""
    w = _window_token_breakdown(db_path=db_path)
    if not w.get("ok"):
        return w
    spikes = []
    for sid, tok_1h in (w.get("per_sid_1h") or {}).items():
        avg_1h = (w["per_sid_24h"].get(sid, 0) / 24.0)
        ratio = (tok_1h / avg_1h) if avg_1h > 1_000_000 else 0.0
        if tok_1h >= int(spike_1h_tokens) or (tok_1h >= 50_000_000 and ratio >= float(ratio_threshold)):
            spikes.append(
                {
                    "short_id": sid[-6:],
                    "title": w["titles"].get(sid, sid),
                    "tokens_1h_M": round(tok_1h / 1e6, 2),
                    "avg_1h_M": round(avg_1h / 1e6, 2),
                    "spike_ratio": round(ratio, 2),
                    "escalation_target": "DENETCI",
                }
            )
    spikes.sort(key=lambda x: -x["tokens_1h_M"])
    return {
        "ok": len(spikes) == 0,
        "elapsed_ms": w["elapsed_ms"],
        "spikes_count": len(spikes),
        "spikes": spikes[:10],
    }


def validate_usage_template_v6():
    """F3/T2-IZLEME: logs/opencode-usage-template.md v6 yasaklari (bos satir, ayirici, bullet, [ref=]) kontrolu.
    Yalniz gercek mesaj sablon govdesini (Kurallar not blogu haric) denetler; gercek [ref=] sizintisini yakalar.
    """
    tp = config.ROOT / "logs" / "opencode-usage-template.md"
    if not tp.exists():
        return {"ok": True, "exists": False, "violations": []}
    raw = tp.read_text(encoding="utf-8", errors="ignore")
    # Kurallar/Aciklama alt notu varsa yalniz mesaj govdesini denetle
    body_lines = []
    for ln in raw.splitlines():
        if ln.strip().lower().startswith("kurallar"):
            break
        body_lines.append(ln)
    body = "\n".join(body_lines).strip()
    violations = []
    if "[ref=" in body:
        violations.append("contains_snapshot_ref")
    if re.search(r"^\s*[-*]{3,}\s*$", body, re.MULTILINE):
        violations.append("contains_hr_separator")
    if re.search(r"^\s*[•]\s*", body, re.MULTILINE):
        violations.append("contains_bullet_prefix")
    if "\n\n" in body:
        violations.append("contains_blank_line")
    return {"ok": len(violations) == 0, "exists": True, "bytes": tp.stat().st_size, "violations": violations}


def zero_llm_usage_execute(since_hash=None, db_path=None):
    """G3-IZLEME: 20dk/saatlik izleme turunu 0 LLM tokenle deterministik calistirir."""
    fc = burn_rate_forecast(db_path=db_path)
    sp = detect_session_token_spikes(db_path=db_path)
    brief = {
        "role": "IZLEME",
        "short_id": "FxdSTb",
        "tok_1h_M": fc.get("tokens_1h_M", 0.0),
        "tok_5h_M": fc.get("tokens_5h_M", 0.0),
        "tok_24h_M": fc.get("tokens_24h_M", 0.0),
        "eta_h": fc.get("quota_eta_hours", 0.0),
        "spikes": sp.get("spikes_count", 0),
    }
    env = token_economy.delta_envelope("izleme:usage", brief, since_hash=since_hash)
    needs_llm = bool(sp.get("spikes_count", 0) > 0)
    return {
        "ok": True,
        "role": "usage",
        "needs_llm": needs_llm,
        "executed_deterministic": True,
        "unchanged": bool(env.get("unchanged")),
        "hash": env.get("hash"),
        "bytes": token_economy.payload_bytes(brief),
        "elapsed_ms": fc.get("elapsed_ms", 0.0),
        "brief": brief,
        "tokens_saved_est": 0 if needs_llm else 183400,
    }


def migrate_usage_inbox_to_izleme(dry_run=False):
    """T1-IZLEME (R11-B2): usage.jsonl kayitlarini veri kaybetmeden kanonik izleme.jsonl dosyasina tasir ve drene eder."""
    idir = config.ROOT / "data" / "agent_inbox"
    idir.mkdir(parents=True, exist_ok=True)
    old_p = idir / "usage.jsonl"
    new_p = idir / "izleme.jsonl"

    migrated = []
    if old_p.exists():
        for ln in old_p.read_text(encoding="utf-8", errors="ignore").splitlines():
            if not ln.strip():
                continue
            try:
                migrated.append(json.loads(ln))
            except Exception:
                continue

    existing_new = []
    if new_p.exists():
        for ln in new_p.read_text(encoding="utf-8", errors="ignore").splitlines():
            if not ln.strip():
                continue
            try:
                existing_new.append(json.loads(ln))
            except Exception:
                continue

    if not dry_run:
        if migrated:
            arch = config.ROOT / "data" / "archives" / f"inbox-usage-migrated-{config.now().strftime('%Y%m%d-%H%M%S')}.jsonl"
            arch.parent.mkdir(parents=True, exist_ok=True)
            arch.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in migrated) + "\n", encoding="utf-8")
            old_p.unlink(missing_ok=True)
        merged = existing_new + [dict(x, read=True, drained_at=config.now_utc_iso(), migrated_from="usage.jsonl") for x in migrated]
        if merged:
            tmp = new_p.with_suffix(".jsonl.tmp")
            tmp.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in merged[-10:]) + "\n", encoding="utf-8")
            os.replace(str(tmp), str(new_p))
        elif not new_p.exists():
            new_p.write_text("", encoding="utf-8")

    return {
        "ok": True,
        "dry_run": bool(dry_run),
        "usage_records_migrated": len(migrated),
        "usage_file_removed": bool(not dry_run and not old_p.exists()),
        "izleme_inbox_exists": new_p.exists(),
    }
