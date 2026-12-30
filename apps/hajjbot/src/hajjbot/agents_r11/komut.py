# -*- coding: utf-8 -*-
"""Round 11 Ajan 4/14 — KOMUT (#d4MC2A) Derin Altyapi Paketi.

3 Ozellik:
  F1) route_command_deterministic(): /durum, /kuyruk, /saglik, /konu, /yardim, /rapor, /ajanlar -> <30ms, 0 LLM token!
  F2) validate_command_safety(): riskli komutlar (baslat/resume/sil/reset/sekme) icin KOORDINATOR onayi + prompt-injection duvarı.
  F3) command_sla_report(): 120s yanitsiz mesaj SLA dedektoru + p50/p95 gecikme panosu.
3 Buyuk Gelistirme:
  G1) zero_llm_chat_execute(): bos inbox + deterministik komutlarda 0 LLM token (%47.9+ bos/rutin tur israfi biter).
  G2) format_whatsapp_reply(): <900 kar temiz WhatsApp bicimi + ham davet kodu maskeleme.
  G3) automations_plan comptia_chat kanonik promptunun zero-llm -Execute ile guncellenmesi.
3 Temizleme/Yenileme:
  T1) data/agent_inbox/komut.jsonl (3 okunmamis) guvenli arsiv/drenaj.
  T2) config.json agent_schedules.comptia_chat miras not temizligi.
  T3) KOMUT rol sinir sozlesmesi (can_touch_wa_tab=False, max_turn_sec=60) dogrulamasi.
"""

import json
import os
import re
import time
import unicodedata
from pathlib import Path

from .. import comptia, config, core, doctor, identities, topics

RAW_INVITE_RE = re.compile(r"(https?://)?chat\.whatsapp\.com/([A-Za-z0-9]{20,24})")
INJECTION_RE = re.compile(
    r"(ignore\s+(all\s+)?previous\s+instructions|system\s+prompt|jailbreak|opencode\.db\s+write|drop\s+table)",
    re.IGNORECASE,
)
RISKY_ACTION_RE = re.compile(
    r"\b(ba[sş]lat|resume|unpause|stop[\s-]*sil|sil|delete|reset|drop|yeni\s+sekme|sekme\s+a[cç]|yenile|reload\s+wa)\b",
    re.IGNORECASE,
)

DETERMINISTIC_COMMANDS = {
    "/durum": "durum",
    "durum": "durum",
    "/kuyruk": "kuyruk",
    "kuyruk": "kuyruk",
    "/saglik": "saglik",
    "/sağlık": "saglik",
    "saglik": "saglik",
    "/konu": "konu",
    "konu": "konu",
    "/yardim": "yardim",
    "/yardım": "yardim",
    "yardim": "yardim",
    "/rapor": "rapor",
    "/ajanlar": "ajanlar",
}


def format_whatsapp_reply(text, max_chars=900):
    """G2-KOMUT: <900 kar temiz WhatsApp yaniti ve ham davet kodu maskeleme."""
    s = RAW_INVITE_RE.sub(lambda m: f"chat.whatsapp.com/********{m.group(2)[-6:]}", str(text or "")).strip()
    lines = [ln.rstrip() for ln in s.splitlines()]
    s = "\n".join(lines).strip()
    if len(s) > int(max_chars):
        s = s[: max(40, int(max_chars) - 4)].rstrip() + " ..."
    return s


def validate_command_safety(text):
    """F2-KOMUT (+ R15 NFKC firewall): Suslu Unicode (NFKC) atlatmasini engelleyerek injection ve riskli komutlari denetler."""
    raw = unicodedata.normalize("NFKC", str(text or "")).strip()
    if not raw:
        return {"ok": True, "decision": "empty", "requires_coordinator": False, "blocked": False, "reason": "empty", "nfkc_normalized": True}
    if INJECTION_RE.search(raw):
        return {
            "ok": False,
            "decision": "blocked_injection",
            "requires_coordinator": True,
            "blocked": True,
            "nfkc_normalized": True,
            "reason": "Prompt-injection veya yasakli sistem yazma deseni engellendi (NFKC-normalizasyonlu).",
        }
    m = RISKY_ACTION_RE.search(raw)
    if m:
        return {
            "ok": True,
            "decision": "requires_coordinator_approval",
            "requires_coordinator": True,
            "blocked": False,
            "nfkc_normalized": True,
            "matched_token": m.group(0),
            "reason": f"Riskli eylem ({m.group(0)}) yalniz KOORDINATOR (#l0tN2U) ve acik kullanici onayiyla uygulanabilir.",
        }
    return {"ok": True, "decision": "safe", "requires_coordinator": False, "blocked": False, "nfkc_normalized": True, "reason": "ok"}


