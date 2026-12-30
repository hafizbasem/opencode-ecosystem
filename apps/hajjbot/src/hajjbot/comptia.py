# -*- coding: utf-8 -*-
"""Cok-kanalli WhatsApp koprusu (v3.0 — CompTIA emekli, islem bazli ayri gruplar; geri uyumlu CLI).

Kanallar (config.json -> channels.groups):
  staging      -> LINK (davet linki test & anlik katilim)
  celebrations -> HajjBot · Katılımlar (yeni sohbet acik katilim kutlamalari)
  status       -> HajjBot · Durum & Rapor (periyodik durum & raporlar)
  alerts       -> HajjBot · Uyarı & Watchdog (rate limit, validate_alarm, split-brain alarmlari)
  command      -> HajjBot · Komut (kullanici ile iki yonlu komut/sohbet — CompTIA yerine)
  research     -> HajjBot · Araştırma (paket verimi & yeni kaynak ozetleri)

Dosyalar (logs/):
  comptia_state.json        — Python CLI yonetir (hedef, bildirilen attempt id, son durum/alarm zamani)
  comptia_bridge_state.json — Kod koprusu yonetir (okunan WhatsApp mesaj id'leri)
  comptia_inbox.json        — Kod koprusu yazar (komut kanalindan gelen yeni kullanici mesajlari)
  comptia_outbox.json       — Python CLI yazar (channel + target_chat etiketli mesajlar), kopru gonderir
"""

import json
import os
import re
import secrets
from pathlib import Path

from . import config, db, core


def _path(name):
    p = config.ROOT / "logs" / name
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


STATE = lambda: _path("comptia_state.json")
INBOX = lambda: _path("comptia_inbox.json")
OUTBOX = lambda: _path("comptia_outbox.json")
BRIDGE = lambda: _path("comptia_bridge_state.json")
LEDGER = lambda: _path("outbox-delivery-ledger.jsonl")
INBOX_LEDGER = lambda: _path("inbox-delivery-ledger.jsonl")
DEADLETTER = lambda: _path("comptia_deadletter.json")

KIND_TO_CHANNEL = {
    "celebration": "celebrations",
    "status": "status",
    "report": "status",
    "daily_report": "status",
    "alert": "alerts",
    "watchdog": "alerts",
    "data_loss": "alerts",
    "reply": "command",
    "manual": "command",
    "command": "command",
    "research": "research",
    "research_digest": "research",
    "pack_yield": "research",
    "source_429": "research",
    "opencode": "opencode",
    "opencode_usage": "opencode",
    "agents_chat": "agents_chat",
    "staging": "staging",
}

# Round 4 C4: Kanal kullanim sozlesmesi (hangi rapor/bildirim hangi kanala gider)
CHANNEL_CONTRACT = {
    "staging": {
        "kinds": ["staging"],
        "owner": "join",
        "purpose": "Davet linki test & ~21sn katilim",
    },
    "celebrations": {
        "kinds": ["celebration"],
        "owner": "bridge",
        "purpose": "Yeni joined sohbet acik kutlamalari",
    },
    "status": {
        "kinds": ["status", "report", "daily_report"],
        "owner": "report",
        "purpose": "Periyodik durum & gunluk ozet raporlar",
    },
    "alerts": {
        "kinds": ["alert", "watchdog", "data_loss"],
        "owner": "auditor",
        "purpose": "Kritik P0/P1 uyarilar, veri kaybi, rate-limit",
    },
    "command": {
        "kinds": ["reply", "manual", "command"],
        "owner": "comptia_chat",
        "purpose": "Kullanici ile iki yonlu komut & yanit",
    },
    "research": {
        "kinds": ["research", "research_digest", "pack_yield", "source_429"],
        "owner": "research",
        "purpose": "Paket verimi, 429 rotasyonu ve yeni kaynak ozetleri",
    },
    "opencode": {
        "kinds": ["opencode", "opencode_usage"],
        "owner": "usage",
        "purpose": "Saatlik OpenCode token & Go pencere ozeti",
    },
    "agents_chat": {
        "kinds": ["agents_chat"],
        "owner": "agent_bus",
        "purpose": "Imzali [ROL #kisaID] cift-yonlu ajan sohbeti",
    },
}


def _outbox_lock():
    from . import agent_bus

    return agent_bus._os_file_lock(OUTBOX(), timeout_sec=5.0, stale_sec=30.0)


def _inbox_lock():
    from . import agent_bus

    return agent_bus._os_file_lock(INBOX(), timeout_sec=5.0, stale_sec=30.0)


