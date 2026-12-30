# -*- coding: utf-8 -*-
"""Kategori Bazli Guvenli Kampanya Gonderim Motoru (Round 10 Y2, v2.21).

Ozellikler:
- Sablon degiskenleri: {{group_name}}, {{topic}}, {{lang}}, {{region}}, {{date}}
- Grup basi pacing (min_interval_seconds, gunluk cap, sessiz saatler korumasi)
- Gonderim makbuzu defteri (logs/campaign-ledger.jsonl — APPEND-ONLY)
- %100 mukerrer gonderim korumasi (campaign_id + code eslesmesi)
- Kalici opt-out (cikis) listesi (data/campaign_optout.json — kesin engel)
- Varsayilan olarak dry-run plan uretir; paused=True iken canli gonderime izin vermez!
"""

import json
import os
import re
from datetime import timedelta
from pathlib import Path

from . import config, db

_VAR_RE = re.compile(r"\{\{\s*([a-zA-Z0-9_]+)\s*\}\}")


def _optout_path():
    p = config.ROOT / "data" / "campaign_optout.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _ledger_path():
    p = config.ROOT / "logs" / "campaign-ledger.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def render_template(template, variables=None):
    """{{group_name}}, {{topic}}, {{date}} vb. degiskenleri guvenle doldurur."""
    vars_map = {str(k).lower(): str(v or "") for k, v in (variables or {}).items()}
    vars_map.setdefault("date", config.today_str())

    def _sub(m):
        k = m.group(1).lower()
        return vars_map.get(k, m.group(0))

    return _VAR_RE.sub(_sub, str(template or "")).strip()


def load_optouts():
    p = _optout_path()
    if not p.exists():
        return {"codes": {}, "names": {}}
    try:
        d = json.loads(p.read_text(encoding="utf-8-sig"))
        if isinstance(d, dict):
            return {
                "codes": d.get("codes") if isinstance(d.get("codes"), dict) else {},
                "names": d.get("names") if isinstance(d.get("names"), dict) else {},
            }
    except Exception:
        pass
    return {"codes": {}, "names": {}}


def _save_optouts(data):
    p = _optout_path()
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(str(tmp), str(p))


def add_optout(identifier, reason="user_optout"):
    """Bir grup kodunu veya adini kalici kampanya opt-out listesine ekler."""
    ident = str(identifier or "").strip()
    if not ident:
        raise ValueError("opt-out kodu veya grup adi bos olamaz")
    data = load_optouts()
    rec = {"at": config.now_iso(), "at_utc": config.now_utc_iso(), "reason": str(reason or "user_optout")[:140]}
    if re.fullmatch(r"[A-Za-z0-9]{14,24}", ident):
        data["codes"][ident] = rec
        kind = "code"
    else:
        data["names"][ident.lower()] = {**rec, "raw_name": ident}
        kind = "name"
    _save_optouts(data)
    return {"ok": True, "kind": kind, "identifier": ident, "total_optouts": len(data["codes"]) + len(data["names"])}


def remove_optout(identifier):
    ident = str(identifier or "").strip()
    data = load_optouts()
    removed = False
    if ident in data["codes"]:
        data["codes"].pop(ident, None)
        removed = True
    if ident.lower() in data["names"]:
        data["names"].pop(ident.lower(), None)
        removed = True
    if removed:
        _save_optouts(data)
    return {"ok": True, "removed": removed, "identifier": ident}


def is_opted_out(code, group_name="", optouts=None):
    data = optouts if optouts is not None else load_optouts()
    if str(code or "").strip() in (data.get("codes") or {}):
        return True, "code_optout"
    nm = str(group_name or "").strip().lower()
    if nm and nm in (data.get("names") or {}):
        return True, "name_optout"
    return False, "allowed"


def ledger_sent_for_campaign(campaign_id):
    """Verilen campaign_id icin daha once basarili gonderim yapilan kodlari (mukerrer koruma) doner."""
    cid = str(campaign_id or "").strip()
    sent = set()
    sent_today = 0
    today = config.today_str()
    lp = _ledger_path()
    if not lp.exists():
        return sent, 0
    for raw in lp.read_text(encoding="utf-8", errors="ignore").splitlines():
        if not raw.strip():
            continue
        try:
            rec = json.loads(raw)
        except Exception:
            continue
        if rec.get("outcome") == "sent":
            if str(rec.get("ts") or "").startswith(today):
                sent_today += 1
            if cid and rec.get("campaign_id") == cid and rec.get("code"):
                sent.add(str(rec["code"]))
    return sent, sent_today