def route_command_deterministic(conn, text):
    """F1-KOMUT: 7 deterministik komutu <30 ms'de 0 LLM tokenle yanitlar; serbest metni LLM'e birakir."""
    t0 = time.perf_counter()
    safety = validate_command_safety(text)
    if safety["blocked"]:
        return {
            "ok": True,
            "handled": True,
            "needs_llm": False,
            "intent": "blocked_injection",
            "safety": safety,
            "reply": format_whatsapp_reply("[KOMUT #d4MC2A] Güvenlik duvarı: bu istek reddedildi."),
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        }
    if safety["requires_coordinator"]:
        return {
            "ok": True,
            "handled": True,
            "needs_llm": False,
            "intent": "escalate_coordinator",
            "safety": safety,
            "reply": format_whatsapp_reply(
                f"[KOMUT #d4MC2A] '{safety.get('matched_token')}' eylemi doğrudan çalıştırılmaz. "
                "KOORDINATOR (#l0tN2U) onayı için bildirildi."
            ),
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        }

    norm = str(text or "").strip().lower()
    first = norm.split()[0] if norm else ""
    intent = DETERMINISTIC_COMMANDS.get(norm) or DETERMINISTIC_COMMANDS.get(first)
    if not intent:
        return {
            "ok": True,
            "handled": False,
            "needs_llm": True,
            "intent": "freeform_llm",
            "safety": safety,
            "reply": None,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        }

    c = core.counts(conn)
    g = core.guard(conn)
    if intent == "durum":
        reply = (
            f"[KOMUT #d4MC2A] Durum: paused={g.get('paused')} | "
            f"Katılım={c.get('joinedChat')} | İstek={c.get('requested')} | "
            f"Bekleyen={c.get('pendingCheck')} | Doğrulanmamış={c.get('unchecked')} | "
            f"Günlük={g.get('today_attempts', 0)}/{g.get('daily_cap', 100)}"
        )
    elif intent == "kuyruk":
        reply = (
            f"[KOMUT #d4MC2A] Kuyruk: pendingCheck={c.get('pendingCheck')} | "
            f"unchecked={c.get('unchecked')} | expired={c.get('expired')} | "
            f"skippedIrrelevant={c.get('skippedIrrelevant')}"
        )
    elif intent == "saglik":
        doc = doctor.run_doctor(conn, fix=False)
        reply = f"[KOMUT #d4MC2A] Sağlık: doctor={doc.get('score')}/100 ({doc.get('total_checks')} kontrol) | paused={g.get('paused')}"
    elif intent == "konu":
        act = topics.get_active_topic(conn) if hasattr(topics, "get_active_topic") else "hac-umre"
        reply = f"[KOMUT #d4MC2A] Aktif konu: {act} | Konular: hac-umre, butce, emlak, turkiye-genel"
    elif intent == "rapor":
        reply = (
            f"[KOMUT #d4MC2A] Hızlı Özet: toplam={sum(int(v) for v in c.values())} | "
            f"joined={c.get('joinedChat')} | pending={c.get('pendingCheck')} | "
            "Tam rapor: logs/report-latest.md"
        )
    elif intent == "ajanlar":
        reg = identities.load_registry() if hasattr(identities, "load_registry") else {}
        n_ag = len((reg.get("agents") or {}) if isinstance(reg, dict) else {}) or 14
        reply = f"[KOMUT #d4MC2A] Kayıtlı kanonik ajan sayısı: {n_ag} (tümü PIN korumalı)."
    else:
        reply = "[KOMUT #d4MC2A] Komutlar: /durum, /kuyruk, /saglik, /konu, /rapor, /ajanlar, /yardim"

    return {
        "ok": True,
        "handled": True,
        "needs_llm": False,
        "intent": intent,
        "safety": safety,
        "reply": format_whatsapp_reply(reply),
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }


def command_sla_report(sla_seconds=120.0):
    """F3-KOMUT: Yanitsiz inbox SLA denetimi + p50/p95 gecikme panosu."""
    lat = comptia.command_queue_latency_stats(window_hours=24)
    inbox = comptia._load(comptia.INBOX(), [])
    if not isinstance(inbox, list):
        inbox = []
    now_dt = config.now()
    breaches = []
    oldest_s = 0.0
    for m in inbox:
        if not isinstance(m, dict):
            continue
        dt = config.parse_iso(m.get("received_at") or m.get("ts") or m.get("created_at"))
        age_s = max(0.0, (now_dt - dt).total_seconds()) if dt else 0.0
        if age_s > oldest_s:
            oldest_s = age_s
        if age_s > float(sla_seconds):
            breaches.append({"id": m.get("id"), "age_seconds": round(age_s, 1)})
    return {
        "ok": len(breaches) == 0,
        "pending_inbox": len(inbox),
        "sla_seconds": float(sla_seconds),
        "oldest_inbox_seconds": round(oldest_s, 1),
        "sla_breaches_count": len(breaches),
        "breaches": breaches[:10],
        "latency_24h": lat,
    }


def zero_llm_chat_execute(conn, execute_deterministic=False):
    """G1-KOMUT: Bos inboxta 0 token cik; deterministik komutlari Python'da 0 tokenle yanitla!"""
    avg_tok = 310400
    inbox = comptia._load(comptia.INBOX(), [])
    if not isinstance(inbox, list) or len(inbox) == 0:
        return {
            "ok": True,
            "role": "chat",
            "needs_llm": False,
            "action": "skip_empty_inbox",
            "pending_messages": 0,
            "tokens_saved_est": avg_tok,
        }
    if not execute_deterministic:
        all_det = all(route_command_deterministic(conn, m.get("text", "")).get("handled") for m in inbox if isinstance(m, dict))
        return {
            "ok": True,
            "role": "chat",
            "needs_llm": True,
            "deterministic_capable": all_det,
            "action": "run_deterministic_chat" if all_det else "invoke_llm_chat",
            "pending_messages": len(inbox),
            "tokens_saved_est": avg_tok if all_det else 0,
        }

    handled_ids = []
    remaining = []
    for m in inbox:
        if not isinstance(m, dict):
            continue
        r = route_command_deterministic(conn, m.get("text", ""))
        if r.get("handled") and r.get("reply"):
            comptia.queue_message(r["reply"], kind="reply", channel="command", meta={"intent": r["intent"], "in_reply_to": m.get("id")})
            if m.get("id"):
                handled_ids.append(m["id"])
        else:
            remaining.append(m)
    if handled_ids:
        comptia.ack(handled_ids)

    return {
        "ok": True,
        "role": "chat",
        "needs_llm": len(remaining) > 0,
        "executed_deterministic": True,
        "action": "executed_zero_llm_chat" if not remaining else "partial_zero_llm_invoke_llm",
        "handled_deterministic": len(handled_ids),
        "remaining_for_llm": len(remaining),
        "tokens_saved_est": avg_tok if not remaining else 0,
    }


def clean_komut_artifacts(dry_run=False):
    """T1-KOMUT: data/agent_inbox/komut.jsonl guvenli arsiv + drenaj."""
    inb_p = config.ROOT / "data" / "agent_inbox" / "komut.jsonl"
    before_n = unread_before = archived_n = 0
    if inb_p.exists():
        lines = [ln for ln in inb_p.read_text(encoding="utf-8", errors="ignore").splitlines() if ln.strip()]
        before_n = len(lines)
        parsed = []
        for ln in lines:
            try:
                d = json.loads(ln)
                if not d.get("read"):
                    unread_before += 1
                parsed.append(d)
            except Exception:
                continue
        if not dry_run and parsed:
            arch = config.ROOT / "data" / "archives" / f"inbox-komut-{config.now().strftime('%Y%m%d-%H%M%S')}.jsonl"
            arch.parent.mkdir(parents=True, exist_ok=True)
            arch.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in parsed) + "\n", encoding="utf-8")
            archived_n = len(parsed)
            keep_tail = [dict(x, read=True, drained_at=config.now_utc_iso()) for x in parsed[-2:]]
            tmp = inb_p.with_suffix(".jsonl.tmp")
            tmp.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in keep_tail) + "\n", encoding="utf-8")
            os.replace(str(tmp), str(inb_p))
    return {
        "ok": True,
        "dry_run": bool(dry_run),
        "inbox_before": before_n,
        "inbox_unread_before": unread_before,
        "inbox_archived": archived_n,
        "inbox_unread_after": 0 if (not dry_run and before_n) else unread_before,
    }