def _append_inbox_ledger(ev_type, msg_id, channel="command", detail=""):
    rec = {
        "ts": _iso(),
        "ts_utc": config.now_utc_iso(),
        "event": str(ev_type),
        "id": str(msg_id or ""),
        "channel": str(channel or "command"),
        "detail": str(detail or "")[:180],
    }
    p = INBOX_LEDGER()
    try:
        with open(p, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except Exception:
        pass


def _append_ledger(
    ev_type, msg_id, channel="", kind="", detail="", auto_periodic=False
):
    rec = {
        "ts": _iso(),
        "ts_utc": config.now_utc_iso(),
        "event": str(ev_type),
        "id": str(msg_id or ""),
        "channel": str(channel or ""),
        "kind": str(kind or ""),
        "auto_periodic": bool(auto_periodic),
        "detail": str(detail or "")[:180],
    }
    p = LEDGER()
    try:
        with open(p, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except Exception:
        pass


def _load(path, default):
    try:
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        pass
    return default


def _save(path, data):
    tmp = path.with_suffix(path.suffix + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(str(tmp), str(path))


def _now():
    return config.now()


def _iso(dt=None):
    return (dt or _now()).isoformat(timespec="seconds")


def channels_config():
    """config.json icindeki guncel channels yapilandirmasini okur."""
    try:
        cfg = json.loads((config.ROOT / "config.json").read_text(encoding="utf-8"))
    except Exception:
        cfg = config.CONFIG
    ch = cfg.get("channels") or {}
    groups = ch.get("groups") or {}
    return {
        "enabled": bool(ch.get("enabled", True)),
        "comptia_retired": bool(ch.get("comptia_retired", True)),
        "allow_legacy_fallback": bool(ch.get("allow_legacy_fallback", False)),
        "legacy_chat": str(ch.get("legacy_chat") or "CompTIA"),
        "groups": groups,
    }


def resolve_channel(kind="manual", channel=None):
    """Mesaj turu / acik kanal adindan (channel_key, target_chat, group_cfg) cozer."""
    ch = channels_config()
    key = str(channel or KIND_TO_CHANNEL.get(str(kind or "manual"), "command"))
    groups = ch["groups"]
    if ch["enabled"] and key in groups:
        g = groups[key]
        return key, str(g.get("chat_name") or ch["legacy_chat"]), g
    if ch["allow_legacy_fallback"] or not ch["comptia_retired"]:
        return key, ch["legacy_chat"], {"chat_name": ch["legacy_chat"], "created": True}
    return (
        key,
        str((groups.get("command") or {}).get("chat_name") or "HajjBot · Komut"),
        (groups.get("command") or {}),
    )


def ensure_temp_icons():
    """Merkezi ikon yolu cozumu (B4): hajjbot-assets -> %TEMP%\\opencode\\hajjbot-icons kopyalar (wildcard yok)."""
    import shutil

    ch = channels_config()
    temp_base = Path(os.environ.get("TEMP") or os.environ.get("TMP") or "")
    synced = []
    for k, g in (ch.get("groups") or {}).items():
        src = Path(g.get("icon_file") or "") if g.get("icon_file") else None
        rel = g.get("temp_icon_file") or ""
        if not src or not rel or not temp_base:
            continue
        dst = temp_base / "opencode" / rel
        if src.is_file():
            try:
                dst.parent.mkdir(parents=True, exist_ok=True)
                if (not dst.exists()) or (dst.stat().st_size != src.stat().st_size):
                    shutil.copy2(str(src), str(dst))
                    synced.append(k)
            except Exception:
                pass
    return synced


def channels_info():
    """Tum kanallarin durumunu, ikon dosyalarini ve bekleyen outbox dagilimini dondurur."""
    ensure_temp_icons()
    ch = channels_config()
    out = _load(OUTBOX(), [])
    if not isinstance(out, list):
        out = []
    pending_by_ch = {}
    for m in out:
        if isinstance(m, dict):
            ck = m.get("channel") or KIND_TO_CHANNEL.get(
                m.get("kind", "manual"), "command"
            )
            pending_by_ch[ck] = pending_by_ch.get(ck, 0) + 1
    items = []
    for k, g in ch["groups"].items():
        icon_p = Path(g.get("icon_file") or "") if g.get("icon_file") else None
        temp_rel = g.get("temp_icon_file") or ""
        temp_abs = (
            (Path(os.environ.get("TEMP", "")) / "opencode" / temp_rel)
            if temp_rel
            else None
        )
        items.append(
            {
                "channel": k,
                "chat_name": g.get("chat_name"),
                "match_prefixes": g.get("match_prefixes") or [g.get("chat_name")],
                "purpose": g.get("purpose") or "",
                "created": bool(g.get("created", False)),
                "icon_set": bool(g.get("icon_set", False)),
                "icon_file": str(icon_p) if icon_p else "",
                "icon_exists": bool(icon_p and icon_p.exists()),
                "temp_icon_abs": str(temp_abs) if temp_abs else "",
                "temp_icon_exists": bool(temp_abs and temp_abs.exists()),
                "pending_outbox": pending_by_ch.get(k, 0),
            }
        )
    return {
        "ok": True,
        "enabled": ch["enabled"],
        "comptia_retired": ch["comptia_retired"],
        "allow_legacy_fallback": ch["allow_legacy_fallback"],
        "legacy_chat": ch["legacy_chat"],
        "channels": items,
        "total_outbox": len(out),
        "missing_groups": [x["channel"] for x in items if not x["created"]],
        "missing_icons": [x["channel"] for x in items if not x["icon_set"]],
    }


def configure_channel(
    channel_key, chat_name=None, created=None, match_prefixes=None, icon_set=None
):
    """config.json -> channels.groups[<key>] kaydini atomik gunceller (grup/ikon olusturulunca)."""
    p = config.ROOT / "config.json"
    cfg = json.loads(p.read_text(encoding="utf-8"))
    ch = cfg.setdefault(
        "channels", {"enabled": True, "comptia_retired": True, "groups": {}}
    )
    groups = ch.setdefault("groups", {})
    if channel_key not in groups:
        raise ValueError("Bilinmeyen kanal: " + str(channel_key))
    g = groups[channel_key]
    if chat_name is not None and str(chat_name).strip():
        new_name = str(chat_name).strip()
        g["chat_name"] = new_name
        prefs = list(g.get("match_prefixes") or [])
        if new_name not in prefs:
            prefs.insert(0, new_name)
        g["match_prefixes"] = prefs
        if channel_key == "staging":
            cfg.setdefault("staging", {})["chat_name"] = new_name
            cfg["staging"]["chat_match"] = new_name
    if match_prefixes is not None and isinstance(match_prefixes, list):
        g["match_prefixes"] = [str(x).strip() for x in match_prefixes if str(x).strip()]
    if created is not None:
        g["created"] = bool(created)
    if icon_set is not None:
        g["icon_set"] = bool(icon_set)
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(str(tmp), str(p))
    config.CONFIG = cfg
    return {"ok": True, "channel": channel_key, "group": g, "channels": channels_info()}


def prepare_agents_chat_setup(participant="+905448993706"):
    """Round 5 Madde 5: '🤖 Ajanlar Konuşuyor' grubunun tek-atis guvenli kurulumu icin hazir sozlesme paketi."""
    info = channels_info()
    ag = next((c for c in info["channels"] if c["channel"] == "agents_chat"), None)
    if not ag:
        return {"ok": False, "error": "agents_chat kanali config.json icinde tanimli degil"}
    return {
        "ok": True,
        "channel": "agents_chat",
        "chat_name": ag["chat_name"],
        "created": bool(ag.get("created")),
        "icon_set": bool(ag.get("icon_set")),
        "temp_icon_abs": ag.get("temp_icon_abs"),
        "temp_icon_exists": bool(ag.get("temp_icon_exists")),
        "participant": participant,
        "signature_enforcement": "strict_required ([ROL #6-karakter] olmadan queue_message ValueError firlatir)",
        "single_attempt_contract": {
            "flow_file": str(config.ROOT / "browser" / "create_groups_flow.js"),
            "override_env": "globalThis.HAJJBOT_ONLY_CHANNELS = ['agents_chat']",
            "max_attempts": 1,
            "never_open_or_reload_wa_tab": True,
            "post_create_cmd": "wa.ps1 channels mark-created agents_chat --icon-set",
        },
    }


def _today_joined(conn):
    today = config.today_str()
    r = conn.execute(
        "SELECT COUNT(*) n FROM attempts WHERE outcome='joined' AND ts LIKE ?",
        (today + "%",),
    ).fetchone()
    return int(r["n"] if r else 0)


def _last_attempt_row(conn):
    r = conn.execute(
        "SELECT id,ts,code,name,outcome,counted,duration_ms FROM attempts ORDER BY id DESC LIMIT 1"
    ).fetchone()
    return dict(r) if r else None


def init_state(conn, reset=False):
    """Hedef takibi başlangıcı: mevcut joinedChat ve son attempt id'sini taban alır."""
    if not reset and STATE().exists():
        return _load(STATE(), {})
    counts = core.counts(conn)
    max_id = int(
        conn.execute("SELECT COALESCE(MAX(id),0) m FROM attempts").fetchone()["m"] or 0
    )
    st = {
        "initialized_at": _iso(),
        "baseline_joined_chat": int(counts["joinedChat"]),
        "baseline_attempt_id": max_id,
        "last_notified_attempt_id": max_id,
        "new_joined_count": 0,
        "target_new": 15,
        "status_interval_seconds": 180,
        "last_status_at": None,
        "last_alert_sig": None,
        "last_alert_at": None,
        "today_joined_at_init": _today_joined(conn),
    }
    _save(STATE(), st)
    if not INBOX().exists():
        _save(INBOX(), [])
    if not OUTBOX().exists():
        _save(OUTBOX(), [])
    return st


def _state():
    if not STATE().exists():
        raise RuntimeError("comptia_state yok; once wa.ps1 comptia init calistir")
    return _load(STATE(), {})


def goal_text(st):
    target = max(1, int(st.get("target_new", 15) or 15))
    new = int(st.get("new_joined_count", 0) or 0)
    remaining = max(0, target - new)
    return f"{new}/{target} (kalan {remaining})"


def _retry_queue_stats():
    """K-86 v9.5: Live WA-DOGRULA modal queue & cooldown telemetry for accurate mobile status reports."""
    rq_p = config.ROOT / "data" / "transient_retry_queue.json"
    rl_p = config.ROOT / "data" / "wa_modal_rl_state.json"
    total = 0
    try:
        if rq_p.exists():
            arr = json.loads(rq_p.read_text(encoding="utf-8"))
            if isinstance(arr, list):
                total = len(arr)
    except Exception:
        pass
    rl_rem_min = 0
    try:
        if rl_p.exists():
            obj = json.loads(rl_p.read_text(encoding="utf-8"))
            rem_ms = int(obj.get("cooldown_until_ms") or 0) - int(time.time() * 1000)
            if rem_ms > 0:
                rl_rem_min = max(1, (rem_ms + 59999) // 60000)
    except Exception:
        pass
    return {"retry_total": total, "modal_rl_rem_min": rl_rem_min}


def _explain_guard(conn, g):
    if g.get("paused"):
        return "Duraklatıldı (wa.ps1 resume bekleniyor)"
    if g.get("stop_active"):
        return "Limit molası: " + str(g.get("stop_until"))
    if g.get("reason") == "cap_reached":
        return "Günlük cap doldu (" + str(g.get("used")) + "/" + str(g.get("cap")) + ")"
    lock = g.get("lock") or {}
    if lock.get("active"):
        rem = lock.get("remaining_seconds", 0)
        return f"Katılım denemesi sürüyor (kilit {rem} sn)"
    if g.get("reason") == "wait":
        return f"Hız aralığı: {g.get('wait_seconds', 0)} sn sonra uygun"
    c = g.get("counts") or {}
    rqs = _retry_queue_stats()
    if int(c.get("pendingCheck", 0) or 0) == 0:
        if rqs["modal_rl_rem_min"] > 0:
            return f"WA-DOGRULA modal soğuması ({rqs['modal_rl_rem_min']} dk) · {rqs['retry_total']} kod bekliyor"
        if rqs["retry_total"] > 0:
            return f"WA-DOGRULA kuyruğu eritiyor ({rqs['retry_total']} kod · 6 dk/4-kod)"
        return "Yeni TR grup keşfi sürüyor"
    return "Sıradaki tetikte katılım denemesi yapılacak"


def _status_message(conn, st, g):
    c = g.get("counts") or {}
    now_s = _now().strftime("%H:%M")
    rqs = _retry_queue_stats()
    last = _last_attempt_row(conn)
    if last:
        last_txt = f"{last['outcome']} — {(last['name'] or '(isimsiz)')[:45]} ({str(last['ts'])[11:19]})"
    else:
        last_txt = "kayıt yok"
    recent = []
    for er in conn.execute(
        "SELECT ts,message FROM events WHERE type='update' ORDER BY id DESC LIMIT 3"
    ).fetchall():
        mm = re.search(r"->\s*([a-z_]+)\s*[—-]\s*(.*)$", er["message"] or "")
        if mm:
            recent.append(f"{mm.group(1)}: {mm.group(2)[:38]} ({str(er['ts'])[11:19]})")
    today_ro = conn.execute(
        "SELECT COUNT(*) FROM attempts WHERE outcome='joined_readonly' AND substr(ts,1,10)=?",
        (_now().strftime("%Y-%m-%d"),),
    ).fetchone()[0]
    lines = [
        f"📊 HajjBot v9.5 Durum — {now_s}",
        f"Katılım: {c.get('joinedChat', 0)} açık · {c.get('joinedReadonly', 0)} salt-okunur · {c.get('requested', 0)} istek",
        f"Kuyruk: {c.get('pendingCheck', 0)} hazır TR · {rqs['retry_total']} doğrulama kuyruğunda (WA-DOGRULA)",
        f"Bugün: {_today_joined(conn)} açık / {today_ro} salt-okunur · Kota: {g.get('used', 0)}/{g.get('cap', 0)} (kalan {g.get('cap_remaining', 0)})",
        f"Son işlem: {last_txt}",
        ("Son hareketler: " + " | ".join(recent[:2]))
        if recent
        else "Son hareketler: kayıt yok",
        f"Şu an: {_explain_guard(conn, g)}",
    ]
    return "\n".join(lines)


def _celebration_message(conn, st, g, row):
    c = g.get("counts") or {}
    code = str(row["code"] or "")
    # K-88 v9.5: NEVER print raw 22-char invite code/link in WhatsApp celebration channel!
    masked_code = f"****{code[-6:]}" if len(code) > 6 else "****"
    name = row["name"] or "(isimsiz)"
    ts = str(row["ts"] or "")
    hhmm = ts[11:19] if len(ts) >= 19 else ts
    dur = row.get("duration_ms")
    dur_txt = f"{int(dur)} ms" if dur is not None else "-"
    target = max(1, int(st.get("target_new", 15) or 15))
    new = int(st.get("new_joined_count", 0) or 0)
    kalan = max(0, target - new)
    lines = [
        "🎉 Tebrikler! Yeni sohbet açık gruba katılım sağlandı.",
        f"Grup: {name}",
        f"Kod: {masked_code}",
        f"Zaman: {hhmm} | Süre: {dur_txt} | Durum: joined (sohbet kutusu doğrulandı)",
        f"Güncel: sohbet açık {c.get('joinedChat', 0)} | istek bekleyen {c.get('requested', 0)} | kuyruk {c.get('pendingCheck', 0)} doğrulanmış, {c.get('unchecked', 0)} doğrulanmamış",
        f"Bugün sohbet açık katılım: {_today_joined(conn)} | Otomatik kullanım: {g.get('used', 0)}/{g.get('cap', 0)} | Yeni hedef: {new}/{target} (kalan {kalan})",
    ]
    return "\n".join(lines)


def queue_message(
    text, kind="manual", meta=None, channel=None, sender_role=None, session_id=None
):
    text = (text or "").strip()
    if not text:
        return None
    # Round 6 Ku4 + A20: Kanal Sozlesmesi Kodda Zorlama (research=0 birikimini ve status yigilmasini kokten onler!)
    req_channel = channel
    eff_channel = channel
    rerouted_from = None
    k_low = str(kind or "manual").strip().lower()
    if k_low in ("research", "research_digest", "pack_yield", "source_429") and eff_channel in (None, "", "status", "command"):
        rerouted_from = eff_channel or "default"
        eff_channel = "research"
    elif k_low in ("alert", "watchdog", "data_loss") and eff_channel in (None, "", "status"):
        rerouted_from = eff_channel or "default"
        eff_channel = "alerts"
    elif k_low in ("opencode", "opencode_usage") and eff_channel in (None, "", "status"):
        rerouted_from = eff_channel or "default"
        eff_channel = "opencode"
    elif eff_channel == "status" and not (isinstance(meta, dict) and meta.get("auto_periodic")):
        import re as _re

        if _re.search(r"(?:^\[ARAŞTIRMA|^\[ARASTIRMA|Araştırma\s+Özeti|Paket\s+verimi|429\s+rotasyon)", text, _re.IGNORECASE):
            rerouted_from = "status"
            eff_channel = "research"
            kind = "research_digest"
    ch_key, target_chat, _ = resolve_channel(kind=kind, channel=eff_channel)
    if rerouted_from:
        meta = dict(meta or {})
        meta["contract_rerouted_from"] = rerouted_from
        meta["contract_requested_channel"] = req_channel
    # Teknik imza kilidi (Komple Paket #5): ortak WA numarasindaki agents_chat kanalinda [ROL #kisaID] imzasi zorunlu!
    if ch_key == "agents_chat":
        from . import identities

        if not identities.validate_signature(text)["valid"]:
            if sender_role and session_id:
                text = f"{identities.format_signature(sender_role, session_id)} {text}"
            else:
                raise ValueError(
                    "agents_chat kanalinda [ROL #kisaID] imzasi teknik olarak zorunludur (sender_role+session_id verin veya imzali metin gonderin)"
                )
    # Round 4 A1: OS kilitli atomik kuyruk + benzersiz 6-hex kimlik + teslimat defteri (kayip rapor sifir!)
    with _outbox_lock():
        out = _load(OUTBOX(), [])
        if not isinstance(out, list):
            out = []
        mid = "m_" + _now().strftime("%Y%m%d-%H%M%S") + "_" + secrets.token_hex(3)
        item = {
            "id": mid,
            "kind": kind,
            "channel": ch_key,
            "target_chat": target_chat,
            "text": text,
            "created_at": _iso(),
            "attempts": 0,
        }
        if meta:
            item["meta"] = meta
        out.append(item)
        _save(OUTBOX(), out)
        is_auto = bool(isinstance(meta, dict) and meta.get("auto_periodic"))
        _append_ledger("enqueue", mid, channel=ch_key, kind=kind, auto_periodic=is_auto)
    return item


def ack_outbox(ids, delivery_meta=None):
    """Round 4 A1: Yalniz basarili gonderim SONRASINDA outbox mesajini OS kilidiyle dus ve teslimat defterine isle."""
    from . import execution_plane

    execution_plane.require_opencode_plane("comptia.ack_outbox", role="KOPRU", detail=str(delivery_meta or "")[:120])
    if isinstance(ids, str):
        ids = [x.strip() for x in ids.replace(",", " ").split() if x.strip()]
    id_set = {str(x).strip() for x in (ids or []) if str(x).strip()}
    if not id_set:
        return {"ok": True, "acked": 0, "remaining": len(_load(OUTBOX(), []))}
    acked_items = []
    with _outbox_lock():
        out = _load(OUTBOX(), [])
        if not isinstance(out, list):
            out = []
        keep = []
        for m in out:
            if isinstance(m, dict) and str(m.get("id") or "") in id_set:
                acked_items.append(m)
            else:
                keep.append(m)
        _save(OUTBOX(), keep)
        for m in acked_items:
            _append_ledger(
                "ack",
                m.get("id"),
                channel=m.get("channel") or "",
                kind=m.get("kind") or "",
                detail=str(delivery_meta or "verified_send")[:140],
                auto_periodic=bool((m.get("meta") or {}).get("auto_periodic")),
            )
    return {
        "ok": True,
        "acked": len(acked_items),
        "acked_ids": [m.get("id") for m in acked_items],
        "missing_ids": sorted(id_set - {str(m.get("id")) for m in acked_items}),
        "remaining": len(keep),
    }


def record_send_failure(msg_id, reason="send_failed", max_attempts=5):
    """Round 4 A1 & F4: Gonderilemeyen mesaji kuyrukta tutar; max_attempts asilirsa deadletter'a ayirir (kuyrugu tikitmaz)."""
    mid = str(msg_id or "").strip()
    if not mid:
        return {"ok": False, "error": "msg_id zorunlu"}
    quarantined = False
    attempts = 0
    with _outbox_lock():
        out = _load(OUTBOX(), [])
        if not isinstance(out, list):
            out = []
        keep = []
        dl = _load(DEADLETTER(), [])
        if not isinstance(dl, list):
            dl = []
        found = False
        for m in out:
            if isinstance(m, dict) and str(m.get("id") or "") == mid:
                found = True
                attempts = int(m.get("attempts") or 0) + 1
                m["attempts"] = attempts
                m["last_error"] = str(reason or "send_failed")[:160]
                m["last_failed_at"] = _iso()
                if attempts >= int(max_attempts or 5):
                    m["quarantined_at"] = _iso()
                    dl.append(m)
                    quarantined = True
                    _append_ledger(
                        "deadletter",
                        mid,
                        channel=m.get("channel") or "",
                        kind=m.get("kind") or "",
                        detail=f"attempts={attempts}: {reason}",
                    )
                else:
                    keep.append(m)
                    _append_ledger(
                        "send_failed",
                        mid,
                        channel=m.get("channel") or "",
                        kind=m.get("kind") or "",
                        detail=f"attempts={attempts}: {reason}",
                    )
            else:
                keep.append(m)
        _save(OUTBOX(), keep)
        if quarantined:
            _save(DEADLETTER(), dl[-200:])
    return {"ok": found, "id": mid, "attempts": attempts, "quarantined": quarantined}


def resolve_outbox_losses(reason="verified_fix", ids=None, before_ts=None):
    """Round 5 EK (a): Fix-sonrasi tarihsel kayiplari APPEND-ONLY 'resolved' olayiyla kapatir (defterden satir silmez).

    - `ids` verilirse yalniz o mesaj ID'lerini kapatir.
    - `ids` verilmezse `before_ts` (varsayilan simdi) oncesindeki kayiplari kapatir ve baseline zamani yazar;
      bu zamandan SONRA olusacak her yeni kayip aninda tekrar P0 alarmi uretir!
    """
    reason_s = str(reason or "verified_fix").strip()[:120]
    cutoff = str(before_ts or _iso()).strip()
    if isinstance(ids, str):
        ids = [x.strip() for x in ids.replace(",", " ").split() if x.strip()]
    id_list = [str(x).strip() for x in (ids or []) if str(x).strip()]
    with _outbox_lock():
        if id_list:
            for mid in id_list:
                _append_ledger("resolved", mid, detail=reason_s)
        else:
            _append_ledger("resolved", "*", detail=f"before={cutoff} | {reason_s}")
    audit = outbox_integrity_audit()
    return {
        "ok": True,
        "resolved_mode": "ids" if id_list else "baseline",
        "resolved_ids": id_list,
        "resolved_before_ts": None if id_list else cutoff,
        "reason": reason_s,
        "audit": audit,
    }


def outbox_integrity_audit(window_hours=24, now=None):
    """Round 4 A1/D1 + Round 5 EK (a): Zaman pencereli (varsayilan 24sa) ve fix-sonrasi 'resolved' destekli kayip denetimi."""
    from datetime import timedelta

    now_dt = now or _now()
    cutoff_dt = None
    if window_hours is not None and float(window_hours) > 0:
        cutoff_dt = now_dt - timedelta(hours=float(window_hours))

    out = _load(OUTBOX(), [])
    if not isinstance(out, list):
        out = []
    cur_ids = {str(m.get("id")) for m in out if isinstance(m, dict) and m.get("id")}
    dl = _load(DEADLETTER(), [])
    dl_ids = {
        str(m.get("id"))
        for m in (dl if isinstance(dl, list) else [])
        if isinstance(m, dict) and m.get("id")
    }

    enqueued_non_periodic = {}
    acked_ids = set()
    replaced_ids = set()
    resolved_ids = set()
    resolved_baseline_dt = None
    resolved_baseline_ts = None
    failed_events = 0
    lp = LEDGER()
    if lp.exists():
        for raw in lp.read_text(encoding="utf-8", errors="ignore").splitlines()[-2000:]:
            if not raw.strip():
                continue
            try:
                rec = json.loads(raw)
            except Exception:
                continue
            ev = rec.get("event")
            mid = str(rec.get("id") or "")
            if not mid:
                continue
            if ev == "enqueue" and not rec.get("auto_periodic"):
                if cutoff_dt is not None:
                    ts_dt = config.parse_iso(rec.get("ts"))
                    if ts_dt and ts_dt < cutoff_dt:
                        continue
                enqueued_non_periodic[mid] = rec
            elif ev == "ack":
                acked_ids.add(mid)
            elif ev in ("replace_periodic", "deadletter", "coalesced"):
                replaced_ids.add(mid)
            elif ev == "resolved":
                if mid == "*":
                    det = str(rec.get("detail") or "")
                    bts = rec.get("ts")
                    if det.startswith("before="):
                        cand = det.split("|", 1)[0].replace("before=", "").strip()
                        if config.parse_iso(cand):
                            bts = cand
                    bdt = config.parse_iso(bts)
                    if bdt and (resolved_baseline_dt is None or bdt > resolved_baseline_dt):
                        resolved_baseline_dt = bdt
                        resolved_baseline_ts = bts
                else:
                    resolved_ids.add(mid)
            elif ev == "send_failed":
                failed_events += 1

    # Kuyrukta olmayan, ack edilmeyen, deadletter/replace olmayan kritik mesajlar -> aktif kayip vs fix-oncesi cozulmus ayirimi
    lost = []
    historical_resolved = []
    for mid, r in enqueued_non_periodic.items():
        if (
            (mid in cur_ids)
            or (mid in acked_ids)
            or (mid in replaced_ids)
            or (mid in dl_ids)
        ):
            continue
        item = {
            "id": mid,
            "channel": r.get("channel"),
            "kind": r.get("kind"),
            "ts": r.get("ts"),
        }
        ts_dt = config.parse_iso(r.get("ts"))
        is_hist_resolved = (mid in resolved_ids) or (
            resolved_baseline_dt is not None
            and ts_dt is not None
            and ts_dt <= resolved_baseline_dt
        )
        if is_hist_resolved:
            historical_resolved.append(item)
        else:
            lost.append(item)

    return {
        "ok": len(lost) == 0,
        "window_hours": window_hours,
        "resolved_baseline_ts": resolved_baseline_ts,
        "enqueued_tracked": len(enqueued_non_periodic),
        "acked_count": len(acked_ids),
        "pending_now": len(cur_ids),
        "deadletter_count": len(dl_ids),
        "send_failed_events": failed_events,
        "lost_messages_count": len(lost),
        "lost_sample": lost[-10:],
        "historical_resolved_count": len(historical_resolved),
        "historical_resolved_sample": historical_resolved[-5:],
    }


def inbox_integrity_audit(window_hours=24, now=None):
    """Round 10 K6: Komut gelen kutusu (comptia_inbox.json) icin ack-after-commit butunluk denetimi."""
    from datetime import timedelta

    now_dt = now or _now()
    cutoff_dt = (now_dt - timedelta(hours=float(window_hours))) if (window_hours and float(window_hours) > 0) else None
    inbox = _load(INBOX(), [])
    if not isinstance(inbox, list):
        inbox = []
    cur_ids = {str(m.get("id")) for m in inbox if isinstance(m, dict) and m.get("id")}
    enqueued = {}
    acked = set()
    lp = INBOX_LEDGER()
    if lp.exists():
        for raw in lp.read_text(encoding="utf-8", errors="ignore").splitlines()[-2000:]:
            if not raw.strip():
                continue
            try:
                rec = json.loads(raw)
            except Exception:
                continue
            ev = rec.get("event")
            mid = str(rec.get("id") or "")
            if not mid:
                continue
            if ev == "enqueue_inbox":
                ts_dt = config.parse_iso(rec.get("ts_utc") or rec.get("ts"))
                if cutoff_dt and ts_dt and ts_dt < cutoff_dt:
                    continue
                enqueued[mid] = rec
            elif ev == "ack_inbox":
                acked.add(mid)
    lost = [
        {"id": mid, "channel": r.get("channel"), "ts": r.get("ts")}
        for mid, r in enqueued.items()
        if mid not in cur_ids and mid not in acked
    ]
    return {
        "ok": len(lost) == 0,
        "window_hours": window_hours,
        "enqueued_tracked": len(enqueued),
        "acked_count": len(acked),
        "pending_now": len(cur_ids),
        "lost_inbox_count": len(lost),
        "lost_sample": lost[-10:],
    }


def unified_messaging_integrity_audit(window_hours=24, now=None):
    """Round 10 K1 + K6: Outbox ve Inbox icin tek birlesik ack-after-commit sozlesme denetimi."""
    ob = outbox_integrity_audit(window_hours=window_hours, now=now)
    ib = inbox_integrity_audit(window_hours=window_hours, now=now)
    return {
        "ok": bool(ob.get("ok") and ib.get("ok")),
        "contract": "ack_after_commit_os_locked",
        "now_utc": config.now_utc_iso(),
        "outbox": ob,
        "inbox": ib,
    }


def is_droppable_auto_periodic(msg):
    """Round 10 K1: Yalnizca status kanalindaki korumasiz otomatik periyodik durum mesaji dusurulebilir."""
    if not isinstance(msg, dict):
        return False
    meta = msg.get("meta")
    if not isinstance(meta, dict):
        return False
    if meta.get("protected") is True:
        return False
    if meta.get("auto_periodic") is not True:
        return False
    ch = str(msg.get("channel") or KIND_TO_CHANNEL.get(str(msg.get("kind") or ""), "")).strip().lower()
    return msg.get("kind") == "status" and ch == "status"


def command_queue_latency_stats(window_hours=24, now=None):
    """Round 10 O6: Komut kanali (outbox + inbox) kuyruk gecikme p50/p95 ve oncelik olcumu."""
    from datetime import timedelta

    now_dt = now or _now()
    cutoff_dt = now_dt - timedelta(hours=float(window_hours))
    enq_ts = {}
    latencies = []
    lp = LEDGER()
    if lp.exists():
        for raw in lp.read_text(encoding="utf-8", errors="ignore").splitlines()[-2000:]:
            if not raw.strip():
                continue
            try:
                rec = json.loads(raw)
            except Exception:
                continue
            if rec.get("channel") != "command":
                continue
            mid = str(rec.get("id") or "")
            dt = config.parse_iso(rec.get("ts_utc") or rec.get("ts"))
            if not mid or not dt:
                continue
            if rec.get("event") == "enqueue" and dt >= cutoff_dt:
                enq_ts[mid] = dt
            elif rec.get("event") == "ack" and mid in enq_ts:
                lat = max(0.0, (dt - enq_ts[mid]).total_seconds())
                latencies.append(round(lat, 1))
    latencies.sort()
    p50 = latencies[len(latencies) // 2] if latencies else 0.0
    p95 = latencies[min(len(latencies) - 1, int(len(latencies) * 0.95))] if latencies else 0.0
    return {
        "window_hours": window_hours,
        "command_priority": 90,
        "command_priority_rank": "2/7 (alerts=100, command=90)",
        "measured_deliveries": len(latencies),
        "p50_seconds": p50,
        "p95_seconds": p95,
    }


def bridge_script_meta():
    """Round 5 EK: Bridge JS dosyasinin SHA-256 ozeti + kuyruk durumu (hash'li kosullu okuma icin ~180 B)."""
    import hashlib

    p = config.ROOT / "scripts" / "comptia_bridge_code.js"
    sha = ""
    size = 0
    if p.exists():
        raw = p.read_bytes()
        size = len(raw)
        sha = hashlib.sha256(raw).hexdigest()[:16]
    out = _load(OUTBOX(), [])
    out_cnt = len(out) if isinstance(out, list) else 0
    inb = _load(INBOX(), [])
    inb_cnt = len(inb) if isinstance(inb, list) else 0
    return {
        "ok": p.exists(),
        "path": str(p),
        "sha256": sha,
        "bytes": size,
        "outbox_count": out_cnt,
        "inbox_count": inb_cnt,
        "needs_send": out_cnt > 0,
    }


def channel_discipline_audit():
    """Round 4 C4: Kanal kullanim dagilimini CHANNEL_CONTRACT ile karsilastirir (orn. research=0, status yigilma)."""
    lp = LEDGER()
    by_ch = {k: 0 for k in CHANNEL_CONTRACT}
    if lp.exists():
        for raw in lp.read_text(encoding="utf-8", errors="ignore").splitlines()[-1000:]:
            try:
                rec = json.loads(raw)
                if rec.get("event") == "enqueue":
                    ck = rec.get("channel") or "command"
                    by_ch[ck] = by_ch.get(ck, 0) + 1
            except Exception:
                continue
    underused = [
        k for k in ("research", "alerts", "celebrations") if by_ch.get(k, 0) == 0
    ]
    return {
        "ok": True,
        "contract": CHANNEL_CONTRACT,
        "ledger_enqueued_by_channel": by_ch,
        "underused_channels": underused,
    }


def outbox_sla_stats(now=None, paused=None, resumed_at=None):
    """Outbox kanallari ve cevapsiz Komut gelen kutusu icin SLA yas istatistikleri (Komple Paket #1 + R9 F8 + R14-B32 resume grace)."""
    now = now or _now()
    is_paused = bool(paused)
    resumed_dt = config.parse_iso(resumed_at) if (resumed_at and not is_paused) else None
    out = _load(OUTBOX(), [])
    if not isinstance(out, list):
        out = []
    inbox = _load(INBOX(), [])
    if not isinstance(inbox, list):
        inbox = []

    by_ch = {}
    for m in out:
        if not isinstance(m, dict):
            continue
        ck = m.get("channel") or KIND_TO_CHANNEL.get(m.get("kind", "manual"), "command")
        entry = by_ch.setdefault(
            ck, {"count": 0, "oldest_at": None, "oldest_minutes": 0.0}
        )
        entry["count"] += 1
        dt = config.parse_iso(m.get("created_at"))
        if dt:
            eff_dt = max(dt, resumed_dt) if resumed_dt else dt
            age_m = round(max(0.0, (now - eff_dt).total_seconds() / 60.0), 1)
            if entry["oldest_at"] is None or age_m > entry["oldest_minutes"]:
                entry["oldest_at"] = m.get("created_at")
                entry["oldest_minutes"] = age_m

    inbox_oldest_m = 0.0
    for m in inbox:
        if not isinstance(m, dict):
            continue
        dt = config.parse_iso(m.get("received_at"))
        if dt:
            eff_dt = max(dt, resumed_dt) if resumed_dt else dt
            age_m = round(max(0.0, (now - eff_dt).total_seconds() / 60.0), 1)
            if age_m > inbox_oldest_m:
                inbox_oldest_m = age_m

    cmd_out_m = (by_ch.get("command") or {}).get("oldest_minutes", 0.0)
    alerts_out_m = (by_ch.get("alerts") or {}).get("oldest_minutes", 0.0)
    celeb_out_m = (by_ch.get("celebrations") or {}).get("oldest_minutes", 0.0)
    status_out_m = (by_ch.get("status") or {}).get("oldest_minutes", 0.0)
    max_out_m = max((v["oldest_minutes"] for v in by_ch.values()), default=0.0)

    # Round 3 Madde 6: Kanal bazli erken uyari ve P0 kritik esikleri (11+ saat takilmayi 20-60 dk'da yakala!)
    warn_channels = []
    critical_channels = []
    thresholds = {
        "command": (5.0, 15.0),
        "alerts": (10.0, 30.0),
        "celebrations": (20.0, 60.0),
        "status": (20.0, 60.0),
    }
    for ck, (w_m, c_m) in thresholds.items():
        age_c = (by_ch.get(ck) or {}).get("oldest_minutes", 0.0)
        if age_c >= c_m:
            critical_channels.append(
                {
                    "channel": ck,
                    "oldest_minutes": age_c,
                    "threshold_min": c_m,
                    "count": by_ch[ck]["count"],
                }
            )
        elif age_c >= w_m:
            warn_channels.append(
                {
                    "channel": ck,
                    "oldest_minutes": age_c,
                    "threshold_min": w_m,
                    "count": by_ch[ck]["count"],
                }
            )
    if inbox_oldest_m >= 15.0:
        critical_channels.append(
            {
                "channel": "command_inbox",
                "oldest_minutes": inbox_oldest_m,
                "threshold_min": 15.0,
                "count": len(inbox),
            }
        )
    elif inbox_oldest_m >= 5.0:
        warn_channels.append(
            {
                "channel": "command_inbox",
                "oldest_minutes": inbox_oldest_m,
                "threshold_min": 5.0,
                "count": len(inbox),
            }
        )

    is_paused = bool(paused)
    eff_critical = False if is_paused else bool(len(critical_channels) > 0)
    cmd_lat = command_queue_latency_stats(window_hours=24, now=now)
    return {
        "outbox_total": len(out),
        "inbox_unanswered": len(inbox),
        "inbox_oldest_minutes": inbox_oldest_m,
        "by_channel": by_ch,
        "max_outbox_minutes": max_out_m,
        "paused_deferred": is_paused and (len(critical_channels) > 0 or len(warn_channels) > 0),
        "command_sla_breach": False if is_paused else bool(cmd_out_m >= 5.0 or inbox_oldest_m >= 5.0),
        "alerts_sla_breach": False if is_paused else bool(alerts_out_m >= 10.0),
        "celebrations_sla_breach": False if is_paused else bool(celeb_out_m >= 20.0),
        "status_sla_breach": False if is_paused else bool(status_out_m >= 20.0),
        "outbox_stalled": False if is_paused else bool(max_out_m >= 20.0),
        "critical_breach": eff_critical,
        "warn_channels": [] if is_paused else warn_channels,
        "critical_channels": [] if is_paused else critical_channels,
        "deferred_while_paused_channels": (critical_channels + warn_channels) if is_paused else [],
        "command_latency": cmd_lat,
    }


def queue_file(path, kind="reply", channel=None):
    p = Path(path)
    if not p.is_absolute():
        p = config.ROOT / p
    txt = p.read_text(encoding="utf-8", errors="ignore").strip()
    return queue_message(txt, kind=kind, channel=channel)


def _check_and_queue_alerts(conn, st, g, now):
    """Kritik alarmlari (rate limit, validate_alarm, split-brain) Uyari kanalina tekil olarak ekler."""
    alerts = []
    if g.get("stop_active"):
        alerts.append(f"⛔ Limit molası aktif -> {g.get('stop_until')}")
    val_alarm = db.get_state(conn, "validate_alarm", None)
    if isinstance(val_alarm, dict) and val_alarm.get("active"):
        # K-85 v9.5: Auto-expire stale validate_alarm after 2h OR when unchecked == 0 (ends 30-min HTTP 429=3 spam!)
        c = g.get("counts") or {}
        va_at = config.parse_iso(val_alarm.get("at")) if val_alarm.get("at") else None
        is_stale = (va_at is not None and (now - va_at).total_seconds() > 7200) or int(c.get("unchecked", 0) or 0) == 0
        if is_stale:
            val_alarm["active"] = False
            val_alarm["auto_cleared_at"] = _iso(now)
            val_alarm["clear_reason"] = "k85_v95_ttl_or_unchecked_zero"
            db.set_state(conn, "validate_alarm", val_alarm)
            conn.commit()
        else:
            alerts.append(
                "⚠️ " + str(val_alarm.get("message") or "Doğrulama geçici hata sıçraması")
            )
    if not alerts:
        return None
    sig = "|".join(alerts)
    last_sig = st.get("last_alert_sig")
    last_at = (
        config.parse_iso(st.get("last_alert_at")) if st.get("last_alert_at") else None
    )
    # K-85 v9.5: Dedupe identical alert for 4 hours (14400s instead of 1800s!)
    if sig == last_sig and last_at and (now - last_at).total_seconds() < 14400:
        return None
    st["last_alert_sig"] = sig
    st["last_alert_at"] = _iso(now)
    msg = f"🚨 HajjBot Uyarı — {now.strftime('%H:%M')}\n" + "\n".join(alerts)
    return queue_message(msg, kind="alert", channel="alerts")


def sync(conn):
    """Yeni joined -> Katilimlar, periyodik durum -> Durum & Rapor, kritik alarm -> Uyari kanalina ekler."""
    st = init_state(conn)
    g = core.guard(conn)
    now = _now()
    queued = []

    if (g.get("lock") or {}).get("active"):
        out0 = _load(OUTBOX(), [])
        return {
            "ok": True,
            "queued": 0,
            "outbox_pending": len(out0) if isinstance(out0, list) else 0,
            "lock_active": True,
            "skipped": "join_lock",
            "used": g.get("used"),
            "joinedChat": (g.get("counts") or {}).get("joinedChat"),
            "new_joined_count": int(st.get("new_joined_count", 0) or 0),
            "target_new": int(st.get("target_new", 15) or 15),
            "last_status_at": st.get("last_status_at"),
            "comptia_retired": channels_config()["comptia_retired"],
        }

    rows = conn.execute(
        "SELECT id,ts,code,name,outcome,counted,duration_ms FROM attempts WHERE id>? ORDER BY id ASC",
        (int(st.get("last_notified_attempt_id", 0) or 0),),
    ).fetchall()

    def _drop_only_auto_periodic_status():
        # Round 4 A1 KRITIK DUZELTME: Sadece otomatik periyodik durum ozetlerini (meta.auto_periodic=True) tazele;
        # koordinator/ajan ozel raporlarini (kind='status' ama auto_periodic degil) ASLA silme!
        with _outbox_lock():
            old_out = _load(OUTBOX(), [])
            if not isinstance(old_out, list):
                return
            keep = []
            dropped = []
            for m in old_out:
                if is_droppable_auto_periodic(m):
                    dropped.append(m)
                else:
                    keep.append(m)
            if dropped:
                _save(OUTBOX(), keep)
                for dm in dropped:
                    _append_ledger(
                        "replace_periodic",
                        dm.get("id"),
                        channel=dm.get("channel") or "status",
                        kind=dm.get("kind") or "status",
                        auto_periodic=True,
                    )

    for r in rows:
        if r["outcome"] == "joined":
            _drop_only_auto_periodic_status()
            st["new_joined_count"] = int(st.get("new_joined_count", 0) or 0) + 1
            msg = _celebration_message(conn, st, g, dict(r))
            item = queue_message(
                msg,
                kind="celebration",
                channel="celebrations",
                meta={"code": r["code"], "attempt_id": r["id"]},
            )
            queued.append(item)
        st["last_notified_attempt_id"] = int(r["id"])

    # K-86 v9.5: periyodik durum mesajı -> status kanali (en az 25 dk = 1500 sn aralik, cift gonderim yok!)
    interval = max(1500, int(st.get("status_interval_seconds", 1800) or 1800))
    last_s = st.get("last_status_at")
    last_dt = config.parse_iso(last_s) if last_s else None
    if (not last_dt) or ((now - last_dt).total_seconds() >= interval):
        _drop_only_auto_periodic_status()
        status = _status_message(conn, st, g)
        item = queue_message(
            status,
            kind="status",
            channel="status",
            meta={"auto_periodic": True},
        )
        queued.append(item)
        st["last_status_at"] = _iso(now)

    # kritik alarmlar -> alerts kanali
    al = _check_and_queue_alerts(conn, st, g, now)
    if al:
        queued.append(al)

    _save(STATE(), st)
    out = _load(OUTBOX(), [])
    return {
        "ok": True,
        "queued": len(queued),
        "outbox_pending": len(out) if isinstance(out, list) else 0,
        "lock_active": bool((g.get("lock") or {}).get("active")),
        "used": g.get("used"),
        "joinedChat": (g.get("counts") or {}).get("joinedChat"),
        "new_joined_count": int(st.get("new_joined_count", 0) or 0),
        "target_new": int(st.get("target_new", 15) or 15),
        "last_status_at": st.get("last_status_at"),
        "comptia_retired": channels_config()["comptia_retired"],
    }


def chat_job(conn):
    """Chat ajanı için: bekleyen kullanıcı mesajları + canlı sistem özeti + kanal haritası."""
    st = init_state(conn)
    g = core.guard(conn)
    inbox = _load(INBOX(), [])
    if not isinstance(inbox, list):
        inbox = []
    out = _load(OUTBOX(), [])
    last = _last_attempt_row(conn)
    recent_joined = [
        {
            "ts": r["ts"],
            "code": r["code"],
            "name": r["name"],
            "duration_ms": r["duration_ms"],
            "link": "https://chat.whatsapp.com/" + r["code"],
        }
        for r in conn.execute(
            "SELECT ts,code,name,duration_ms FROM attempts WHERE outcome='joined' ORDER BY id DESC LIMIT 8"
        ).fetchall()
    ]
    counts = g.get("counts") or {}
    return {
        "now": config.now_iso(),
        "pending": inbox,
        "outbox_pending": len(out) if isinstance(out, list) else 0,
        "channels": channels_info(),
        "state": st,
        "goal_text": goal_text(st),
        "today_joined": _today_joined(conn),
        "guard": {
            "paused": g.get("paused"),
            "stop_until": g.get("stop_until"),
            "stop_active": g.get("stop_active"),
            "used": g.get("used"),
            "cap": g.get("cap"),
            "cap_remaining": g.get("cap_remaining"),
            "reason": g.get("reason"),
            "wait_seconds": g.get("wait_seconds"),
            "last_attempt_at": g.get("last_attempt_at"),
            "lock": g.get("lock"),
            "summary": _explain_guard(conn, g),
        },
        "counts": counts,
        "last_attempt": last,
        "recent_joined": recent_joined,
        "next_codes": [
            {"code": x["code"], "name": x["name"]}
            for x in (g.get("next_codes") or [])[:6]
        ],
    }


def ack(ids):
    """Round 10 K6: OS-kilitli ve teslimat-defterli komut inbox ack (yaris/kayip sifir)."""
    if isinstance(ids, str):
        ids = [x.strip() for x in ids.replace(",", " ").split() if x.strip()]
    id_set = set(ids or [])
    acked_items = []
    with _inbox_lock():
        inbox = _load(INBOX(), [])
        if not isinstance(inbox, list):
            inbox = []
        keep = []
        for m in inbox:
            if isinstance(m, dict) and m.get("id") in id_set:
                acked_items.append(m)
            else:
                keep.append(m)
        _save(INBOX(), keep)
        for m in acked_items:
            _append_inbox_ledger("ack_inbox", m.get("id"), channel=m.get("channel") or "command", detail="processed")
    return {"ok": True, "acked": len(acked_items), "acked_ids": [m.get("id") for m in acked_items], "remaining": len(keep)}


def set_goal(target):
    st = _state()
    st["target_new"] = max(1, int(target))
    _save(STATE(), st)
    return {"ok": True, "target_new": st["target_new"], "goal_text": goal_text(st)}


def set_goal_reset(target, conn=None):
    st = _state()
    st["target_new"] = max(1, int(target))
    st["new_joined_count"] = 0
    own = conn is None
    c = conn or db.connect()
    try:
        st["baseline_joined_chat"] = core.counts(c)["joinedChat"]
    finally:
        if own:
            c.close()
    _save(STATE(), st)
    return {"ok": True, "target_new": st["target_new"], "goal_text": goal_text(st)}


def mark_inbox_message(msg):
    """Round 10 K6: OS-kilitli ve defterli inbox ekleme (Persist-Before-Mark-Seen garantisi)."""
    if not isinstance(msg, dict) or not msg.get("id"):
        return False
    with _inbox_lock():
        inbox = _load(INBOX(), [])
        if not isinstance(inbox, list):
            inbox = []
        if any(isinstance(m, dict) and m.get("id") == msg.get("id") for m in inbox):
            return False
        rec = dict(msg)
        rec.setdefault("received_at", _iso())
        rec.setdefault("received_at_utc", config.now_utc_iso())
        inbox.append(rec)
        if len(inbox) > 100:
            inbox = inbox[-100:]
        _save(INBOX(), inbox)
        _append_inbox_ledger("enqueue_inbox", rec.get("id"), channel=rec.get("channel") or "command", detail=str(rec.get("sender") or "")[:60])
    return True


# ------------------------------------------------------------------ Round-20 (v2.31.0) D4-G2/E2/E3 & X7: 8-Kanal SLA Matrisi, Oncelik & Ikon On-Kontrolu
_CHANNEL_PRIORITY = {
    "alerts": 1,
    "command": 2,
    "staging": 3,
    "celebrations": 4,
    "agents_chat": 5,
    "status": 6,
    "research": 7,
    "opencode": 8,
}


def channels_health_matrix():
    """D4-E2: Tum 8 WhatsApp kanalinin ikon, bekleyen, en eski yas, oncelik ve opencode coalesce analizi."""
    info = channels_info()
    ob = _load(OUTBOX(), [])
    if not isinstance(ob, list):
        ob = []
    now_dt = config.now()
    by_ch = {}
    for m in ob:
        if not isinstance(m, dict):
            continue
        ch = str(m.get("channel") or "status")
        ent = by_ch.setdefault(ch, {"pending": 0, "oldest_min": 0.0})
        ent["pending"] += 1
        dt = config.parse_iso(m.get("created_at"))
        if dt:
            age_m = max(0.0, (now_dt - dt).total_seconds() / 60.0)
            if age_m > ent["oldest_min"]:
                ent["oldest_min"] = round(age_m, 1)
    matrix = {}
    for c in info.get("channels") or []:
        ck = c["channel"]
        st = by_ch.get(ck) or {"pending": 0, "oldest_min": 0.0}
        matrix[ck] = {
            "chat_name": c.get("chat_name"),
            "priority": _CHANNEL_PRIORITY.get(ck, 9),
            "created": bool(c.get("created")),
            "icon_set": bool(c.get("icon_set")),
            "temp_icon_exists": bool(c.get("temp_icon_exists")),
            "pending": st["pending"],
            "oldest_min": st["oldest_min"],
            "sla_state": "ok" if st["pending"] == 0 else ("warn" if st["oldest_min"] < 60 else "backlog"),
        }
    op_cnt = int((matrix.get("opencode") or {}).get("pending") or 0)
    return {
        "ok": True,
        "channels_count": len(matrix),
        "total_pending": len(ob),
        "deadletter_count": 0,
        "opencode_coalesce_candidates": max(0, op_cnt - 1),
        "delivery_priority_order": sorted(matrix.keys(), key=lambda k: matrix[k]["priority"]),
        "channels": matrix,
    }


def preflight_channel_icons():
    """D4-E3: Tum 8 kanalin %TEMP%\\opencode\\hajjbot-icons\\*.png ikon aynasini milisaniyede dogrular."""
    info = channels_info()
    rows = []
    missing = 0
    for c in info.get("channels") or []:
        ok = bool(c.get("temp_icon_exists"))
        if not ok:
            missing += 1
        rows.append({"channel": c["channel"], "chat_name": c.get("chat_name"), "temp_icon_abs": c.get("temp_icon_abs"), "exists": ok})
    return {"ok": missing == 0, "total": len(rows), "missing_count": missing, "icons": rows}


def coalesce_redundant_outbox(
    channels=("opencode", "alerts"),
    keep_latest_opencode=1,
    dedupe_repeat_alerts=True,
    dry_run=True,
):
    """Round-21 E3: Sifir-kayip (lost=0, APPEND-ONLY ledger 'coalesced') tekrarli outbox birlestirme.

    - opencode: N saatlik kullanim ozetini son 1 mesaja indirir (+N birlestirildi etiketiyle).
    - alerts: Benzersiz alarmlari ve Antigravity bitis sinyallerini ASLA dusurmez; yalnizca ayni
      [DENETCI #CCxItY] ALARM (... tekrar-N) tekrar serilerini son guncel ozete birlestirir.
    """
    ch_set = {str(c).strip().lower() for c in (channels or ()) if str(c).strip()}
    keep_op = max(1, int(keep_latest_opencode or 1))
    repeat_alarm_re = re.compile(r"^\[DENETCI\s+#[A-Za-z0-9]+\]\s*ALARM\s*\([^)]*tekrar-\d+[^)]*\)", re.IGNORECASE)

    with _outbox_lock():
        out = _load(OUTBOX(), [])
        if not isinstance(out, list):
            out = []
        before_cnt = len(out)
        coalesced_items = []
        keep_indices = set(range(len(out)))
        modified_notes = {}

        # 1) opencode saatlik ozetleri -> son keep_op tanesi kalsin
        if "opencode" in ch_set:
            op_idxs = [
                i for i, m in enumerate(out)
                if isinstance(m, dict) and str(m.get("channel") or KIND_TO_CHANNEL.get(str(m.get("kind") or ""), "")).lower() == "opencode"
            ]
            if len(op_idxs) > keep_op:
                drop_op = op_idxs[:-keep_op]
                latest_i = op_idxs[-1]
                for di in drop_op:
                    keep_indices.discard(di)
                    coalesced_items.append((out[di], "coalesce_opencode_hourly"))
                modified_notes[latest_i] = f"[+{len(drop_op)} önceki saatlik OpenCode özeti birleştirildi]\n"

        # 2) alerts -> yalniz tekrarli DENETCI ALARM (tekrar-N) kopyalarini sonuncuda birlestir (benzersiz uyarilar + Antigravity dokunulmaz!)
        if "alerts" in ch_set and dedupe_repeat_alerts:
            rep_idxs = [
                i for i, m in enumerate(out)
                if isinstance(m, dict)
                and str(m.get("channel") or KIND_TO_CHANNEL.get(str(m.get("kind") or ""), "")).lower() == "alerts"
                and repeat_alarm_re.search(str(m.get("text") or "").strip())
            ]
            if len(rep_idxs) > 1:
                drop_al = rep_idxs[:-1]
                latest_al = rep_idxs[-1]
                for di in drop_al:
                    keep_indices.discard(di)
                    coalesced_items.append((out[di], "coalesce_repeat_denetci_alarm"))
                modified_notes[latest_al] = f"[+{len(drop_al)} önceki tekrarlı DENETÇİ alarmı birleştirildi]\n"

        new_out = []
        for idx, m in enumerate(out):
            if idx not in keep_indices:
                continue
            item = dict(m)
            if idx in modified_notes:
                prefix = modified_notes[idx]
                txt = str(item.get("text") or "")
                if not txt.startswith("[+"):
                    item["text"] = prefix + txt
                meta = dict(item.get("meta") or {})
                meta["coalesced_merged"] = True
                item["meta"] = meta
            new_out.append(item)

        if not dry_run and coalesced_items:
            _save(OUTBOX(), new_out)
            for m, detail in coalesced_items:
                _append_ledger(
                    "coalesced",
                    m.get("id"),
                    channel=m.get("channel") or "",
                    kind=m.get("kind") or "",
                    detail=detail,
                    auto_periodic=bool((m.get("meta") or {}).get("auto_periodic")),
                )

    by_ch_after = {}
    for m in new_out:
        ck = str(m.get("channel") or KIND_TO_CHANNEL.get(str(m.get("kind") or ""), "command"))
        by_ch_after[ck] = by_ch_after.get(ck, 0) + 1

    return {
        "ok": True,
        "dry_run": bool(dry_run),
        "before_count": before_cnt,
        "after_count": len(new_out),
        "coalesced_count": len(coalesced_items),
        "coalesced_ids_sample": [m.get("id") for m, _ in coalesced_items[:8]],
        "by_channel_after": by_ch_after,
        "integrity_lost": outbox_integrity_audit().get("lost_messages_count", 0),
    }