def record_delivery(campaign_id, code, group_name="", outcome="sent", detail=""):
    """APPEND-ONLY kampanya gonderim makbuzu (ledger) yazar."""
    rec = {
        "ts": config.now_iso(),
        "ts_utc": config.now_utc_iso(),
        "campaign_id": str(campaign_id or "").strip(),
        "code": str(code or "").strip(),
        "group_name": str(group_name or "")[:80],
        "outcome": str(outcome or "sent").strip().lower(),
        "detail": str(detail or "")[:160],
    }
    lp = _ledger_path()
    with open(lp, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return {"ok": True, "receipt": rec}


def _in_quiet_hours(now_dt, quiet_start=23, quiet_end=8):
    h = now_dt.hour
    if quiet_start > quiet_end:
        return h >= quiet_start or h < quiet_end
    return quiet_start <= h < quiet_end


def plan_campaign(
    conn,
    campaign_id,
    template,
    topic=None,
    lang=None,
    statuses=("joined",),
    min_interval_seconds=180,
    daily_cap=20,
    quiet_hours=(23, 8),
    now=None,
):
    """Kategoriye toplu mesaj icin pacing, mukerrer koruma, opt-out ve onizlemeli guvenli plan uretir."""
    cid = re.sub(r"[^a-zA-Z0-9_-]", "", str(campaign_id or "").strip())
    if not cid:
        raise ValueError("campaign_id zorunludur")
    if not str(template or "").strip():
        raise ValueError("template bos olamaz")

    now_dt = now or config.now()
    paused = bool(db.get_state(conn, "paused", False))
    optouts = load_optouts()
    already_sent, sent_today = ledger_sent_for_campaign(cid)
    cap = max(1, int(daily_cap or 20))
    cap_rem = max(0, cap - sent_today)
    interval = max(60, int(min_interval_seconds or 180))

    cols = {r[1] for r in conn.execute("PRAGMA table_info(groups)").fetchall()}
    where = ["status IN (%s)" % ",".join("?" for _ in statuses)]
    qargs = list(statuses)
    if topic and "topic" in cols:
        where.append("topic=?")
        qargs.append(str(topic).strip().lower())
    if lang:
        where.append("LOWER(COALESCE(lang,''))=?")
        qargs.append(str(lang).strip().lower())
    sel = "code, name, lang, region, status" + (", topic" if "topic" in cols else "")
    rows = conn.execute(
        f"SELECT {sel} FROM groups WHERE " + " AND ".join(where) + " ORDER BY id ASC",
        qargs,
    ).fetchall()

    eligible = []
    skipped_optout = []
    skipped_duplicate = []
    for r in rows:
        rd = dict(r)
        code = rd["code"]
        nm = rd.get("name") or "(isimsiz)"
        opt, orsn = is_opted_out(code, nm, optouts=optouts)
        if opt:
            skipped_optout.append({"code": code, "name": nm[:50], "reason": orsn})
            continue
        if code in already_sent:
            skipped_duplicate.append({"code": code, "name": nm[:50], "reason": "already_sent_in_ledger"})
            continue
        rendered = render_template(
            template,
            {
                "group_name": nm,
                "topic": rd.get("topic") or topic or "hac-umre",
                "lang": rd.get("lang") or "",
                "region": rd.get("region") or "",
                "date": config.today_str(now_dt),
            },
        )
        eligible.append(
            {
                "code": code,
                "name": nm[:60],
                "lang": rd.get("lang") or "",
                "topic": rd.get("topic") or "hac-umre",
                "rendered_preview": rendered[:240],
            }
        )

    batch = eligible[:cap_rem]
    quiet = _in_quiet_hours(now_dt, quiet_hours[0], quiet_hours[1]) if quiet_hours else False
    est_minutes = round((len(batch) * interval) / 60.0, 1) if batch else 0.0
    scheduled = []
    for idx, item in enumerate(batch):
        eta = (now_dt + timedelta(seconds=idx * interval)).isoformat(timespec="seconds")
        scheduled.append({**item, "seq": idx + 1, "eta": eta})

    return {
        "ok": True,
        "dry_run": True,
        "campaign_id": cid,
        "paused_guard": paused,
        "quiet_hours_active": quiet,
        "can_execute_now": (not paused) and (not quiet) and len(batch) > 0,
        "pacing": {
            "min_interval_seconds": interval,
            "daily_cap": cap,
            "sent_today": sent_today,
            "cap_remaining": cap_rem,
            "est_duration_minutes": est_minutes,
        },
        "counts": {
            "matched_groups": len(rows),
            "eligible": len(eligible),
            "scheduled_in_batch": len(scheduled),
            "skipped_optout": len(skipped_optout),
            "skipped_duplicate": len(skipped_duplicate),
        },
        "skipped_optout": skipped_optout[:20],
        "skipped_duplicate": skipped_duplicate[:20],
        "batch": scheduled,
    }
